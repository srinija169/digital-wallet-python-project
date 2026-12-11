import time, logging
from .db import pool
from .reconciliation import run_reconciliation
from .config import settings

logging.basicConfig(level=logging.INFO)
if __name__ == "__main__":
    while True:
        try:
            with pool.connection() as conn:
                print("nightly reconciliation:", run_reconciliation(conn))
        except Exception:
            logging.exception("reconciliation failed")
        time.sleep(settings.reconciliation_interval_seconds)
