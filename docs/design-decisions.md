# Design decisions and trade-offs

1. Use `READ COMMITTED` with explicit `SELECT ... FOR UPDATE` locks on both accounts.
2. Lock account IDs in ascending order to avoid the common A->B / B->A deadlock pattern.
3. Check the source balance only after obtaining its lock.
4. Insert transfer, ledger rows, balance updates, audit and idempotency response in one transaction.
5. Keep ledger entries immutable; status can change and is audited separately.
6. Store request hash with each idempotency key. Same key + same body replays response; different body returns 422.
7. Keep fraud decisions deterministic. The language model is not permitted to approve/reject transfers or write SQL.
8. Reconciliation runs at REPEATABLE READ and records mismatches without repairing them.

## Production gaps to close
Authentication and caller ownership enforcement, fee/reversal flows, stronger rule evaluation,
LLM provider integration and schema validation, cursor pagination, API rate limiting,
structured observability, secrets rotation, and load/performance tests.
