"""Migrations must upgrade a database that already holds data (SQLite rebuilds tables)."""
import sqlite3

from alembic import command
from alembic.config import Config

from app.core.config import get_settings


def test_upgrade_preserves_existing_rows(tmp_path, monkeypatch):
    db = tmp_path / "old.db"
    monkeypatch.setattr(get_settings(), "database_url", f"sqlite:///{db.as_posix()}")
    cfg = Config("alembic.ini")
    command.upgrade(cfg, "0002_question_assets")
    con = sqlite3.connect(db)
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("INSERT INTO user_profiles (id, display_name, created_at) "
                "VALUES ('u1','Local','2026-01-01')")
    con.execute("INSERT INTO exams (id, title, created_at) VALUES ('e1','Old','2026-01-01')")
    con.execute("INSERT INTO exam_revisions (id, exam_id, revision_number, duration_seconds, "
                "max_attempts, status) VALUES ('r1','e1',1,600,3,'PUBLISHED')")
    con.execute("INSERT INTO attempts (id, exam_id, exam_revision_id, user_profile_id, "
                "attempt_number, status, started_at, deadline_at) VALUES "
                "('a1','e1','r1','u1',1,'SUBMITTED','2026-01-01','2026-01-01')")
    con.commit()
    con.close()

    command.upgrade(cfg, "head")

    con = sqlite3.connect(db)
    assert con.execute("SELECT access_mode, exam_number FROM exams").fetchall() == [("ALL", None)]
    assert con.execute("SELECT role, is_active FROM user_profiles").fetchall() == [("CANDIDATE", 1)]
    assert con.execute("SELECT count(*) FROM attempts").fetchone() == (1,)
    con.close()
