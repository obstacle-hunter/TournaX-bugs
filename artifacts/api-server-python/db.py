import os
import psycopg2
from psycopg2 import pool
from psycopg2.extras import RealDictCursor
import contextlib

DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL environment variable must be set")

_pool = pool.ThreadedConnectionPool(2, 20, DATABASE_URL)


@contextlib.contextmanager
def get_conn():
    conn = _pool.getconn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        _pool.putconn(conn)


def query(sql, params=None):
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, params)
            try:
                return [dict(r) for r in cur.fetchall()]
            except Exception:
                return []


def query_one(sql, params=None):
    rows = query(sql, params)
    return rows[0] if rows else None


def execute(sql, params=None):
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, params)
            try:
                rows = [dict(r) for r in cur.fetchall()]
                return rows
            except Exception:
                return []


def execute_transaction(fn):
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            return fn(cur)
