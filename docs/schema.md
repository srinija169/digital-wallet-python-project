# Schema design

## Noun inventory
| Noun | Table? | Reason |
|---|---|---|
| User | `users` | Stores identity/contact/KYC attributes. |
| Wallet | `accounts` | Wallet is an account owned by a user. |
| System account | `accounts` | Same balance/ledger behavior; `user_id` is NULL. |
| Transfer | `transfers` | Business event describing movement. |
| Ledger entry | `ledger_entries` | Immutable debit/credit line. |
| Idempotency key | `idempotency_keys` | Stores request hash and original response. |
| Status audit | `transfer_status_audit` | Records every status transition. |
| Fraud rule | `risk_rules` | Configurable thresholds/actions. |
| Fraud flag | `risk_flags` | Records rule match and explanation. |
| Reconciliation run | `reconciliation_runs` | One row per nightly/manual run. |
| Reconciliation problem | `reconciliation_problems` | One row per mismatch. |
| Job lock | `job_locks` | Prevents overlapping reconciliation runs. |

## Cardinalities
- `users 1 -> many accounts`; each wallet belongs to one user.
- `transfers 1 -> many ledger_entries`.
- `accounts 1 -> many ledger_entries`.
- `users 1 -> many idempotency_keys`.
- `transfers 1 -> many status audit records` and `risk_flags`.
- `reconciliation_runs 1 -> many reconciliation_problems`.
- A reversal transfer optionally references one original transfer.

## ER diagram
```mermaid
erDiagram
  USERS ||--o{ ACCOUNTS : owns
  ACCOUNTS ||--o{ LEDGER_ENTRIES : posts
  TRANSFERS ||--|{ LEDGER_ENTRIES : contains
  USERS ||--o{ IDEMPOTENCY_KEYS : submits
  TRANSFERS ||--o{ TRANSFER_STATUS_AUDIT : audits
  TRANSFERS ||--o{ RISK_FLAGS : flags
  RECONCILIATION_RUNS ||--o{ RECONCILIATION_PROBLEMS : reports
  TRANSFERS }o--o| TRANSFERS : reverses
```

## Design questions
- **Balance:** store and compute. Stored balance makes reads fast; ledger-derived balance is the audit truth. Reconciliation detects divergence.
- **One accounts table:** wallets and system accounts participate in the same ledger and balance logic. `account_type` and nullable `user_id` distinguish them.
- **External data:** email and phone are user-controlled and can change or be reused; generated BIGINT IDs are stable primary keys.
- **Money:** integer paise in BIGINT avoids floating-point rounding.
- **Immutability:** a trigger blocks UPDATE/DELETE on ledger entries. Corrections must be represented by a reversal transfer.
