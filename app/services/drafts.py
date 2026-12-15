"""Draft review, validation, publication and revisioning (GMEP-011/012)."""
import hashlib
import json

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.services import exams as exams_svc
from app.models.entities import (
    Exam,
    ExamRevision,
    MatrixCell,
    MatrixRow,
    Option,
    Question,
    utc_now,
)

CHOICE_TYPES = ("SINGLE_SELECT", "MULTI_SELECT")
ALL_TYPES = (*CHOICE_TYPES, "MATRIX")


# ---------- reading ----------

def _options(db: Session, q: Question) -> list[Option]:
    return list(db.scalars(select(Option).where(Option.question_id == q.id)
                           .order_by(Option.display_order)))


def _rows(db: Session, q: Question) -> list[tuple[MatrixRow, list[MatrixCell]]]:
    rows = db.scalars(select(MatrixRow).where(MatrixRow.question_id == q.id)
                      .order_by(MatrixRow.display_order))
    return [(r, list(db.scalars(select(MatrixCell).where(MatrixCell.matrix_row_id == r.id)))) for r in rows]  # cells keep insertion order


def validate_question(db: Session, q: Question) -> list[str]:
    """Return blocking problems for a question (empty list == publishable)."""
    errs: list[str] = []
    if not q.prompt.strip():
        errs.append("Prompt is empty.")
    if q.question_type in CHOICE_TYPES:
        opts = _options(db, q)
        correct = [o for o in opts if o.is_correct]
        if len(opts) < 2:
            errs.append("At least two options are required.")
        if any(not o.option_text.strip() for o in opts):
            errs.append("An option has empty text.")
        if q.question_type == "SINGLE_SELECT" and len(correct) != 1:
            errs.append(f"Single-select needs exactly one correct answer (has {len(correct)}).")
        if q.question_type == "MULTI_SELECT":
            if len(correct) < 2:
                errs.append(f"Multi-select needs at least two correct answers (has {len(correct)}).")
            if q.required_selections != len(correct):
                errs.append("Required selections does not match the number of correct answers.")
    elif q.question_type == "MATRIX":
        rows = _rows(db, q)
        if not rows:
            errs.append("Matrix has no rows.")
        for r, cells in rows:
            placeholder = "(see source page" in r.row_label or "(see image)" in r.row_label
            if placeholder and not json.loads(q.assets_json or "[]"):
                errs.append(f"Row {r.row_key} still has a placeholder label and no image.")
            if len(cells) < 2:
                errs.append(f"Row {r.row_key} needs at least two choices.")
            if sum(c.is_correct for c in cells) != 1:
                errs.append(f"Row {r.row_key} must have exactly one correct choice.")
    else:
        errs.append(f"Question type {q.question_type!r} is not supported; set a type or exclude it.")
    return errs


def revision_for_import(db: Session, source_document_id: str) -> ExamRevision | None:
    """The draft being worked on for an import, else its newest revision."""
    revs = list(db.scalars(select(ExamRevision).where(
        ExamRevision.source_document_id == source_document_id)
        .order_by(ExamRevision.published_at.is_(None).desc(), ExamRevision.revision_number.desc())))
    return next((r for r in revs if r.status == "DRAFT"), revs[0] if revs else None)


def revision_questions(db: Session, rev: ExamRevision) -> list[Question]:
    return list(db.scalars(select(Question).where(Question.exam_revision_id == rev.id)
                           .order_by(Question.question_number)))


def validate_revision(db: Session, rev: ExamRevision, duration: int | None = None) -> dict:
    """Return {'revision': [...], 'questions': {number: [...]}}; both empty == publishable."""
    problems: dict = {"revision": [], "questions": {}}
    dur = rev.duration_seconds if duration is None else duration
    if dur is None or dur <= 0:
        problems["revision"].append("Exam duration must be a positive number of seconds.")
    included = [q for q in revision_questions(db, rev) if q.is_included]
    if not included:
        problems["revision"].append("No questions are included.")
    for q in included:
        errs = validate_question(db, q)
        if errs:
            problems["questions"][q.question_number] = errs
    return problems


