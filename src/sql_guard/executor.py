"""Run validated SQL against SQLite in read-only mode with a time limit."""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from sql_guard.policy import Policy


class ExecutionError(Exception):
    """Raised when the database rejects or interrupts a query."""


def execute_readonly(
    db_path: str | Path, sql: str, policy: Policy | None = None
) -> tuple[tuple[str, ...], list[tuple]]:
    """Run ``sql`` and return (column names, rows), capped at ``policy.max_rows``."""
    policy = policy or Policy()
    uri = f"file:{Path(db_path).resolve()}?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True)
    except sqlite3.Error as exc:
        raise ExecutionError(str(exc)) from exc

    deadline = time.monotonic() + policy.timeout_seconds
    conn.set_progress_handler(lambda: int(time.monotonic() > deadline), 10_000)
    try:
        cursor = conn.execute(sql)
        columns = tuple(desc[0] for desc in cursor.description or ())
        rows = [tuple(row) for row in cursor.fetchmany(policy.max_rows)]
    except sqlite3.Error as exc:
        message = "query timed out" if "interrupted" in str(exc) else str(exc)
        raise ExecutionError(message) from exc
    finally:
        conn.close()
    return columns, rows
