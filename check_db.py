
import sqlite3
from pathlib import Path

db_path = Path("data") / "gmep.db"

print("Database location:", db_path.resolve())

if not db_path.exists():
    print("ERROR: Database file does not exist.")
else:
    connection = sqlite3.connect(str(db_path))

    try:
        query = """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            ORDER BY name;
        """

        tables = connection.execute(query).fetchall()

        print("\nExisting database tables:")

        for table in tables:
            print("-", table[0])

    finally:
        connection.close()
