"""Generate issue queries with schema context and execute under SQLite restrictions."""

import re
import sqlite3

from langchain_core.tools import tool
from pydantic import BaseModel


class Statement(BaseModel):
    sql: str


def allow_read(op, table, column, database, trigger):
    if op == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if op == sqlite3.SQLITE_READ and table == "sample_issues" and database in ("main", None):
        return sqlite3.SQLITE_OK
    if op == sqlite3.SQLITE_FUNCTION and column in {
        "count", "min", "max", "avg", "sum", "lower", "upper", "length", "like", "round"
    }:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def query(store, sql):
    sql = sql.strip().removesuffix(";").strip()
    if len(sql) > 2000 or not re.match(r"(?i)^select\b", sql) or ";" in sql:
        raise ValueError("Only a single SELECT is allowed.")
    with store.connect(read_only=True) as db:
        db.execute("PRAGMA query_only=ON")
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 65536)
        db.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 12)
        db.setlimit(sqlite3.SQLITE_LIMIT_EXPR_DEPTH, 32)
        db.set_authorizer(allow_read)
        db.set_progress_handler(lambda: 1, 100000)
        cursor = db.execute(sql)
        rows = cursor.fetchmany(51)
        return {"columns": [d[0] for d in cursor.description], "rows": rows[:50],
                "truncated": len(rows) > 50, "sql": sql, "source": "sample issues"}


def make_reporter(store, model):
    from langchain_community.agent_toolkits import SQLDatabaseToolkit
    from langchain_community.utilities import SQLDatabase
    from sqlalchemy import create_engine

    engine = create_engine("sqlite://", creator=lambda: sqlite3.connect(
        store.path.as_uri() + "?mode=ro", uri=True))
    try:
        database = SQLDatabase(engine, include_tables=["sample_issues"], sample_rows_in_table_info=0)
        schema = SQLDatabaseToolkit(db=database, llm=model).get_context()["table_info"]
    finally:
        engine.dispose()
    generate = model.with_structured_output(Statement)

    @tool
    def query_issues(question: str) -> dict:
        """Answer a reporting question with one read-only query on the sample issues."""
        try:
            result = generate.invoke([
                ("system", "Return one SQLite SELECT for the question. No comments or markdown. "
                 "Use only this table: " + schema + ". Status is open or closed. Labels are "
                 "documentation, bug, enhancement or testing. Return empty SQL for writes."),
                ("human", question),
            ])
            return query(store, result.sql)
        except Exception:
            return {"message": "Could not run a safe read-only issue query. Try count issues by status."}

    return query_issues
