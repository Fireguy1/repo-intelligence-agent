"""Persistent issue fixture and a durable issue-publication journal."""

import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from .tools import ISSUES, REPORTS


# The web assistant has a richer fixture than the four-row CLI example.
SAMPLE = ISSUES + tuple(
    (i, f"{task} {component}", "closed" if i % 3 == 0 else "open", label)
    for i, (task, label, component) in enumerate(
        ((task, label, component)
         for task, label in [("Document", "documentation"), ("Fix timeout in", "bug"),
                             ("Test", "testing"), ("Improve", "enhancement")]
         for component in ["search", "issue export", "approval recovery", "index refresh",
                           "session expiry", "routing", "query validation"]), start=5)
)


class Store:
    def __init__(self, path: Path):
        self.path = path.resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS sample_issues(
                    id INTEGER PRIMARY KEY, title TEXT, status TEXT, label TEXT
                );
                CREATE TABLE IF NOT EXISTS publications(
                    id TEXT PRIMARY KEY, status TEXT NOT NULL, result TEXT NOT NULL
                );
            """)
            db.executemany("INSERT OR IGNORE INTO sample_issues VALUES (?, ?, ?, ?)", SAMPLE)

    @contextmanager
    def connect(self, *, read_only: bool = False):
        path = self.path.as_uri() + "?mode=ro" if read_only else str(self.path)
        with closing(sqlite3.connect(path, uri=read_only, timeout=10)) as db, db:
            yield db

    def summary(self, group: str) -> list[tuple[str, int]]:
        statement = REPORTS[group].replace("FROM issues", "FROM sample_issues")
        with self.connect(read_only=True) as db:
            return db.execute(statement).fetchall()

    def claim(self, action_id: str) -> tuple[bool, dict]:
        with self.connect() as db:
            inserted = db.execute(
                "INSERT OR IGNORE INTO publications VALUES (?, 'sending', '{}')", (action_id,)
            ).rowcount
            status, result = db.execute(
                "SELECT status, result FROM publications WHERE id = ?", (action_id,)
            ).fetchone()
        return bool(inserted), {"status": status, **json.loads(result)}

    def record(self, action_id: str, status: str, result: dict) -> dict:
        with self.connect() as db:
            db.execute("UPDATE publications SET status = ?, result = ? WHERE id = ?",
                       (status, json.dumps(result), action_id))
        return {"status": status, **result}
