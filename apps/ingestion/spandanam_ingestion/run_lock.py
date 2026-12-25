"""One ingestion run at a time, across every process that uses this database (TDD section 11)."""
from sqlalchemy import Connection, text

from app.core.database import get_engine

_LOCK_KEY = 0x5350414E44  # "SPAND"; any constant works if nothing else uses it


class RunLock:
    """A PostgreSQL advisory lock on its own connection. If the process dies, PostgreSQL frees it."""

    def __init__(self, connection: Connection):
        self._connection = connection

    @classmethod
    def try_acquire(cls) -> "RunLock | None":
        connection = get_engine().connect().execution_options(isolation_level="AUTOCOMMIT")
        try:
            if connection.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": _LOCK_KEY}):
                return cls(connection)
        except BaseException:
            connection.invalidate()
            connection.close()
            raise
        connection.close()
        return None

    def release(self) -> None:
        try:
            self._connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": _LOCK_KEY})
        except Exception:
            # Never return a connection to the pool that may still hold the lock.
            self._connection.invalidate()
        finally:
            self._connection.close()
