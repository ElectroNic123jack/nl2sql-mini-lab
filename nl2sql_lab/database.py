"""Create synthetic data and run bounded, read-only SQLite queries."""

import sqlite3
import time
from contextlib import closing
from pathlib import Path

import pandas as pd
import sqlglot
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlglot import exp
from sqlglot.errors import SqlglotError

DATA_DIR = Path(__file__).parent / "data"


class QueryError(ValueError):
    """A generated or supplied query cannot be executed by the lab."""


def init_database(path: Path) -> None:
    path = Path(path)
    if path.exists():
        raise FileExistsError(f"Database already exists: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA foreign_keys=ON")
        connection.executescript((DATA_DIR / "schema.sql").read_text(encoding="utf-8"))
        connection.executescript((DATA_DIR / "seed.sql").read_text(encoding="utf-8"))


def _validate(sql: str) -> None:
    if not isinstance(sql, str) or not sql.strip() or len(sql) > 12000:
        raise QueryError("Provide one non-empty SQL query of at most 12000 characters.")
    try:
        statements = [node for node in sqlglot.parse(sql, read="sqlite") if node is not None]
    except (SqlglotError, RecursionError) as error:
        raise QueryError(f"SQL parsing failed: {error}") from None
    if len(statements) != 1 or not isinstance(statements[0], exp.Query):
        raise QueryError("Only one read-only SELECT / WITH query is allowed.")
    if statements[0].find(exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop):
        raise QueryError("Write operations are not allowed inside a query.")


def query(path: Path, sql: str, *, max_rows: int = 200, timeout_seconds: float = 2.0) -> pd.DataFrame:
    """Run one query. Parser checks are backed by a read-only database connection."""
    path = Path(path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Database does not exist: {path}. Run the init command first.")
    if max_rows < 1 or timeout_seconds <= 0:
        raise ValueError("max_rows and timeout_seconds must be positive.")
    _validate(sql)

    def connect():
        connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        connection.execute("PRAGMA query_only=ON")
        connection.enable_load_extension(False)
        deadline = time.monotonic() + timeout_seconds
        connection.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)

        def authorize(action, first, second, _database, _trigger):
            if action in (sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH):
                return sqlite3.SQLITE_DENY
            if action == sqlite3.SQLITE_FUNCTION and (second or first or "").lower() in {
                "load_extension", "readfile", "writefile"
            }:
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        connection.set_authorizer(authorize)
        return connection

    engine = create_engine("sqlite://", creator=connect)
    try:
        with engine.connect() as connection:
            result = connection.execute(text(sql))
            rows = result.fetchmany(max_rows + 1)
            if len(rows) > max_rows:
                raise QueryError(f"Query exceeded row limit ({max_rows}); add LIMIT or aggregate.")
            return pd.DataFrame.from_records([tuple(row) for row in rows], columns=list(result.keys()))
    except (SQLAlchemyError, sqlite3.Error) as error:
        raise QueryError(f"Database rejected query: {error}") from None
    finally:
        engine.dispose()
