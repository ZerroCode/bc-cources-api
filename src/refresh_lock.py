"""Serialize batch imports for one institution and term in the same database."""

import hashlib
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import text

from .storage import database


@contextmanager
def refresh_lock(institution, term):
    engine = database()
    digest = hashlib.sha256(f"{institution}\0{term}".encode()).digest()
    if engine.dialect.name == "postgresql":
        # Closing the transaction also releases the lock if the worker crashes.
        key = int.from_bytes(digest[:8], "big", signed=True)
        with engine.begin() as conn:
            yield conn.scalar(text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": key})
        return

    import fcntl

    db_path = Path(engine.url.database).resolve()
    lock = db_path.with_name(f"{db_path.name}.{digest[:8].hex()}.lock")
    # Retain the file so concurrent workers always lock the same inode.
    with lock.open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            acquired = False
        else:
            acquired = True
        yield acquired
