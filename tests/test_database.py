import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from app.models import Exam, ExamRevision


def test_schema_contains_core_tables(test_engine):
    names = set(inspect(test_engine).get_table_names())
    expected = {
        "exams", "exam_revisions", "questions", "question_options",
        "attempts", "responses", "results", "graph_outbox",
    }
    assert expected.issubset(names)


def test_exam_revision_number_is_unique(db_session):
    exam = Exam(title="Sample")
    db_session.add(exam)
    db_session.flush()
    db_session.add_all([
        ExamRevision(exam_id=exam.id, revision_number=1, duration_seconds=1800),
        ExamRevision(exam_id=exam.id, revision_number=1, duration_seconds=1800),
    ])
    with pytest.raises(IntegrityError):
        db_session.commit()
