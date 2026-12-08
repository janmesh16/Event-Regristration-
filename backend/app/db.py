from contextlib import contextmanager
import pymysql
from pymysql.cursors import DictCursor


def get_db_connection(db_params: dict) -> pymysql.connections.Connection:
    """Create a transactional MySQL connection using DictCursor and utf8mb4."""
    return pymysql.connect(
        host=db_params['host'],
        port=int(db_params['port']),
        user=db_params['user'],
        password=db_params['password'],
        database=db_params['database'],
        charset='utf8mb4',
        cursorclass=DictCursor,
        autocommit=False,
        connect_timeout=5,
        read_timeout=10,
        write_timeout=10,
    )


@contextmanager
def db_transaction(db_params: dict):
    """
    Context manager providing an explicit ACID transaction.
    Commits cleanly on success and rolls back on any error before closing.
    """
    conn = get_db_connection(db_params)
    try:
        conn.begin()
        yield conn
        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        try:
            conn.close()
        except Exception:
            pass
