from psycopg.types.json import Jsonb

CHECKS = [
 ("unbalanced_transfers", """
   SELECT t.id, COALESCE(SUM(CASE WHEN l.direction='debit' THEN l.amount_paise ELSE 0 END),0),
          COALESCE(SUM(CASE WHEN l.direction='credit' THEN l.amount_paise ELSE 0 END),0)
   FROM transfers t LEFT JOIN ledger_entries l ON l.transfer_id=t.id
   WHERE t.status='completed' GROUP BY t.id
   HAVING COALESCE(SUM(CASE WHEN l.direction='debit' THEN l.amount_paise ELSE 0 END),0)
       <> COALESCE(SUM(CASE WHEN l.direction='credit' THEN l.amount_paise ELSE 0 END),0)
 """),
 ("stored_balance_mismatch", """
   SELECT a.id, a.balance_paise,
      COALESCE(SUM(CASE WHEN l.direction='credit' THEN l.amount_paise ELSE -l.amount_paise END),0)
   FROM accounts a LEFT JOIN ledger_entries l ON l.account_id=a.id
   GROUP BY a.id,a.balance_paise
   HAVING a.balance_paise <> COALESCE(SUM(CASE WHEN l.direction='credit' THEN l.amount_paise ELSE -l.amount_paise END),0)
 """),
 ("wallet_overdraft", """
   SELECT a.id, 0, COALESCE(SUM(CASE WHEN l.direction='credit' THEN l.amount_paise ELSE -l.amount_paise END),0)
   FROM accounts a LEFT JOIN ledger_entries l ON l.account_id=a.id
   WHERE a.account_type='wallet' GROUP BY a.id HAVING
   COALESCE(SUM(CASE WHEN l.direction='credit' THEN l.amount_paise ELSE -l.amount_paise END),0)<0
 """),
 ("transfers_without_entries", """
   SELECT t.id, 1, COUNT(l.id) FROM transfers t LEFT JOIN ledger_entries l ON l.transfer_id=t.id
   WHERE t.status='completed' GROUP BY t.id HAVING COUNT(l.id)=0
 """),
 ("ledger_entry_integrity", """
   SELECT t.id, 2, COUNT(l.id)
   FROM transfers t LEFT JOIN ledger_entries l ON l.transfer_id=t.id
   WHERE t.status IN ('completed','reversed')
   GROUP BY t.id,t.amount_paise,t.source_account_id,t.destination_account_id
   HAVING COUNT(l.id) <> 2
      OR COUNT(*) FILTER (WHERE l.direction='debit' AND l.account_id=t.source_account_id
                           AND l.amount_paise=t.amount_paise) <> 1
      OR COUNT(*) FILTER (WHERE l.direction='credit' AND l.account_id=t.destination_account_id
                           AND l.amount_paise=t.amount_paise) <> 1
 """),
 ("noncompleted_transfer_has_ledger", """
   SELECT t.id, 0, COUNT(l.id)
   FROM transfers t JOIN ledger_entries l ON l.transfer_id=t.id
   WHERE t.status IN ('held','rejected')
   GROUP BY t.id HAVING COUNT(l.id) > 0
 """),
]

def run_reconciliation(conn):
    with conn.transaction():
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        got = conn.execute("SELECT job_name FROM job_locks WHERE job_name='nightly_reconciliation' FOR UPDATE NOWAIT").fetchone()
        run_id = conn.execute("INSERT INTO reconciliation_runs(status) VALUES ('running') RETURNING id").fetchone()[0]
        count = 0
        for name, sql in CHECKS:
            for entity_id, expected, actual in conn.execute(sql).fetchall():
                conn.execute("""INSERT INTO reconciliation_problems(run_id,check_name,entity_id,expected_value,actual_value)
                                VALUES (%s,%s,%s,%s,%s)""",
                             (run_id,name,entity_id,str(expected),str(actual)))
                count += 1
        conn.execute("""UPDATE reconciliation_runs SET ended_at=now(),status=%s,problem_count=%s WHERE id=%s""",
                     ("passed" if count == 0 else "mismatches_found",count,run_id))
        conn.execute("UPDATE job_locks SET touched_at=now() WHERE job_name='nightly_reconciliation'")
    return {"run_id":run_id,"problem_count":count}
