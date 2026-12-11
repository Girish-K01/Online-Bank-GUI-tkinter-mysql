"""SQLite storage: three fixed tables shared by all users, instead of three new tables per user."""

import sqlite3
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY,
    username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    date_of_birth TEXT NOT NULL,
    email         TEXT NOT NULL,
    customer_id   TEXT NOT NULL UNIQUE,
    opened_on     TEXT NOT NULL
);

-- Each user has exactly one of each kind. For savings, balance is money held;
-- for card and loan, it is money owed. All amounts are in cents.
CREATE TABLE IF NOT EXISTS accounts (
    id            INTEGER PRIMARY KEY,
    user_id       INTEGER NOT NULL REFERENCES users(id),
    kind          TEXT NOT NULL CHECK (kind IN ('savings', 'card', 'loan')),
    balance       INTEGER NOT NULL DEFAULT 0 CHECK (balance >= 0),
    interest_from TEXT NOT NULL,             -- interest is settled up to this date
    carry         TEXT NOT NULL DEFAULT '0', -- interest under one cent, kept for next time
    due_date      TEXT,                      -- card: end of interest-free period; loan: repay by
    UNIQUE (user_id, kind)
);

-- The register: one row per change to an account, never edited afterwards.
CREATE TABLE IF NOT EXISTS transactions (
    id            INTEGER PRIMARY KEY,
    account_id    INTEGER NOT NULL REFERENCES accounts(id),
    on_date       TEXT NOT NULL,
    description   TEXT NOT NULL,
    amount        INTEGER NOT NULL,
    balance_after INTEGER NOT NULL
);
"""


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, isolation_level=None)  # transactions are opened by atomic()
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


@contextmanager
def atomic(conn: sqlite3.Connection):
    """Everything inside happens completely or not at all."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")
