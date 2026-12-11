# Isolation lab (run in two psql terminals)

Create a test account and set balance to 10000 paise. In session A:
```sql
BEGIN;
SELECT balance_paise FROM accounts WHERE id = 1;
```
In session B:
```sql
UPDATE accounts SET balance_paise = balance_paise - 100 WHERE id = 1;
COMMIT;
```
Back in A under READ COMMITTED:
```sql
SELECT balance_paise FROM accounts WHERE id = 1;
COMMIT;
```
The second SELECT can see B's committed value because READ COMMITTED takes a fresh snapshot per statement.

Repeat after:
```sql
BEGIN ISOLATION LEVEL REPEATABLE READ;
```
Session A continues to see its transaction snapshot.

For SERIALIZABLE, have both sessions read a shared invariant and then update different rows based on it. PostgreSQL may abort one with SQLSTATE `40001` (serialization_failure); callers must retry the whole transaction.

The transfer service uses READ COMMITTED plus explicit row locks. The locks serialize competing updates to the same wallet; SERIALIZABLE adds predicate-conflict detection and can increase abort/retry rates.
