"""
Database storage for the dashboard's approved viewers.

Each function takes `connect`, which opens a Postgres connection that returns
rows as dicts. Leaving its `with` block commits, or rolls back on an error, so
every change is saved together with its log entry. Callers check permissions.
"""

from __future__ import annotations

from pathlib import Path

_SCHEMA_FILE = Path(__file__).with_name("access_schema.sql")


def ensure_schema(connect) -> None:
    """Create the tables if they don't exist yet.

    Checks first: CREATE TABLE IF NOT EXISTS needs permission to create tables
    even when they already exist, for example after an admin ran the SQL file.
    """
    with connect() as conn:
        row = conn.execute(
            """
            SELECT to_regclass('dashboard_access_users') IS NOT NULL
               AND to_regclass('dashboard_access_log') IS NOT NULL AS ready
            """
        ).fetchone()
        if not row["ready"]:
            conn.execute(_SCHEMA_FILE.read_text(encoding="utf-8"))


def load_users(connect) -> list[dict]:
    with connect() as conn:
        return conn.execute(
            "SELECT email, added_by, added_at FROM dashboard_access_users ORDER BY email"
        ).fetchall()


def load_log(connect, limit: int = 50) -> list[dict]:
    with connect() as conn:
        return conn.execute(
            """
            SELECT changed_at, action, email, changed_by
            FROM dashboard_access_log ORDER BY id DESC LIMIT %s
            """,
            (limit,),
        ).fetchall()


def _log_change(conn, action: str, email: str, changed_by: str) -> None:
    conn.execute(
        "INSERT INTO dashboard_access_log (action, email, changed_by) VALUES (%s, %s, %s)",
        (action, email, changed_by),
    )


def add_user(connect, email: str, changed_by: str) -> bool:
    """Approve an email. Returns False if it was already approved."""
    with connect() as conn:
        added = conn.execute(
            """
            INSERT INTO dashboard_access_users (email, added_by) VALUES (%s, %s)
            ON CONFLICT (email) DO NOTHING
            """,
            (email, changed_by),
        ).rowcount == 1
        if added:
            _log_change(conn, "added", email, changed_by)
        return added


def remove_user(connect, email: str, changed_by: str) -> bool:
    """Remove an email. Returns False if it was already removed."""
    with connect() as conn:
        removed = conn.execute(
            "DELETE FROM dashboard_access_users WHERE email = %s", (email,)
        ).rowcount == 1
        if removed:
            _log_change(conn, "removed", email, changed_by)
        return removed
