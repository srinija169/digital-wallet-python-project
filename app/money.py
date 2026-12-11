import hashlib, json
from psycopg.types.json import Jsonb
from psycopg import errors
from fastapi import HTTPException

def body_hash(payload: dict) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()

def require_idempotency(conn, user_id: int, key: str, payload: dict):
    digest = body_hash(payload)
    row = conn.execute("""
        INSERT INTO idempotency_keys(user_id,key,request_hash,status)
        VALUES (%s,%s,%s,'processing')
        ON CONFLICT(user_id,key) DO NOTHING
        RETURNING id
    """, (user_id, key, digest)).fetchone()
    if row:
        return ("new", row[0], None)
    old = conn.execute("""
        SELECT request_hash,status,response_code,response_body
        FROM idempotency_keys WHERE user_id=%s AND key=%s FOR UPDATE
    """, (user_id, key)).fetchone()
    if old[0] != digest:
        raise HTTPException(422, detail={"code":"IDEMPOTENCY_KEY_REUSED","message":"Key was already used with a different request body"})
    if old[1] == "completed":
        return ("replay", None, (old[2], old[3]))
    raise HTTPException(409, detail={"code":"REQUEST_IN_PROGRESS","message":"Request with this key is still processing"})

def save_idempotent_response(conn, row_id: int, code: int, body: dict):
    conn.execute("""
      UPDATE idempotency_keys SET status='completed',response_code=%s,response_body=%s WHERE id=%s
    """, (code, Jsonb(body), row_id))

def lock_accounts(conn, ids):
    ordered = sorted(set(ids))
    rows = conn.execute("""
      SELECT id,user_id,account_type,balance_paise
      FROM accounts WHERE id = ANY(%s) ORDER BY id FOR UPDATE
    """, (ordered,)).fetchall()
    if len(rows) != len(ordered):
        raise HTTPException(404, detail={"code":"ACCOUNT_NOT_FOUND","message":"Account not found"})
    return {r[0]: {"user_id":r[1],"type":r[2],"balance":r[3]} for r in rows}

def fraud_decision(conn, amount: int):
    rules = conn.execute("""
        SELECT rule_name,threshold_paise,action
        FROM risk_rules WHERE enabled=true AND threshold_paise <= %s
        ORDER BY CASE action WHEN 'REJECT' THEN 3 WHEN 'HOLD' THEN 2 ELSE 1 END DESC,
                 threshold_paise DESC, rule_name ASC
    """, (amount,)).fetchall()
    # When multiple rules match, choose the most restrictive action. Explicit
    # ordering makes the decision stable across database query plans.
    if rules:
        name, _threshold, action = rules[0]
        return name, action
    return None, None

def post_transfer(conn, transfer_type, amount, source_id, dest_id, note=None, counterparty=None):
    locked = lock_accounts(conn, [source_id, dest_id])
    source, dest = locked[source_id], locked[dest_id]
    if source["type"] == "wallet" and source["balance"] < amount:
        raise HTTPException(422, detail={"code":"INSUFFICIENT_FUNDS","message":"Insufficient wallet balance"})
    rule, action = fraud_decision(conn, amount)
    status = "held" if action == "HOLD" else ("rejected" if action == "REJECT" else "completed")
    cur = conn.execute("""
      INSERT INTO transfers(transfer_type,status,amount_paise,source_account_id,destination_account_id,note,counterparty_name)
      VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id
    """, (transfer_type,status,amount,source_id,dest_id,note,counterparty))
    transfer_id = cur.fetchone()[0]
    if rule:
        conn.execute("INSERT INTO risk_flags(transfer_id,rule_name,explanation,label) VALUES (%s,%s,%s,%s)",
                     (transfer_id,rule,"Deterministic threshold rule matched","review"))
    if status == "completed":
        conn.execute("INSERT INTO ledger_entries(transfer_id,account_id,direction,amount_paise) VALUES (%s,%s,'debit',%s),(%s,%s,'credit',%s)",
                     (transfer_id,source_id,amount,transfer_id,dest_id,amount))
        conn.execute("UPDATE accounts SET balance_paise=balance_paise-%s WHERE id=%s", (amount,source_id))
        conn.execute("UPDATE accounts SET balance_paise=balance_paise+%s WHERE id=%s", (amount,dest_id))
    conn.execute("INSERT INTO transfer_status_audit(transfer_id,old_status,new_status,changed_by) VALUES (%s,NULL,%s,'system')",
                 (transfer_id,status))
    return {"transfer_id":transfer_id,"status":status,"amount_paise":amount}
