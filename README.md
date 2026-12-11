# Digital Wallet Backend (Python)

A Python/FastAPI + PostgreSQL digital wallet backend demonstrating double-entry accounting, transactional balance updates, idempotent money movement, fraud holds, compensating reversals, reconciliation and statement Q&A.

## Stack
- Python 3.12+
- FastAPI + Pydantic
- PostgreSQL 15+
- psycopg 3
- pytest

## Run locally
```bash
cp .env.example .env
docker compose up --build
```
API: http://localhost:8000 · OpenAPI: http://localhost:8000/docs

If Docker is unavailable, install PostgreSQL 15+ locally, set `DATABASE_URL`, then run:
```bash
python -m pip install -r requirements.txt
python -m app.migrate
uvicorn app.main:app --reload
```

## Implemented
- User and wallet creation, balance and paginated statement reads.
- Top-ups, withdrawals and peer transfers using integer paise.
- Double-entry ledger: each completed transfer posts equal debit and credit entries.
- PostgreSQL row locks acquired in ascending account ID order; balance check and ledger/balance/idempotency writes share one transaction.
- Idempotency key replay and rejection when a key is reused with a different request body.
- Configurable deterministic fraud rules with FLAG, HOLD or REJECT actions; held transfers can be released by an admin.
- Compensating reversal transfers. Original ledger rows remain immutable; reversal is represented by a new transfer and new entries.
- Reconciliation checks for unbalanced transfers, balance mismatches, wallet overdrafts and completed transfers without ledger entries.
- Deterministic statement intent parsing for largest, count, sent and received questions with common date ranges and explicit ISO dates.
- Seed script for 1,000 users, 2,000 wallets and 100,000 balanced demo top-ups.
- GitHub Actions workflow for the unit test suite.

## Tests and demo
```bash
pytest -q
python -m scripts.seed_demo  # fresh demo database only
```
See [docs/demo.md](docs/demo.md) for an end-to-end walkthrough and [docs/api.md](docs/api.md) for endpoints.

## Important limitations (read before evaluation)
- This is an educational demonstration, not a production payment system.
- There is no authentication/authorization layer. The `user_id` parameter is not proof of identity; keep the service local/private.
- The statement parser is deterministic; no external LLM provider is configured.
- Fee-revenue accounts exist in the schema, but automated fee calculation/collection is not implemented.
- The unit suite does not prove the requested PostgreSQL concurrency acceptance run (100 concurrent transfers repeated 20 times), parallel idempotency behavior, prompt-injection testing, or corruption-recovery experiment. Those require a real PostgreSQL test environment.
- The seed script is for a fresh empty demo database only.
- Before real-money use, add authentication, KYC, secrets management, rate limits, monitoring, disaster recovery and independent security/legal review.

## API overview
See [docs/api.md](docs/api.md). All amounts are integer paise; ₹1 = 100 paise.