def image_urls(q: Question) -> list[str]:
    n = len(json.loads(q.assets_json or "[]"))
    return [f"/api/v1/questions/{q.id}/images/{k}" for k in range(n)]


def serialize_question(db: Session, q: Question, warnings: list[dict] | None = None) -> dict:
    return {
        "question_id": q.id, "number": q.question_number, "type": q.question_type,
        "prompt": q.prompt, "explanation": q.explanation, "included": q.is_included,
        "confidence": q.parser_confidence, "pages": json.loads(q.source_pages_json or "[]"),
        "required_selections": q.required_selections, "images": image_urls(q),
        "options": [{"key": o.option_key, "text": o.option_text, "is_correct": o.is_correct}
                    for o in _options(db, q)],
        "matrix_rows": [
            {"row_key": r.row_key, "label": r.row_label,
             "choices": [{"key": c.choice_key, "is_correct": c.is_correct} for c in cells]}
            for r, cells in _rows(db, q)],
        "warnings": [w for w in (warnings or []) if w.get("question_number") == q.question_number],
        "validation_errors": validate_question(db, q) if q.is_included else [],
    }


# ---------- editing ----------

def _draft_question(db: Session, question_id: str) -> tuple[Question, ExamRevision]:
    q = db.get(Question, question_id)
    if not q:
        raise ApiError(404, "QUESTION_NOT_FOUND", "Unknown question.")
    rev = db.get(ExamRevision, q.exam_revision_id)
    if rev.status != "DRAFT":
        raise ApiError(409, "REVISION_IMMUTABLE",
                       "Published revisions cannot be edited; create a new revision.",
                       {"exam_id": rev.exam_id})
    return q, rev


def update_question(db: Session, question_id: str, changes: dict) -> Question:
    """Apply a partial update. `options` / `matrix_rows`, if given, fully replace existing ones."""
    q, _ = _draft_question(db, question_id)
    if "question_type" in changes:
        if changes["question_type"] not in ALL_TYPES:
            raise ApiError(422, "INVALID_TYPE", f"question_type must be one of {ALL_TYPES}.")
        q.question_type = changes["question_type"]
    for field in ("prompt", "explanation"):
        if field in changes:
            setattr(q, field, changes[field])
    if "included" in changes:
        q.is_included = changes["included"]

    if "options" in changes:
        keys = [o["key"] for o in changes["options"]]
        if len(set(keys)) != len(keys):
            raise ApiError(422, "DUPLICATE_OPTION_KEY", "Option keys must be unique.")
        db.execute(delete(Option).where(Option.question_id == q.id))
        db.flush()
        for order, o in enumerate(changes["options"], start=1):
            db.add(Option(question_id=q.id, option_key=o["key"], option_text=o["text"],
                          is_correct=o["is_correct"], display_order=order))
    if "matrix_rows" in changes:
        old = db.scalars(select(MatrixRow.id).where(MatrixRow.question_id == q.id)).all()
        if old:
            db.execute(delete(MatrixCell).where(MatrixCell.matrix_row_id.in_(old)))
            db.execute(delete(MatrixRow).where(MatrixRow.question_id == q.id))
            db.flush()
        for order, r in enumerate(changes["matrix_rows"], start=1):
            if len(set(r["choices"])) != len(r["choices"]):
                raise ApiError(422, "DUPLICATE_CHOICE", "Row choices must be unique.")
            if r["correct"] not in r["choices"]:
                raise ApiError(422, "INVALID_CORRECT_CHOICE", "correct must be one of choices.")
            row = MatrixRow(question_id=q.id, row_key=f"R{order}", row_label=r["label"],
                            display_order=order)
            db.add(row)
            db.flush()
            for c in r["choices"]:
                db.add(MatrixCell(matrix_row_id=row.id, choice_key=c, choice_label=c,
                                  is_correct=(c == r["correct"])))
    db.flush()
    if q.question_type == "MULTI_SELECT":
        if "required_selections" in changes and changes["required_selections"] is not None:
            q.required_selections = changes["required_selections"]
        else:
            q.required_selections = sum(o.is_correct for o in _options(db, q))
    else:
        q.required_selections = None
    db.commit()
    return q


