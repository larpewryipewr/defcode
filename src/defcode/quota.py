"""Local token budget for Puter requests: 750 000 tokens per 5-hour window.

This is a guard rail on this computer, not a server-side quota: the database
belongs to the user, and Puter bills the signed-in account independently.
"""

from __future__ import annotations

import sqlite3
import time
from contextlib import contextmanager

from defcode.config import config_dir

LIMIT = 750_000
WINDOW = 5 * 60 * 60
MIN_OUTPUT = 1024


class QuotaError(RuntimeError):
    pass


def wait_text(reset_at: int) -> str:
    seconds = max(0, reset_at - int(time.time()))
    return f"{seconds // 3600}h {seconds % 3600 // 60}m"


@contextmanager
def _window():
    """Yield the current [started, used] pair under an exclusive write lock."""
    path = config_dir() / "puter-usage.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=15, isolation_level=None)
    try:
        db.execute("CREATE TABLE IF NOT EXISTS budget (id INTEGER PRIMARY KEY, started INTEGER, used INTEGER)")
        db.execute("BEGIN IMMEDIATE")
        now = int(time.time())
        row = db.execute("SELECT started, used FROM budget WHERE id = 1").fetchone()
        state = list(row) if row and now < row[0] + WINDOW else [now, 0]
        yield state
        # An untouched window is not stored, so reading the usage never starts the clock.
        if state[1] > 0 or row:
            db.execute("REPLACE INTO budget VALUES (1, ?, ?)", state)
        db.execute("COMMIT")
    finally:
        db.close()


def status() -> dict[str, int]:
    with _window() as (started, used):
        return {"limit": LIMIT, "used": used, "remaining": max(0, LIMIT - used), "reset_at": started + WINDOW}


def reserve(input_estimate: int, output_cap: int) -> tuple[int, int, int]:
    """Hold budget before a request. Returns (reserved, max_output, window_start)."""
    with _window() as state:
        max_output = min(output_cap, LIMIT - state[1] - input_estimate)
        if max_output < MIN_OUTPUT:
            raise QuotaError(
                f"Helium limit: {state[1]:,} of {LIMIT:,} tokens used in this 5-hour window; "
                f"this request needs about {input_estimate + MIN_OUTPUT:,}. Resets in {wait_text(state[0] + WINDOW)}."
            )
        reserved = input_estimate + max_output
        state[1] += reserved
        return reserved, max_output, state[0]


def settle(reserved: int, actual: int, window_start: int) -> None:
    """Replace a reservation with what the request really used."""
    with _window() as state:
        if state[0] == window_start:
            state[1] = max(0, state[1] - reserved + actual)
