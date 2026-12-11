from pathlib import Path
from .db import pool

def main():
    migration_dir = Path(__file__).resolve().parent.parent / "migrations"
    with pool.connection() as conn:
        for migration in sorted(migration_dir.glob("*.sql")):
            conn.execute(migration.read_text())
        conn.commit()

if __name__ == "__main__":
    main()