# ---------- publishing / revisioning ----------

def content_hash(db: Session, rev: ExamRevision) -> str:
    payload = []
    for q in revision_questions(db, rev):
        if not q.is_included:
            continue
        s = serialize_question(db, q)
        payload.append({k: s[k] for k in ("number", "type", "prompt", "explanation",
                                          "required_selections", "options", "matrix_rows")})
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def publish_revision(db: Session, rev: ExamRevision, title: str, duration_seconds: int,
                     max_attempts: int, exam_number: str | None = None) -> ExamRevision:
    if rev.status != "DRAFT":
        raise ApiError(409, "ALREADY_PUBLISHED", "This revision is not a draft.")
    problems = validate_revision(db, rev, duration=duration_seconds)
    if problems["revision"] or problems["questions"]:
        raise ApiError(409, "PUBLICATION_BLOCKED", "Draft has validation errors.", problems)
    exam = db.get(Exam, rev.exam_id)
    if exam_number or not exam.exam_number:
        if not exam_number:
            raise ApiError(422, "EXAM_NUMBER_REQUIRED", "Give the exam a number (for example AZ-104).")
        number = exams_svc.normalise_number(exam_number)
        exams_svc.ensure_number_free(db, number, exam.id)
        exam.exam_number = number
    exam.title = title
    rev.duration_seconds = duration_seconds
    rev.max_attempts = max_attempts
    rev.content_hash = content_hash(db, rev)
    for prev in db.scalars(select(ExamRevision).where(
            ExamRevision.exam_id == rev.exam_id, ExamRevision.status == "PUBLISHED")):
        prev.status = "SUPERSEDED"
    rev.status = "PUBLISHED"
    rev.published_at = utc_now()
    db.commit()
    return rev


def create_revision(db: Session, exam_id: str) -> ExamRevision:
    """Clone the latest published revision into a new editable draft."""
    exam = db.get(Exam, exam_id)
    if not exam:
        raise ApiError(404, "EXAM_NOT_FOUND", "Unknown exam.")
    if db.scalar(select(ExamRevision.id).where(ExamRevision.exam_id == exam_id,
                                               ExamRevision.status == "DRAFT")):
        raise ApiError(409, "DRAFT_EXISTS", "A draft revision already exists for this exam.")
    base = db.scalar(select(ExamRevision).where(
        ExamRevision.exam_id == exam_id, ExamRevision.status == "PUBLISHED"))
    if not base:
        raise ApiError(409, "NOT_PUBLISHED", "Exam has no published revision to base on.")
    number = db.scalar(select(func.max(ExamRevision.revision_number))
                       .where(ExamRevision.exam_id == exam_id)) + 1
    new = ExamRevision(exam_id=exam_id, source_document_id=base.source_document_id,
                       revision_number=number, duration_seconds=base.duration_seconds,
                       max_attempts=base.max_attempts, status="DRAFT")
    db.add(new)
    db.flush()
    for q in revision_questions(db, base):
        nq = Question(
            exam_revision_id=new.id, question_number=q.question_number,
            question_type=q.question_type, prompt=q.prompt, explanation=q.explanation,
            source_pages_json=q.source_pages_json, assets_json=q.assets_json,
            parser_confidence=q.parser_confidence,
            required_selections=q.required_selections, scoring_policy=q.scoring_policy,
            is_included=q.is_included)
        db.add(nq)
        db.flush()
        for o in _options(db, q):
            db.add(Option(question_id=nq.id, option_key=o.option_key, option_text=o.option_text,
                          is_correct=o.is_correct, display_order=o.display_order))
        for r, cells in _rows(db, q):
            nr = MatrixRow(question_id=nq.id, row_key=r.row_key, row_label=r.row_label,
                           display_order=r.display_order)
            db.add(nr)
            db.flush()
            for c in cells:
                db.add(MatrixCell(matrix_row_id=nr.id, choice_key=c.choice_key,
                                  choice_label=c.choice_label, is_correct=c.is_correct))
    db.commit()
    return new
