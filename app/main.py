from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from psycopg.types.json import Jsonb
from .db import pool
from .schemas import UserCreate, WalletCreate, MoneyRequest, PeerTransferRequest, SystemAccountCreate, StatementQuestion, RiskRuleCreate, RiskDecision
from .money import require_idempotency, save_idempotent_response, post_transfer
from .reconciliation import run_reconciliation
from .llm import StatementParser

app = FastAPI(title="Digital Wallet API", version="1.0.0")
parser = StatementParser()

@app.exception_handler(HTTPException)
def http_error_handler(request, exc):
    detail = exc.detail if isinstance(exc.detail, dict) else {"code":"REQUEST_ERROR","message":str(exc.detail)}
    return JSONResponse(status_code=exc.status_code, content={**detail,"request_id":getattr(request.state,"request_id","local")})

@app.post("/users", status_code=201)
def create_user(payload: UserCreate):
    with pool.connection() as c:
        row = c.execute("INSERT INTO users(name,email,phone) VALUES (%s,%s,%s) RETURNING id,name,email,phone,kyc_status",
                        (payload.name,payload.email,payload.phone)).fetchone()
        c.commit()
        return dict(zip(["id","name","email","phone","kyc_status"],row))

@app.post("/users/{user_id}/wallets", status_code=201)
def create_wallet(user_id: int, payload: WalletCreate):
    with pool.connection() as c:
        if not c.execute("SELECT 1 FROM users WHERE id=%s", (user_id,)).fetchone():
            raise HTTPException(404, detail={"code":"USER_NOT_FOUND","message":"User not found"})
        row = c.execute("INSERT INTO accounts(user_id,name,account_type) VALUES (%s,%s,'wallet') RETURNING id,balance_paise,currency",
                        (user_id,payload.name)).fetchone()
        c.commit()
        return {"wallet_id":row[0],"balance_paise":row[1],"currency":row[2]}

@app.post("/admin/system-accounts")
def create_system_account(payload: SystemAccountCreate):
    with pool.connection() as c:
        row = c.execute("INSERT INTO accounts(name,account_type) VALUES (%s,%s) RETURNING id",
                        (payload.name,payload.account_type)).fetchone()
        c.commit()
        return {"account_id":row[0]}

@app.get("/users/{user_id}/wallets/{wallet_id}/balance")
def balance(user_id: int, wallet_id: int):
    with pool.connection() as c:
        row = c.execute("SELECT balance_paise,currency FROM accounts WHERE id=%s AND user_id=%s AND account_type='wallet'",
                        (wallet_id,user_id)).fetchone()
        if not row: raise HTTPException(404,detail={"code":"WALLET_NOT_FOUND","message":"Wallet not found"})
        return {"wallet_id":wallet_id,"balance_paise":row[0],"currency":row[1]}

@app.get("/users/{user_id}/wallets/{wallet_id}/statement")
def statement(user_id: int, wallet_id: int, limit: int=Query(50,ge=1,le=200), offset: int=Query(0,ge=0)):
    with pool.connection() as c:
        if not c.execute("SELECT 1 FROM accounts WHERE id=%s AND user_id=%s", (wallet_id,user_id)).fetchone():
            raise HTTPException(404,detail={"code":"WALLET_NOT_FOUND","message":"Wallet not found"})
        rows = c.execute("""SELECT l.id,l.transfer_id,l.direction,l.amount_paise,l.created_at,t.transfer_type,t.status
                            FROM ledger_entries l JOIN transfers t ON t.id=l.transfer_id
                            WHERE l.account_id=%s ORDER BY l.created_at DESC,l.id DESC LIMIT %s OFFSET %s""",
                         (wallet_id,limit,offset)).fetchall()
        return {"items":[{"entry_id":r[0],"transfer_id":r[1],"direction":r[2],"amount_paise":r[3],
                          "created_at":r[4].isoformat(),"transfer_type":r[5],"status":r[6]} for r in rows],
                "limit":limit,"offset":offset}

