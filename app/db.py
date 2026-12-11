from psycopg_pool import ConnectionPool
from .config import settings

pool = ConnectionPool(settings.database_url, min_size=1, max_size=10, open=True)

def get_conn():
    return pool.connection()
