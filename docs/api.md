# API notes

All amounts are integer paise (₹1 = 100 paise). Money movement requests require an `Idempotency-Key` header. User-scoped routes accept `user_id` as a query parameter. Authentication is not implemented; this is an educational local demo.

## User and wallet
- `POST /users` — 201
- `POST /users/{user_id}/wallets` — 201
- `GET /wallets/{wallet_id}/balance` — 200
- `GET /wallets/{wallet_id}/statement` — 200, newest first; supports optional `limit` and `offset` pagination
- Previous user-prefixed balance and statement paths remain available.

## Money movement
- `POST /transfers/topup` — 201; body includes `wallet_id` and `amount_paise` (optional query parameters are also accepted)
- `POST /transfers` — 201 completed, 202 held; owner is resolved from the source wallet (optional `user_id` query supported). JSON body includes `source_wallet_id`, `destination_wallet_id`, `amount_paise`, and optional `note`.
- `POST /transfers/withdraw` — 201; body includes `wallet_id` and `amount_paise` (optional query parameters are also accepted)
- `GET /transfers/{transfer_id}` — 200 with transfer, ledger entries and status history
- `POST /transfers/{transfer_id}/reverse` — 201; creates a compensating reversal transfer
- Previous wallet-scoped top-up, withdrawal and peer-transfer paths remain available.

## Administration
- `POST /admin/system-accounts`
- `GET /admin/risk/queue` — 200, held and flagged transfers
- `POST /admin/risk/{transfer_id}/decision` — 200; JSON decision is `release`, `approve` or `reject`
- `GET /admin/risk-rules` and `POST /admin/risk-rules`
- `POST /admin/reconciliation/run` — 202
- `GET /admin/reconciliation/runs/{run_id}` — 200 with reconciliation issues
- Previous `/admin/transfers/{id}/release` and `/admin/transfers/{id}/reverse` paths remain available.

## Statement Q&A
- `POST /users/{user_id}/statement/ask` — 200; deterministic allow-listed parser, not a hosted LLM.