def _money_endpoint(user_id, wallet_id, payload, key, transfer_type, other_id, is_topup=False):
    with pool.connection() as c:
        # Never trust the user_id query parameter by itself: verify ownership before
        # accepting a debit or credit against a wallet.
        wallet = c.execute(
            "SELECT id FROM accounts WHERE id=%s AND user_id=%s AND account_type='wallet'",
            (wallet_id, user_id),
        ).fetchone()
        if not wallet:
            raise HTTPException(404, detail={"code":"WALLET_NOT_FOUND","message":"Wallet not found"})
        if not is_topup and transfer_type == "peer":
            if other_id == wallet_id:
                raise HTTPException(422, detail={"code":"SELF_TRANSFER","message":"A wallet cannot transfer to itself"})
            destination = c.execute(
                "SELECT id FROM accounts WHERE id=%s AND account_type='wallet'",
                (other_id,),
            ).fetchone()
            if not destination:
                raise HTTPException(404, detail={"code":"DESTINATION_WALLET_NOT_FOUND","message":"Destination wallet not found"})
        with c.transaction():
            request_fingerprint = {**payload.model_dump(), "_operation": transfer_type,
                                   "_wallet_id": wallet_id, "_other_account_id": other_id}
            state, idem_id, replay = require_idempotency(c,user_id,key,request_fingerprint)
            if state == "replay":
                return JSONResponse(status_code=replay[0],content=replay[1])
            source, dest = (other_id,wallet_id) if is_topup else (wallet_id,other_id)
            result = post_transfer(c,transfer_type,payload.amount_paise,source,dest,payload.note,
                                   getattr(payload,"counterparty_name",None))
            response_code = 202 if result.get("status") == "held" else (422 if result.get("status") == "rejected" else 201)
            save_idempotent_response(c,idem_id,response_code,result)
        return JSONResponse(status_code=response_code,content=result)

@app.post("/wallets/{wallet_id}/topups",status_code=201)
def topup(wallet_id: int,payload: MoneyRequest,user_id: int=Query(...),idempotency_key: str=Header(...,alias="Idempotency-Key")):
    with pool.connection() as c:
        sys = c.execute("SELECT id FROM accounts WHERE account_type='cash_in' ORDER BY id LIMIT 1").fetchone()
    if not sys: raise HTTPException(400,detail={"code":"SYSTEM_ACCOUNT_MISSING","message":"Create cash_in system account first"})
    return _money_endpoint(user_id,wallet_id,payload,idempotency_key,"topup",sys[0],True)

@app.post("/wallets/{wallet_id}/withdrawals",status_code=201)
def withdraw(wallet_id: int,payload: MoneyRequest,user_id: int=Query(...),idempotency_key: str=Header(...,alias="Idempotency-Key")):
    with pool.connection() as c:
        sys = c.execute("SELECT id FROM accounts WHERE account_type='cash_out' ORDER BY id LIMIT 1").fetchone()
    if not sys: raise HTTPException(400,detail={"code":"SYSTEM_ACCOUNT_MISSING","message":"Create cash_out system account first"})
    return _money_endpoint(user_id,wallet_id,payload,idempotency_key,"withdrawal",sys[0],False)

@app.post("/wallets/{wallet_id}/transfers",status_code=201)
def peer_transfer(wallet_id: int,payload: PeerTransferRequest,user_id: int=Query(...),idempotency_key: str=Header(...,alias="Idempotency-Key")):
    return _money_endpoint(user_id,wallet_id,payload,idempotency_key,"peer",payload.destination_wallet_id,False)

@app.post("/users/{user_id}/statement/ask")
def ask_statement(user_id: int,payload: StatementQuestion):
    try:
        intent = parser.parse(payload.question)
    except ValueError as exc:
        raise HTTPException(422, detail={"code":"INVALID_STATEMENT_QUESTION","message":str(exc)})
    # Only query accounts owned by caller. The LLM/parser does not construct SQL.
    with pool.connection() as c:
        accounts = [r[0] for r in c.execute("SELECT id FROM accounts WHERE user_id=%s AND account_type='wallet'",(user_id,)).fetchall()]
        if not accounts: return {"answer":0,"transfer_ids":[],"intent":intent}
        if intent["type"] == "largest":
            rows = c.execute("""SELECT t.id,t.amount_paise FROM transfers t JOIN ledger_entries l ON l.transfer_id=t.id
                WHERE l.account_id=ANY(%s) AND l.direction='debit' AND t.created_at::date BETWEEN %s AND %s
                ORDER BY t.amount_paise DESC LIMIT 1""",(accounts,intent["from"],intent["to"])).fetchall()
        elif intent["type"] == "count":
            rows = c.execute("""SELECT t.id,t.amount_paise FROM transfers t JOIN ledger_entries l ON l.transfer_id=t.id
                WHERE l.account_id=ANY(%s) AND l.direction='debit' AND t.created_at::date BETWEEN %s AND %s""",
                (accounts,intent["from"],intent["to"])).fetchall()
        else:
            direction = "debit" if intent["type"]=="sent" else "credit"
            rows = c.execute("""SELECT t.id,t.amount_paise FROM transfers t JOIN ledger_entries l ON l.transfer_id=t.id
                WHERE l.account_id=ANY(%s) AND l.direction=%s AND t.created_at::date BETWEEN %s AND %s""",
                (accounts,direction,intent["from"],intent["to"])).fetchall()
        value = len(rows) if intent["type"]=="count" else max((r[1] for r in rows),default=0) if intent["type"]=="largest" else sum(r[1] for r in rows)
        return {"answer_paise":value,"transfer_ids":[r[0] for r in rows],"intent":intent}

