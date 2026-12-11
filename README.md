# Digital Wallet Backend (Python)

A FastAPI + PostgreSQL implementation scaffold for the supplied Digital Wallet project brief.
It uses integer paise (`BIGINT`), double-entry ledger entries, explicit SQL for transfers,
row-level locks, idempotency keys, fraud rules, reconciliation, and statement Q&A.

## Stack
- Python 3.12+
- FastAPI + Pydantic
- PostgreSQL 15+
- psycopg 3 (explicit SQL; no ORM)
- pytest

## Run
```bash
cp .env.example .env
docker compose up --build
```
API: http://localhost:8000  
OpenAPI: http://localhost:8000/docs

The first user is created through `POST /users`; wallet creation follows with
`POST /users/{user_id}/wallets`. For local development, create system accounts with
`POST /admin/system-accounts`.

## Important implementation notes
- All API amounts are integer paise. ₹1 = 100 paise.
- Every completed money movement creates a transfer and balanced debit/credit entries.
- User wallet balances are stored and updated transactionally. System accounts may be negative.
- Transfers lock account rows in ascending `account_id` order.
- The transfer service uses PostgreSQL `READ COMMITTED` plus `SELECT ... FOR UPDATE`.
- Idempotency is unique per user and request body hashes are checked on replay.
- Ledger rows are protected from UPDATE/DELETE by a database trigger.
- The nightly reconciliation worker reports mismatches; it does not repair them.
- The LLM interface is deliberately a deterministic mock by default. The LLM never writes SQL.
- Fraud rules are deterministic and run before money is moved. `HOLD` rules create a held
  transfer with no ledger movement; an admin can release it.
- This is an educational project baseline, not a production-ready regulated payments system.
  Before real-money use, add authentication/authorization, KYC provider integration, secrets
  management, rate limits, monitoring, disaster recovery, formal security review, and legal review.

## API overview
- `POST /users`
- `POST /users/{user_id}/wallets`
- `GET /users/{user_id}/wallets/{wallet_id}/balance`
- `GET /users/{user_id}/wallets/{wallet_id}/statement`
- `POST /wallets/{wallet_id}/topups`
- `POST /wallets/{wallet_id}/withdrawals`
- `POST /wallets/{wallet_id}/transfers`
- `POST /users/{user_id}/statement/ask`
- `POST /admin/system-accounts`
- `POST /admin/transfers/{transfer_id}/release`
- `POST /admin/reconciliation/run`

Every POST requires `Idempotency-Key` except the admin/manual utility endpoints noted in the API docs.
All amounts are integer paise.

## Project milestones
See `docs/schema.md`, `docs/isolation.md`, and `docs/design-decisions.md`.
Run tests with `pytest`. Integration tests require PostgreSQL and `TEST_DATABASE_URL`.
