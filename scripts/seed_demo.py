"""Seed a fresh wallet database with 1,000 users, 2,000 wallets and 100,000 top-ups.

Run after migrations: python -m scripts.seed_demo
This is demo data only. It is intentionally deterministic and should never run against
a production database.
"""
from app.db import pool


def main():
    with pool.connection() as conn:
        with conn.transaction():
            conn.execute("INSERT INTO accounts(name,account_type) VALUES ('Seed cash-in','cash_in')")
            cash_id = conn.execute("SELECT id FROM accounts WHERE name='Seed cash-in' ORDER BY id DESC LIMIT 1").fetchone()[0]
            conn.execute("""
                INSERT INTO users(name,email,phone)
                SELECT 'Demo User ' || n, 'demo' || n || '@example.test',
                       '+910000' || lpad(n::text, 6, '0')
                FROM generate_series(1,1000) AS n
            """)
            conn.execute("""
                INSERT INTO accounts(user_id,name,account_type)
                SELECT u.id, CASE WHEN w=1 THEN 'Main wallet' ELSE 'Savings wallet' END, 'wallet'
                FROM users u CROSS JOIN generate_series(1,2) AS w
                WHERE u.email LIKE 'demo%@example.test'
            """)
            conn.execute("""
                CREATE TEMP TABLE seed_wallets ON COMMIT DROP AS
                SELECT id, row_number() OVER (ORDER BY id) AS rn
                FROM accounts WHERE account_type='wallet'
                  AND user_id IN (SELECT id FROM users WHERE email LIKE 'demo%@example.test')
            """)
            conn.execute("""
                CREATE TEMP TABLE seed_transfers ON COMMIT DROP AS
                WITH inserted AS (
                    INSERT INTO transfers(transfer_type,status,amount_paise,source_account_id,destination_account_id,note)
                    SELECT 'topup','completed', (1000 + (g % 99000))::bigint, %s,
                           w.id, 'Seeded demo top-up'
                    FROM generate_series(1,100000) AS g
                    JOIN seed_wallets w ON w.rn=((g-1) % 2000)+1
                    RETURNING id,source_account_id,destination_account_id,amount_paise
                )
                SELECT * FROM inserted
            """, (cash_id,))
            conn.execute("""
                INSERT INTO ledger_entries(transfer_id,account_id,direction,amount_paise)
                SELECT id,source_account_id,'debit',amount_paise FROM seed_transfers
                UNION ALL
                SELECT id,destination_account_id,'credit',amount_paise FROM seed_transfers
            """)
            conn.execute("""
                UPDATE accounts a SET balance_paise=x.total
                FROM (SELECT destination_account_id,SUM(amount_paise) AS total
                      FROM seed_transfers GROUP BY destination_account_id) x
                WHERE a.id=x.destination_account_id
            """)
    print("Seed complete: 1,000 users, 2,000 wallets, 100,000 balanced top-ups.")


if __name__ == "__main__":
    main()