@app.post("/admin/transfers/{transfer_id}/release")
def release_transfer(transfer_id: int):
    with pool.connection() as c:
        with c.transaction():
            row = c.execute("SELECT status,amount_paise,source_account_id,destination_account_id,transfer_type,note,counterparty_name FROM transfers WHERE id=%s FOR UPDATE",
                            (transfer_id,)).fetchone()
            if not row: raise HTTPException(404,detail={"code":"TRANSFER_NOT_FOUND","message":"Transfer not found"})
            if row[0] != "held": raise HTTPException(409,detail={"code":"NOT_HELD","message":"Transfer is not held"})
            # Lock/recheck accounts and execute the held transfer now.
            from .money import lock_accounts
            lock_accounts(c,[row[2],row[3]])
            src = c.execute("SELECT balance_paise,account_type FROM accounts WHERE id=%s",(row[2],)).fetchone()
            if src[1]=="wallet" and src[0] < row[1]:
                raise HTTPException(422,detail={"code":"INSUFFICIENT_FUNDS","message":"Insufficient balance at release"})
            c.execute("INSERT INTO ledger_entries(transfer_id,account_id,direction,amount_paise) VALUES (%s,%s,'debit',%s),(%s,%s,'credit',%s)",
                      (transfer_id,row[2],row[1],transfer_id,row[3],row[1]))
            c.execute("UPDATE accounts SET balance_paise=balance_paise-%s WHERE id=%s",(row[1],row[2]))
            c.execute("UPDATE accounts SET balance_paise=balance_paise+%s WHERE id=%s",(row[1],row[3]))
            c.execute("UPDATE transfers SET status='completed' WHERE id=%s",(transfer_id,))
            c.execute("UPDATE risk_flags SET label='likely_ok', explanation='Released after admin review' WHERE transfer_id=%s",(transfer_id,))
            c.execute("INSERT INTO transfer_status_audit(transfer_id,old_status,new_status,changed_by) VALUES (%s,'held','completed','admin')",(transfer_id,))
        return {"transfer_id":transfer_id,"status":"completed"}

@app.post("/admin/reconciliation/run", status_code=202)
def reconcile():
    try:
        with pool.connection() as c:
            result = run_reconciliation(c)
            return result
    except Exception as e:
        if "lock_not_available" in str(e):
            raise HTTPException(409,detail={"code":"JOB_ALREADY_RUNNING","message":"Reconciliation already running"})
        raise


@app.post("/admin/risk-rules")
def upsert_risk_rule(payload: RiskRuleCreate):
    """Create/update a deterministic fraud rule; thresholds are integer paise."""
    with pool.connection() as c:
        c.execute("""INSERT INTO risk_rules(rule_name,enabled,threshold_paise,action)
                     VALUES (%s,%s,%s,%s)
                     ON CONFLICT(rule_name) DO UPDATE SET enabled=EXCLUDED.enabled,
                       threshold_paise=EXCLUDED.threshold_paise, action=EXCLUDED.action""",
                  (payload.rule_name,payload.enabled,payload.threshold_paise,payload.action))
        c.commit()
    return {"rule_name":payload.rule_name,"enabled":payload.enabled,
            "threshold_paise":payload.threshold_paise,"action":payload.action}


@app.get("/admin/risk-rules")
def list_risk_rules():
    with pool.connection() as c:
        rows=c.execute("SELECT rule_name,enabled,threshold_paise,action FROM risk_rules ORDER BY rule_name").fetchall()
        return {"items":[{"rule_name":r[0],"enabled":r[1],"threshold_paise":r[2],"action":r[3]} for r in rows]}


