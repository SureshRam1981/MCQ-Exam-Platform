
import sqlite3
from pathlib import Path

db_path = Path("data/gmep.db").resolve()

print("Database path:", db_path)

with sqlite3.connect(db_path) as connection:
    result = connection.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
          AND name = 'alembic_version'
    """).fetchone()

    if result:
        revisions = connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchall()

        print("Alembic revisions:", revisions)
    else:
        print("Alembic version table not found.")
