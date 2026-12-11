# API notes

All monetary values are integer paise (₹1 = 100 paise). Money movement requests require an `Idempotency-Key` header and a `user_id` query parameter.

## User and wallet
- `POST /users`
- `POST /users/{user_id}/wallets`
- `GET /users/{user_id}/wallets/{wallet_id}/balance`
- `GET /users/{user_id}/wallets/{wallet_id}/statement`

## Money movement
- `POST /wallets/{wallet_id}/topups?user_id={id}`
- `POST /wallets/{wallet_id}/withdrawals?user_id={id}`
- `POST /wallets/{wallet_id}/transfers?user_id={id}`

## Administration
- `POST /admin/system-accounts`
- `GET /admin/risk-rules`
- `POST /admin/risk-rules`
- `POST /admin/transfers/{id}/release`
- `POST /admin/transfers/{id}/reverse`
- `POST /admin/reconciliation/run`

## Statement Q&A
- `POST /users/{user_id}/statement/ask` supports largest, count, sent and received intent with current-month, today, yesterday, last-month or explicit ISO date ranges. It uses a deterministic parser, not a hosted LLM.