@app.post("/admin/transfers/{transfer_id}/reverse")
@app.post("/transfers/{transfer_id}/reverse", status_code=201)
def reverse_transfer(transfer_id: int):
    """Post an immutable compensating transfer; the original ledger is never edited."""
    with pool.connection() as c:
        with c.transaction():
            original=c.execute("""SELECT transfer_type,status,amount_paise,source_account_id,
                                  destination_account_id FROM transfers WHERE id=%s FOR UPDATE""",
                               (transfer_id,)).fetchone()
            if not original:
                raise HTTPException(404,detail={"code":"TRANSFER_NOT_FOUND","message":"Transfer not found"})
            if original[1] != "completed" or original[0] == "reversal":
                raise HTTPException(409,detail={"code":"TRANSFER_NOT_REVERSIBLE","message":"Only completed non-reversal transfers can be reversed"})
            existing=c.execute("SELECT id FROM transfers WHERE reversal_of_transfer_id=%s",(transfer_id,)).fetchone()
            if existing:
                raise HTTPException(409,detail={"code":"ALREADY_REVERSED","message":"Transfer already has a reversal"})
            amount, source_id, dest_id = original[2], original[4], original[3]
            from .money import lock_accounts
            locked=lock_accounts(c,[source_id,dest_id])
            if locked[source_id]["type"]=="wallet" and locked[source_id]["balance"] < amount:
                raise HTTPException(422,detail={"code":"INSUFFICIENT_FUNDS","message":"Destination wallet no longer has enough funds to reverse"})
            reversal_id=c.execute("""INSERT INTO transfers(transfer_type,status,amount_paise,
                 source_account_id,destination_account_id,note,reversal_of_transfer_id)
                 VALUES ('reversal','completed',%s,%s,%s,%s,%s) RETURNING id""",
                 (amount,source_id,dest_id,f"Reversal of transfer {transfer_id}",transfer_id)).fetchone()[0]
            c.execute("""INSERT INTO ledger_entries(transfer_id,account_id,direction,amount_paise)
                         VALUES (%s,%s,'debit',%s),(%s,%s,'credit',%s)""",
                      (reversal_id,source_id,amount,reversal_id,dest_id,amount))
            c.execute("UPDATE accounts SET balance_paise=balance_paise-%s WHERE id=%s",(amount,source_id))
            c.execute("UPDATE accounts SET balance_paise=balance_paise+%s WHERE id=%s",(amount,dest_id))
            c.execute("UPDATE transfers SET status='reversed' WHERE id=%s",(transfer_id,))
            c.execute("INSERT INTO transfer_status_audit(transfer_id,old_status,new_status,changed_by) VALUES (%s,'completed','reversed','admin')",(transfer_id,))
            c.execute("INSERT INTO transfer_status_audit(transfer_id,old_status,new_status,changed_by) VALUES (%s,NULL,'completed','admin')",(reversal_id,))
        return {"transfer_id":transfer_id,"reversal_transfer_id":reversal_id,"status":"reversed"}


# Canonical routes required by the assignment. Existing wallet-scoped routes remain
# available as backwards-compatible aliases.
@app.get("/wallets/{wallet_id}/balance")
def canonical_balance(wallet_id: int, user_id: int | None = Query(None)):
    if user_id is not None:
        return balance(user_id, wallet_id)
    with pool.connection() as conn:
        row = conn.execute("SELECT balance_paise,currency FROM accounts WHERE id=%s AND account_type='wallet'",
                           (wallet_id,)).fetchone()
        if not row:
            raise HTTPException(404, detail={"code":"WALLET_NOT_FOUND","message":"Wallet not found"})
        return {"wallet_id":wallet_id,"balance_paise":row[0],"currency":row[1]}


@app.get("/wallets/{wallet_id}/statement")
def canonical_statement(wallet_id: int, user_id: int | None = Query(None),
                        limit: int = Query(50, ge=1, le=200),
                        offset: int = Query(0, ge=0)):
    if user_id is None:
        with pool.connection() as conn:
            owner = conn.execute("SELECT user_id FROM accounts WHERE id=%s AND account_type='wallet'",
                                 (wallet_id,)).fetchone()
        if not owner:
            raise HTTPException(404, detail={"code":"WALLET_NOT_FOUND","message":"Wallet not found"})
        user_id = owner[0]
    return statement(user_id, wallet_id, limit, offset)


