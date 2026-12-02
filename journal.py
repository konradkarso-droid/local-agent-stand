"""Shared task journal: one SQLite row per delegation, readable as a receipt."""

from contextlib import closing, contextmanager
import sqlite3


class Journal:
    def __init__(self, path):
        self.path = path
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.touch(mode=0o600, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS journal
                       (id TEXT PRIMARY KEY, origin TEXT NOT NULL, digest TEXT NOT NULL,
                        status TEXT NOT NULL, result TEXT)""")

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def finish(self, key, status, result):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE journal SET status=?, result=? WHERE id=?", (status, result, key))

    def receipt(self, key):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT status, result FROM journal WHERE id=?", (key,)).fetchone()
        if row is None:
            return None
        status, result = row
        return {"state": "unknown" if status == "running" else status, "text": result}
