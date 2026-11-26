from __future__ import annotations

from contextlib import contextmanager
import logging
import os
import queue
import threading
from typing import Any, Generator, Sequence

import psycopg2
from psycopg2 import errors, extensions
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

from .exceptions import ConnectionLostError, DatabaseError, DuplicateError, ValidationError

logger = logging.getLogger(__name__)


def _query_error(exc: Exception, what: str) -> DatabaseError:
    if isinstance(exc, (psycopg2.OperationalError, psycopg2.InterfaceError)):
        return ConnectionLostError(f"{what}: {exc}")
    return DatabaseError(f"{what}: {exc}")

load_dotenv()

try:
    DEC2FLOAT = extensions.new_type(
        extensions.DECIMAL.values,
        "DEC2FLOAT",
        lambda value, curs: float(value) if value is not None else None,
    )
    extensions.register_type(DEC2FLOAT)
except Exception as e:
    logger.debug("Failed to register DEC2FLOAT typecaster: %s", e)


POOL_MAX = int(os.getenv("DB_POOL_MAX", "10"))
POOL_WAIT_SECONDS = 30


class DatabaseConnection:
    def __init__(
        self,
        host: str | None = None,
        port: int | str | None = None,
        dbname: str | None = None,
        user: str | None = None,
        password: str | None = None,
    ) -> None:
        self.host = host or os.getenv("DB_HOST", "localhost")
        self.port = int(port or os.getenv("DB_PORT", 5432))
        self.dbname = dbname or os.getenv("DB_NAME", "MMM")
        self.user = user or os.getenv("DB_USER", "postgres")
        self.password = password or os.getenv("DB_PASSWORD", "")
        self._shared_conn: psycopg2.extensions.connection | None = None
        self._idle: queue.LifoQueue[psycopg2.extensions.connection] = queue.LifoQueue()
        self._slots = threading.BoundedSemaphore(POOL_MAX)

    def _acquire(self) -> psycopg2.extensions.connection:
        if self._shared_conn is not None and not self._shared_conn.closed:
            return self._shared_conn
        if not self._slots.acquire(timeout=POOL_WAIT_SECONDS):
            raise ConnectionLostError("Cơ sở dữ liệu đang bận, hãy thử lại sau ít giây.")
        try:
            while True:
                try:
                    conn = self._idle.get_nowait()
                except queue.Empty:
                    return self.connect()
                if not conn.closed:
                    return conn
        except BaseException:
            self._slots.release()
            raise

    def _release(self, conn: psycopg2.extensions.connection) -> None:
        if conn is self._shared_conn:
            return
        try:
            healthy = not conn.closed and conn.get_transaction_status() == extensions.TRANSACTION_STATUS_IDLE
            if healthy:
                self._idle.put(conn)
            else:
                conn.close()
        except Exception:
            try:
                conn.close()
            except Exception:
                pass
        finally:
            self._slots.release()

    def connect(self) -> psycopg2.extensions.connection:
        if self._shared_conn is not None and not self._shared_conn.closed:
            return self._shared_conn

        try:
            conn = psycopg2.connect(
                host=self.host,
                port=self.port,
                dbname=self.dbname,
                user=self.user,
                password=self.password,
            )
            return conn
        except psycopg2.Error as exc:
            logger.error(
                "Failed to connect to PostgreSQL at '%s:%s/%s': %s",
                self.host,
                self.port,
                self.dbname,
                exc,
            )
            raise ConnectionLostError(f"Failed to connect to database: {exc}") from exc

    def close(self) -> None:
        while True:
            try:
                idle = self._idle.get_nowait()
            except queue.Empty:
                break
            try:
                idle.close()
            except Exception:
                pass
        if self._shared_conn is not None:
            try:
                if not self._shared_conn.closed:
                    self._shared_conn.close()
            except Exception:
                pass
            self._shared_conn = None

    @contextmanager
    def cursor(self) -> Generator[RealDictCursor, None, None]:
        conn = self._acquire()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        try:
            yield cur
            conn.commit()
        except errors.UniqueViolation as exc:
            conn.rollback()
            logger.warning("Unique constraint violated: %s", exc)
            raise DuplicateError(f"Unique constraint violated: {exc}") from exc
        except (errors.ForeignKeyViolation, errors.NotNullViolation, errors.CheckViolation) as exc:
            conn.rollback()
            logger.warning("Constraint violated: %s", exc)
            raise ValidationError(f"Integrity constraint violated: {exc}") from exc
        except psycopg2.IntegrityError as exc:
            conn.rollback()
            logger.warning("Integrity error: %s", exc)
            raise ValidationError(f"Integrity constraint violated: {exc}") from exc
        except psycopg2.Error as exc:
            conn.rollback()
            logger.error("Database query failed: %s", exc)
            raise _query_error(exc, "Database query error") from exc
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
            self._release(conn)

    @contextmanager
    def transaction(self) -> Generator[psycopg2.extensions.connection, None, None]:
        conn = self._acquire()
        try:
            yield conn
            conn.commit()
        except errors.UniqueViolation as exc:
            conn.rollback()
            raise DuplicateError(f"Unique constraint violated: {exc}") from exc
        except (errors.ForeignKeyViolation, errors.NotNullViolation, errors.CheckViolation, psycopg2.IntegrityError) as exc:
            conn.rollback()
            raise ValidationError(f"Integrity constraint violated: {exc}") from exc
        except psycopg2.Error as exc:
            conn.rollback()
            logger.error("Database transaction failed: %s", exc)
            raise _query_error(exc, "Transaction failed") from exc
        except Exception:
            conn.rollback()
            raise
        finally:
            self._release(conn)

    def execute(self, sql: str, params: Sequence[Any] | dict[str, Any] = ()) -> list[dict[str, Any]]:
        with self.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()

    def execute_one(
        self, sql: str, params: Sequence[Any] | dict[str, Any] = ()
    ) -> dict[str, Any] | None:
        with self.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchone()

    def execute_write(
        self, sql: str, params: Sequence[Any] | dict[str, Any] = ()
    ) -> int:
        stripped = sql.strip()
        upper_sql = stripped.upper()

        is_insert = upper_sql.startswith("INSERT")
        has_returning = "RETURNING" in upper_sql

        with self.cursor() as cur:
            if is_insert and not has_returning:
                try:
                    tokens = stripped.split()
                    into_idx = -1
                    for idx, tok in enumerate(tokens):
                        if tok.upper() == "INTO":
                            into_idx = idx
                            break
                    if into_idx != -1 and into_idx + 1 < len(tokens):
                        tbl = tokens[into_idx + 1].strip("();,").split("(")[0]
                        id_col = "id"
                        if tbl.endswith("s"):
                            id_col = f"{tbl[:-1]}_id"
                        if tbl in ("model_metrics", "model_coefficients", "model_roi"):
                            id_col = "id"
                        elif tbl == "dataset_columns":
                            id_col = "column_id"
                        elif tbl == "pipeline_runs":
                            id_col = "run_id"

                        query_with_ret = f"{stripped.rstrip(';')} RETURNING {id_col};"
                        cur.execute(query_with_ret, params)
                        ret = cur.fetchone()
                        if ret and id_col in ret:
                            return ret[id_col]
                except Exception:
                    conn = cur.connection
                    conn.rollback()

            cur.execute(sql, params)
            if has_returning:
                row = cur.fetchone()
                if row:
                    return list(row.values())[0]
            return cur.rowcount


_default_db: DatabaseConnection | None = None


def get_db(dbname: str | None = None) -> DatabaseConnection:
    global _default_db
    if _default_db is None or (dbname is not None and _default_db.dbname != dbname):
        _default_db = DatabaseConnection(dbname=dbname)
    return _default_db


@contextmanager
def get_cursor() -> Generator[RealDictCursor, None, None]:
    db = get_db()
    with db.cursor() as cur:
        yield cur


def reset_default_db() -> None:
    global _default_db
    if _default_db is not None:
        _default_db.close()
    _default_db = None
