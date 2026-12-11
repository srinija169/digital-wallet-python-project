# API notes

Amounts are integer paise. Supply `Idempotency-Key: <UUID>` on money POST requests.
For simplicity this educational API passes `user_id` as a query parameter on money endpoints;
replace this with authenticated principal identity before production use.

Example:
```bash
curl -X POST http://localhost:8000/users -H 'Content-Type: application/json' \\
  -d '{"name":"Asha","email":"asha@example.com","phone":"9000000001"}'
```
Create system cash-in/cash-out accounts via `/admin/system-accounts`, then create wallets.
`POST /wallets/{wallet_id}/topups?user_id=1` accepts `{"amount_paise":50000}`.
