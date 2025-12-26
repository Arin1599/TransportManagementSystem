
#!/usr/bin/env python3
"""
Simple SQLite migration runner for the Truck Management System (TMS).

- Applies migrations in numeric order from db/migrations/*.sql
- Records applied versions in schema_version table.
- Enables FK enforcement and WAL for the session.

Usage:
  python db/migrate.py
"""

import os
import glob
import sqlite3
from datetime import datetime, timezone


DB_PATH = os.path.join(os.path.dirname(__file__), "tms.db")
MIGRATIONS_DIR = os.path.join(os.path.dirname(__file__), "migrations")


def ensure_schema_version(conn: sqlite3.Connection) -> None:
    """Ensure FK & WAL are enabled and schema_version table exists."""
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_version (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            version TEXT NOT NULL UNIQUE,
            applied_at TEXT NOT NULL
        );
        """
    )


def get_applied_versions(conn: sqlite3.Connection) -> set[str]:
    """Return a set of already applied migration version IDs."""
    cur = conn.cursor()
    cur.execute("SELECT version FROM schema_version ORDER BY version")
    return {row[0] for row in cur.fetchall()}


def find_migrations() -> list[tuple[str, str]]:
    """
    Find migration files in MIGRATIONS_DIR.
    Each migration file should be named like '001_init.sql'.
    Returns list of tuples: (version_id, full_path), sorted by filename.
    """
    files = sorted(glob.glob(os.path.join(MIGRATIONS_DIR, "*_*.sql")))
    return [(os.path.splitext(os.path.basename(f))[0], f) for f in files]


def apply_migration(conn: sqlite3.Connection, version: str, path: str) -> None:
    """Execute the SQL script and record it in schema_version."""
    with open(path, "r", encoding="utf-8") as f:
        sql = f.read()

    # Execute the migration script
    conn.executescript(sql)

    # Record as applied (UTC timestamp)
    applied_at = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "INSERT INTO schema_version(version, applied_at) VALUES (?, ?)",
        (version, applied_at),
    )
    conn.commit()


def main() -> None:
    os.makedirs(MIGRATIONS_DIR, exist_ok=True)

    # Connect to DB
    conn = sqlite3.connect(DB_PATH)
    try:
        ensure_schema_version(conn)

        applied = get_applied_versions(conn)
        migrations = find_migrations()

        # Filter pending migrations
        pending = [(v, p) for v, p in migrations if v not in applied]

        if not migrations:
            print("No migrations found in:", MIGRATIONS_DIR)
            return

        if not pending:
            latest = sorted(applied)[-1] if applied else "none"
            print("No pending migrations. DB is up-to-date at:", latest)
            return

        # Apply in order
        print(f"Found {len(pending)} pending migration(s).")
        for version, path in pending:
            print(f"Applying {version} from {path} ...")
            apply_migration(conn, version, path)

        print("✅ Done. Applied", len(pending), "migration(s).")

    finally:
        conn.close()


if __name__ == "__main__":
    main()
