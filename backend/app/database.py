import os
import oracledb
from dotenv import load_dotenv

load_dotenv()

# Return CLOB columns directly as strings
oracledb.defaults.fetch_lobs = False

pool = None


def init_db_pool():
    global pool
    pool = oracledb.create_pool(
        user=os.getenv("ORACLE_USER"),
        password=os.getenv("ORACLE_PASSWORD"),
        dsn=os.getenv("ORACLE_DSN"),
        min=1,
        max=5,
        increment=1,
    )


def close_db_pool():
    global pool
    if pool:
        pool.close()


def get_connection():
    if pool is None:
        raise RuntimeError("Database pool is not initialized.")
    return pool.acquire()