@app.post("/transfers/topup", status_code=201)
def canonical_topup(payload: MoneyRequest, wallet_id: int | None = Query(None),
                    user_id: int | None = Query(None),
                    idempotency_key: str = Header(..., alias="Idempotency-Key")):
    wallet_id = wallet_id or payload.wallet_id
    if wallet_id is None:
        raise HTTPException(422, detail={"code":"WALLET_REQUIRED","message":"wallet_id is required in the request body or query"})
    if user_id is None:
        with pool.connection() as conn:
            owner = conn.execute("SELECT user_id FROM accounts WHERE id=%s AND account_type='wallet'", (wallet_id,)).fetchone()
        if not owner:
            raise HTTPException(404, detail={"code":"WALLET_NOT_FOUND","message":"Wallet not found"})
        user_id = owner[0]
    return topup(wallet_id, payload, user_id, idempotency_key)


@app.post("/transfers/withdraw", status_code=201)
def canonical_withdraw(payload: MoneyRequest, wallet_id: int | None = Query(None),
                       user_id: int | None = Query(None),
                       idempotency_key: str = Header(..., alias="Idempotency-Key")):
    wallet_id = wallet_id or payload.wallet_id
    if wallet_id is None:
        raise HTTPException(422, detail={"code":"WALLET_REQUIRED","message":"wallet_id is required in the request body or query"})
    if user_id is None:
        with pool.connection() as conn:
            owner = conn.execute("SELECT user_id FROM accounts WHERE id=%s AND account_type='wallet'", (wallet_id,)).fetchone()
        if not owner:
            raise HTTPException(404, detail={"code":"WALLET_NOT_FOUND","message":"Wallet not found"})
        user_id = owner[0]
    return withdraw(wallet_id, payload, user_id, idempotency_key)


@app.post("/transfers", status_code=201)
def canonical_peer_transfer(payload: PeerTransferRequest,
                            user_id: int | None = Query(None),
                            idempotency_key: str = Header(..., alias="Idempotency-Key")):
    if payload.source_wallet_id is None:
        raise HTTPException(422, detail={"code":"SOURCE_WALLET_REQUIRED",
                                         "message":"source_wallet_id is required"})
    if user_id is None:
        with pool.connection() as conn:
            owner = conn.execute("SELECT user_id FROM accounts WHERE id=%s AND account_type='wallet'",
                                 (payload.source_wallet_id,)).fetchone()
        if not owner:
            raise HTTPException(404, detail={"code":"WALLET_NOT_FOUND","message":"Source wallet not found"})
        user_id = owner[0]
    response = _money_endpoint(user_id, payload.source_wallet_id, payload,
                               idempotency_key, "peer",
                               payload.destination_wallet_id, False)
    # Held transfers are accepted for manual review; completed transfers are created.
    if isinstance(response, JSONResponse) and response.status_code == 201:
        try:
            if response.body and b'"status":"held"' in response.body:
                response.status_code = 202
        except Exception:
            pass
    return response


@app.get("/transfers/{transfer_id}")
def get_transfer(transfer_id: int):
    with pool.connection() as c:
        t = c.execute("""SELECT id,transfer_type,status,amount_paise,currency,
                    source_account_id,destination_account_id,counterparty_name,note,
                    reversal_of_transfer_id,created_at
                    FROM transfers WHERE id=%s""", (transfer_id,)).fetchone()
        if not t:
            raise HTTPException(404, detail={"code":"TRANSFER_NOT_FOUND","message":"Transfer not found"})
        entries = c.execute("""SELECT id,account_id,direction,amount_paise,created_at
                    FROM ledger_entries WHERE transfer_id=%s ORDER BY id""", (transfer_id,)).fetchall()
        audits = c.execute("""SELECT old_status,new_status,changed_by,changed_at
                    FROM transfer_status_audit WHERE transfer_id=%s ORDER BY id""", (transfer_id,)).fetchall()
        return {
            "transfer":{"id":t[0],"type":t[1],"status":t[2],"amount_paise":t[3],
                "currency":t[4],"source_account_id":t[5],"destination_account_id":t[6],
                "counterparty_name":t[7],"note":t[8],"reversal_of_transfer_id":t[9],
                "created_at":t[10].isoformat()},
            "entries":[{"entry_id":r[0],"account_id":r[1],"direction":r[2],
                "amount_paise":r[3],"created_at":r[4].isoformat()} for r in entries],
            "status_history":[{"old_status":r[0],"new_status":r[1],
                "changed_by":r[2],"changed_at":r[3].isoformat()} for r in audits]
        }


