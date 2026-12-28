"""SQLite on this computer. Holds sessions, check-ins, advisor requests and the facilitator's review queue."""
import json
import sqlite3
import threading
import time
from pathlib import Path

from .config import ROOT

TABLES = """
CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, state TEXT, updated REAL);
CREATE TABLE IF NOT EXISTS checkins (session_id TEXT, topic TEXT, due REAL, outcome TEXT);
CREATE TABLE IF NOT EXISTS tickets (session_id TEXT, reason TEXT, created REAL, status TEXT DEFAULT 'open');
CREATE TABLE IF NOT EXISTS review_queue (id INTEGER PRIMARY KEY, session_id TEXT, topic TEXT, outcome TEXT,
                                         story TEXT, status TEXT DEFAULT 'waiting for facilitator', created REAL);
"""


class Store:
    def __init__(self, config):
        path = ROOT / config["app"]["database"]
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path, self.local = path, threading.local()
        self.db.executescript(TABLES)

    @property
    def db(self):
        """One connection per thread: several visitors may write at once, and a connection must not be shared."""
        if not hasattr(self.local, "db"):
            self.local.db = sqlite3.connect(self.path, isolation_level=None)
            self.local.db.row_factory = sqlite3.Row
        return self.local.db

    def save_session(self, session_id, state):
        self.db.execute("INSERT OR REPLACE INTO sessions VALUES (?, ?, ?)",
                        (session_id, json.dumps(state, ensure_ascii=False), time.time()))

    def load_session(self, session_id):
        row = self.db.execute("SELECT state FROM sessions WHERE id = ?", (session_id,)).fetchone()
        return json.loads(row["state"]) if row else None

    def sessions(self, owner=""):
        """One visitor's chats, latest first. Never returns another visitor's."""
        rows = self.db.execute("SELECT state, updated FROM sessions ORDER BY updated DESC")
        found = [{**json.loads(r["state"]), "updated": r["updated"]} for r in rows]
        return [s for s in found if s.get("owner", "") == owner]

    def add(self, table, **values):
        columns = ", ".join(values)
        marks = ", ".join("?" * len(values))
        self.db.execute(f"INSERT INTO {table} ({columns}) VALUES ({marks})", tuple(values.values()))

    def set_outcome(self, session_id, outcome):
        self.db.execute("UPDATE checkins SET outcome = ? WHERE session_id = ?", (outcome, session_id))

    def rows(self, table):
        return [dict(r) for r in self.db.execute(f"SELECT * FROM {table}")]

    def forget(self, session_id):
        """Deletes one chat: every row that belongs to it, in every table."""
        self.db.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        for table in ("checkins", "tickets", "review_queue"):
            self.db.execute(f"DELETE FROM {table} WHERE session_id = ?", (session_id,))

    def forget_all(self, owner=""):
        """'Delete my data': everything that belongs to this visitor, and nothing of anyone else's."""
        for session in self.sessions(owner):
            self.forget(session["id"])
