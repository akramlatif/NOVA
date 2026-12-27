"""Local dashboard accounts. Each operation owns its SQLite connection."""
from contextlib import closing
from pathlib import Path
import secrets
import sqlite3


class DashboardAccounts:
    def __init__(self, path: Path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS accounts (
                    username TEXT PRIMARY KEY,
                    account_id TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)

    def register(self, username: str, password_hash: str) -> str | None:
        """A concurrent signup cannot overwrite an existing account."""
        account_id = secrets.token_hex(16)
        with closing(sqlite3.connect(self.path)) as db, db:
            row = db.execute(
                "INSERT INTO accounts(username, account_id, password_hash) VALUES (?, ?, ?) "
                "ON CONFLICT(username) DO NOTHING",
                (username, account_id, password_hash),
            )
            return account_id if row.rowcount else None

    def lookup(self, username: str) -> sqlite3.Row | None:
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            return db.execute(
                "SELECT account_id, password_hash FROM accounts WHERE username = ?", (username,)
            ).fetchone()