@app.get("/admin/reconciliation/runs/{run_id}")
def get_reconciliation_run(run_id: int):
    with pool.connection() as c:
        run = c.execute("""SELECT id,started_at,ended_at,status,problem_count
                           FROM reconciliation_runs WHERE id=%s""", (run_id,)).fetchone()
        if not run:
            raise HTTPException(404, detail={"code":"RECONCILIATION_RUN_NOT_FOUND",
                                             "message":"Reconciliation run not found"})
        problems = c.execute("""SELECT check_name,entity_id,expected_value,actual_value
                                FROM reconciliation_problems WHERE run_id=%s ORDER BY id""",
                             (run_id,)).fetchall()
        return {"run_id":run[0],"started_at":run[1].isoformat(),
            "ended_at":run[2].isoformat() if run[2] else None,"status":run[3],
            "problem_count":run[4],"issues":[{"check_name":p[0],"entity_id":p[1],
            "expected_value":p[2],"actual_value":p[3]} for p in problems]}


@app.get("/admin/risk/queue")
def risk_queue(limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)):
    with pool.connection() as c:
        rows = c.execute("""SELECT t.id,t.status,t.amount_paise,t.source_account_id,
                    t.destination_account_id,t.created_at,
                    COALESCE(string_agg(DISTINCT rf.rule_name, ', '), '') AS rules
                    FROM transfers t LEFT JOIN risk_flags rf ON rf.transfer_id=t.id
                    WHERE t.status='held' OR rf.label='review'
                    GROUP BY t.id ORDER BY t.created_at DESC,t.id DESC
                    LIMIT %s OFFSET %s""", (limit,offset)).fetchall()
        return {"items":[{"transfer_id":r[0],"status":r[1],"amount_paise":r[2],
            "source_account_id":r[3],"destination_account_id":r[4],
            "created_at":r[5].isoformat(),"matched_rules":r[6]} for r in rows],
            "limit":limit,"offset":offset}


@app.post("/admin/risk/{transfer_id}/decision")
def risk_decision(transfer_id: int, payload: RiskDecision):
    decision = payload.decision
    if decision == "release":
        return release_transfer(transfer_id)
    if decision == "approve":
        with pool.connection() as c:
            with c.transaction():
                row = c.execute("SELECT status FROM transfers WHERE id=%s FOR UPDATE",
                                (transfer_id,)).fetchone()
                if not row:
                    raise HTTPException(404, detail={"code":"TRANSFER_NOT_FOUND","message":"Transfer not found"})
                if row[0] == "held":
                    # Release outside this transaction using the normal account-locking path.
                    pass
                elif row[0] == "completed":
                    c.execute("""UPDATE risk_flags SET label='likely_ok',
                                 explanation='Reviewed and approved by admin'
                                 WHERE transfer_id=%s""", (transfer_id,))
                    return {"transfer_id":transfer_id,"status":"approved"}
                else:
                    raise HTTPException(409, detail={"code":"TRANSFER_NOT_REVIEWABLE",
                        "message":"Transfer is not held or flagged"})
        return release_transfer(transfer_id)
    if decision == "reject":
        with pool.connection() as c:
            with c.transaction():
                row = c.execute("SELECT status FROM transfers WHERE id=%s FOR UPDATE",
                                (transfer_id,)).fetchone()
                if not row:
                    raise HTTPException(404, detail={"code":"TRANSFER_NOT_FOUND","message":"Transfer not found"})
                if row[0] != "held":
                    raise HTTPException(409, detail={"code":"TRANSFER_NOT_REJECTABLE",
                        "message":"Only held transfers can be rejected; reverse completed transfers"})
                c.execute("UPDATE transfers SET status='rejected' WHERE id=%s", (transfer_id,))
                c.execute("UPDATE risk_flags SET label='likely_fraud', explanation=COALESCE(%s, 'Rejected by admin review') WHERE transfer_id=%s", (payload.reason, transfer_id))
                c.execute("""INSERT INTO transfer_status_audit
                    (transfer_id,old_status,new_status,changed_by)
                    VALUES (%s,'held','rejected','admin')""", (transfer_id,))
                return {"transfer_id":transfer_id,"status":"rejected"}
