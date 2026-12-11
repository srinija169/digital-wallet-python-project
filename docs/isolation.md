# Transaction isolation and concurrency notes

The money movement path uses PostgreSQL transactions and locks all participating account rows in ascending account ID order with `SELECT ... FOR UPDATE`. This reduces deadlock risk when two transfers touch the same accounts in opposite directions. The balance check is performed after locks are acquired, then transfer, ledger entries, account balance updates, audit record and idempotency response are committed together.

The application uses PostgreSQL's default READ COMMITTED isolation for money movements. Reconciliation switches its transaction to REPEATABLE READ and uses a row-level job lock to prevent overlapping runs.

## Important limitation

The repository includes the locking strategy but does not include recorded benchmark output for 100 concurrent transfers repeated 20 times. Run that acceptance experiment against PostgreSQL before claiming a measured throughput or zero-deadlock result. SQLite is not an equivalent substitute for PostgreSQL row-lock behavior.
