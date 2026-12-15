
import sqlite3
from pathlib import Path

expected_tables = {
    "user_profiles",
    "source_documents",
    "parser_runs",
    "exams",
    "exam_revisions",
    "questions",
    "question_options",
    "matrix_rows",
    "matrix_cells",
    "attempts",
    "responses",
    "results",
    "graph_outbox",
}

db = Path("data/gmep.db").resolve()

with sqlite3.connect(db) as conn:
    actual_tables = {
        row[0]
        for row in conn.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
        """)
    }

    missing = expected_tables - actual_tables

    print("Expected tables:", len(expected_tables))
    print("Found tables:", len(expected_tables & actual_tables))
    print("Missing tables:", sorted(missing))

    if missing:
        print("STOP: Do not stamp the migration.")
    else:
        print("All expected application tables exist.")
