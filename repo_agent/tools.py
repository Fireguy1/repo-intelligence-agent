"""Local issue summaries and Markdown draft previews."""

import sqlite3
from contextlib import closing


ISSUES = (
    (1, "Improve search ranking", "open", "enhancement"),
    (2, "Document local setup", "closed", "documentation"),
    (3, "Add empty-result message", "open", "bug"),
    (4, "Test symbols in nested folders", "open", "testing"),
)
REPORTS = {
    "status": "SELECT status, COUNT(*) FROM issues GROUP BY status ORDER BY status",
    "label": "SELECT label, COUNT(*) FROM issues GROUP BY label ORDER BY label",
}


def issue_counts(group: str) -> list[tuple[str, int]]:
    """Return a read-only grouped count over bundled sample issues."""
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.execute("CREATE TABLE issues(id INTEGER, title TEXT, status TEXT, label TEXT)")
        connection.executemany("INSERT INTO issues VALUES (?, ?, ?, ?)", ISSUES)
        connection.execute("PRAGMA query_only = ON")
        return connection.execute(REPORTS[group]).fetchall()


def draft_issue(title: str, body: str) -> str:
    """Prepare local Markdown for review."""
    title = " ".join(title.split())
    if not title:
        raise ValueError("Provide a title for the draft.")
    return f"# {title}\n\n{body.strip()}\n"
