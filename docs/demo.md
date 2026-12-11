# Demo and verification guide

## Quick demo

1. Start PostgreSQL and apply migrations with `python -m app.migrate`.
2. Start the API: `uvicorn app.main:app --reload`.
3. Open `http://localhost:8000/docs`.
4. Create a user and two wallets.
5. Create a `cash_in` system account, top up the first wallet, and transfer to the second wallet.
6. Repeat a money request with the same `Idempotency-Key`; the original response should be replayed.
7. Configure a HOLD rule using `POST /admin/risk-rules`, make a transfer above its threshold, then release it.
8. Run `POST /admin/reconciliation/run`.
9. Reverse a completed transfer using `POST /admin/transfers/{transfer_id}/reverse`; the system posts a compensating ledger transfer and preserves the original ledger rows.

## Seed data

On an empty database, run `python -m scripts.seed_demo` after migrations. It creates 1,000 demo users, 2,000 wallets and 100,000 balanced top-ups. Do not run it on production or an existing populated database.

## Tests

- `pytest -q` runs deterministic unit tests and does not require PostgreSQL.
- Concurrency, row-locking, API ownership and reconciliation corruption acceptance tests require a running PostgreSQL database. They are not represented as passing by the unit suite.

## Security notes

- Money amounts are integer paise.
- User wallet ownership is checked before top-up, withdrawal and peer transfer operations.
- Peer transfers reject self-transfer and non-wallet destinations.
- Idempotency keys are scoped to the user and bound to a canonical request-body hash.
- The statement parser produces allow-listed intent only; SQL remains parameterized and wallet-scoped.
- This demo has no authentication. The `user_id` query parameter is not an identity credential. Do not expose it to the public internet or use it for real funds.
