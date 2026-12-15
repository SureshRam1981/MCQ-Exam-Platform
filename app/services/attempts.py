"""Attempts, timer, responses, scoring (GMEP-013..022).

The server deadline is authoritative. Expiry is enforced lazily on every access, so a closed
browser tab cannot extend an attempt: the next request after the deadline auto-submits it.
"""
import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models.entities import (
    Attempt,
    Exam,
    ExamRevision,
    MatrixCell,
    MatrixRow,
    Option,
    Question,
    Response,
    Result,
    UserProfile,
    utc_now,
)
from app.services import exams as exams_svc
from app.services.drafts import image_urls

IN_PROGRESS, SUBMITTED, EXPIRED = "IN_PROGRESS", "SUBMITTED", "EXPIRED"


def aware(dt: datetime) -> datetime:
    """SQLite returns naive datetimes; everything we store is UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def iso(dt: datetime | None) -> str | None:
    return aware(dt).isoformat().replace("+00:00", "Z") if dt else None


def get_attempt(db: Session, attempt_id: str, user: UserProfile, lock: bool = False) -> Attempt:
    """Fetch an attempt owned by `user`. Someone else's attempt looks like a missing one.

    `lock=True` takes a row lock so concurrent saves/submits on different instances serialise.
    """
    q = select(Attempt).where(Attempt.id == attempt_id, Attempt.user_profile_id == user.id)
    if lock:
        q = q.with_for_update()
    a = db.scalar(q)
    if not a:
        raise ApiError(404, "ATTEMPT_NOT_FOUND", "Unknown attempt.")
    return a


def remaining_seconds(a: Attempt) -> int:
    if a.status != IN_PROGRESS:
        return 0
    return max(0, int((aware(a.deadline_at) - utc_now()).total_seconds()))


def enforce_deadline(db: Session, a: Attempt) -> Attempt:
    """Auto-submit an in-progress attempt whose deadline has passed."""
    if a.status == IN_PROGRESS and utc_now() >= aware(a.deadline_at):
        finalize(db, a, expired=True)
    return a


# ---------- catalogue / start / resume ----------

def published_revision(db: Session, exam_id: str) -> ExamRevision:
    if not db.get(Exam, exam_id):
        raise ApiError(404, "EXAM_NOT_FOUND", "Unknown exam.")
    rev = db.scalar(select(ExamRevision).where(ExamRevision.exam_id == exam_id,
                                               ExamRevision.status == "PUBLISHED"))
    if not rev:
        raise ApiError(409, "EXAM_NOT_PUBLISHED", "This exam has no published revision.")
    return rev


def _included(db: Session, rev_id: str) -> list[Question]:
    return list(db.scalars(select(Question).where(
        Question.exam_revision_id == rev_id, Question.is_included.is_(True))
        .order_by(Question.question_number)))


def catalogue(db: Session, user: UserProfile) -> list[dict]:
    out = []
    for rev in db.scalars(select(ExamRevision).where(ExamRevision.status == "PUBLISHED")
                          .order_by(ExamRevision.published_at.desc())):
        exam = db.get(Exam, rev.exam_id)
        if not exams_svc.can_take(db, user, exam):
            continue
        attempts = list(db.scalars(select(Attempt).where(
            Attempt.exam_id == exam.id, Attempt.user_profile_id == user.id)))
        active = next((enforce_deadline(db, a) for a in attempts if a.status == IN_PROGRESS), None)
        used = len(attempts)
        out.append({
            "exam_id": exam.id, "exam_number": exam.exam_number, "title": exam.title,
            "revision_id": rev.id,
            "revision_number": rev.revision_number,
            "question_count": len(_included(db, rev.id)),
            "duration_seconds": rev.duration_seconds, "max_attempts": rev.max_attempts,
            "attempts_used": used, "attempts_remaining": max(0, rev.max_attempts - used),
            "active_attempt_id": active.id if active and active.status == IN_PROGRESS else None,
        })
    return out


def start_or_resume(db: Session, exam_id: str, user: UserProfile) -> tuple[Attempt, bool]:
    """Return (attempt, created). Resumes an active attempt instead of starting a second one.

    The partial unique index uq_attempts_one_active is the real guard: if two requests race,
    the loser's INSERT fails and it resumes the winner's attempt.
    """
    rev = published_revision(db, exam_id)
    exams_svc.require_access(db, user, db.get(Exam, exam_id))
    attempts = list(db.scalars(select(Attempt).where(
        Attempt.exam_id == exam_id, Attempt.user_profile_id == user.id)))
    for a in attempts:
        if a.status == IN_PROGRESS:
            enforce_deadline(db, a)
            if a.status == IN_PROGRESS:
                return a, False
    if len(attempts) >= rev.max_attempts:
        raise ApiError(409, "ATTEMPT_LIMIT_REACHED",
                       f"Maximum of {rev.max_attempts} attempts reached for this exam.")
    if not _included(db, rev.id):
        raise ApiError(409, "EXAM_EMPTY", "This exam has no questions.")
    now = utc_now()
    number = (db.scalar(select(func.max(Attempt.attempt_number)).where(
        Attempt.exam_id == exam_id, Attempt.user_profile_id == user.id)) or 0) + 1
    a = Attempt(exam_id=exam_id, exam_revision_id=rev.id, user_profile_id=user.id,
                attempt_number=number, status=IN_PROGRESS, started_at=now,
                deadline_at=now + timedelta(seconds=rev.duration_seconds))
    db.add(a)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        running = db.scalar(select(Attempt).where(
            Attempt.exam_id == exam_id, Attempt.user_profile_id == user.id,
            Attempt.status == IN_PROGRESS))
        if running:
            return running, False
        raise ApiError(409, "ATTEMPT_CONFLICT", "Could not start the attempt; please retry.")
    return a, True


# ---------- reading an attempt (no answer key) ----------

def _matrix(db: Session, q: Question) -> list[tuple[MatrixRow, list[MatrixCell]]]:
    rows = db.scalars(select(MatrixRow).where(MatrixRow.question_id == q.id)
                      .order_by(MatrixRow.display_order))
    return [(r, list(db.scalars(select(MatrixCell).where(MatrixCell.matrix_row_id == r.id)))) for r in rows]  # cells keep insertion order


def _options(db: Session, q: Question) -> list[Option]:
    return list(db.scalars(select(Option).where(Option.question_id == q.id)
                           .order_by(Option.display_order)))


def _responses(db: Session, a: Attempt) -> dict[str, Response]:
    return {r.question_id: r for r in db.scalars(select(Response).where(Response.attempt_id == a.id))}


def attempt_state(db: Session, a: Attempt) -> dict:
    """Active-attempt view. Deliberately omits is_correct and explanations."""
    exam = db.get(Exam, a.exam_id)
    rev = db.get(ExamRevision, a.exam_revision_id)
    resp = _responses(db, a)
    questions = []
    for q in _included(db, rev.id):
        item = {"question_id": q.id, "number": q.question_number, "type": q.question_type,
                "prompt": q.prompt, "required_selections": q.required_selections,
                "images": image_urls(q)}
        if q.question_type == "MATRIX":
            item["matrix_rows"] = [{"row_key": r.row_key, "label": r.row_label,
                                    "choices": [c.choice_key for c in cells]}
                                   for r, cells in _matrix(db, q)]
        else:
            item["options"] = [{"key": o.option_key, "text": o.option_text} for o in _options(db, q)]
        r = resp.get(q.id)
        item["response"] = json.loads(r.response_json) if r and r.is_answered else None
        questions.append(item)
    return {
        "attempt_id": a.id, "exam_id": a.exam_id, "exam_number": exam.exam_number,
        "title": exam.title,
        "attempt_number": a.attempt_number, "status": a.status,
        "started_at": iso(a.started_at), "deadline_at": iso(a.deadline_at),
        "submitted_at": iso(a.submitted_at), "server_time": iso(utc_now()),
        "remaining_seconds": remaining_seconds(a), "questions": questions,
    }


# ---------- saving responses ----------

def save_response(db: Session, a: Attempt, question_id: str, selected: list[str] | None,
                  rows: dict[str, str] | None) -> dict:
    enforce_deadline(db, a)
    if a.status != IN_PROGRESS:
        raise ApiError(409, "ATTEMPT_CLOSED", "This attempt is no longer accepting answers.")
    q = db.get(Question, question_id)
    if not q or q.exam_revision_id != a.exam_revision_id or not q.is_included:
        raise ApiError(404, "QUESTION_NOT_FOUND", "Question is not part of this attempt.")

    if q.question_type == "MATRIX":
        if selected is not None or rows is None:
            raise ApiError(422, "INVALID_RESPONSE", "Matrix questions take `rows`.")
        valid = {r.row_key: {c.choice_key for c in cells} for r, cells in _matrix(db, q)}
        for row_key, choice in rows.items():
            if row_key not in valid or choice not in valid[row_key]:
                raise ApiError(422, "INVALID_RESPONSE", f"Invalid row/choice: {row_key}={choice}.")
        payload, answered = {"rows": rows}, bool(rows)
    else:
        if rows is not None or selected is None:
            raise ApiError(422, "INVALID_RESPONSE", "Choice questions take `selected`.")
        keys = {o.option_key for o in _options(db, q)}
        if len(set(selected)) != len(selected) or not set(selected) <= keys:
            raise ApiError(422, "INVALID_RESPONSE", "Selected options do not belong to the question.")
        limit = q.required_selections if q.question_type == "MULTI_SELECT" else 1
        if len(selected) > (limit or 1):
            raise ApiError(422, "TOO_MANY_SELECTIONS", f"At most {limit} selection(s) allowed.")
        payload, answered = {"selected": sorted(selected)}, bool(selected)

    existing = db.scalar(select(Response).where(Response.attempt_id == a.id,
                                                Response.question_id == q.id))
    if existing:
        existing.response_json, existing.is_answered = json.dumps(payload), answered
        existing.saved_at = utc_now()
    else:
        db.add(Response(attempt_id=a.id, question_id=q.id, response_json=json.dumps(payload),
                        is_answered=answered))
    db.commit()  # attempt row is locked by the caller, so no concurrent insert for this attempt
    return {"saved": True, "question_id": q.id, "answered": answered,
            "remaining_seconds": remaining_seconds(a)}


# ---------- scoring / submission ----------

def _is_correct(db: Session, q: Question, payload: dict) -> bool:
    if q.question_type == "MATRIX":
        chosen = payload.get("rows", {})
        rows = _matrix(db, q)
        return bool(rows) and all(
            chosen.get(r.row_key) == next((c.choice_key for c in cells if c.is_correct), None)
            for r, cells in rows)
    correct = {o.option_key for o in _options(db, q) if o.is_correct}
    return set(payload.get("selected", [])) == correct  # exact-set scoring


def finalize(db: Session, a: Attempt, expired: bool = False) -> Result:
    """Score and close an attempt atomically; idempotent."""
    if a.status != IN_PROGRESS:
        return db.scalar(select(Result).where(Result.attempt_id == a.id))
    questions = _included(db, a.exam_revision_id)
    resp = _responses(db, a)
    correct = incorrect = unanswered = 0
    for q in questions:
        r = resp.get(q.id)
        if not r or not r.is_answered:
            unanswered += 1
        elif _is_correct(db, q, json.loads(r.response_json)):
            correct += 1
        else:
            incorrect += 1
    now = utc_now()
    submitted = min(now, aware(a.deadline_at)) if expired else now
    total = len(questions)
    result = Result(attempt_id=a.id, total_questions=total, correct_count=correct,
                    incorrect_count=incorrect, unanswered_count=unanswered,
                    score_percent=round(100 * correct / total, 2) if total else 0.0,
                    duration_seconds=max(0, int((submitted - aware(a.started_at)).total_seconds())))
    a.status = EXPIRED if expired else SUBMITTED
    a.submitted_at = submitted
    db.add(result)
    try:
        db.commit()
    except IntegrityError:  # concurrent submit won the race
        db.rollback()
        db.refresh(a)
        return db.scalar(select(Result).where(Result.attempt_id == a.id))
    return result


def submit(db: Session, a: Attempt) -> dict:
    """User submission. Idempotent; a submit after the deadline is recorded as an expiry."""
    if a.status == IN_PROGRESS:
        finalize(db, a, expired=utc_now() >= aware(a.deadline_at))
    return result_view(db, a)


def result_view(db: Session, a: Attempt) -> dict:
    """Post-submission review, including the answer key and explanations."""
    enforce_deadline(db, a)
    if a.status == IN_PROGRESS:
        raise ApiError(409, "ATTEMPT_IN_PROGRESS", "Results are available after submission.")
    res = db.scalar(select(Result).where(Result.attempt_id == a.id))
    resp = _responses(db, a)
    review = []
    for q in _included(db, a.exam_revision_id):
        r = resp.get(q.id)
        payload = json.loads(r.response_json) if r and r.is_answered else None
        item = {"number": q.question_number, "type": q.question_type, "prompt": q.prompt,
                "explanation": q.explanation, "answered": payload is not None,
                "images": image_urls(q),
                "is_correct": bool(payload) and _is_correct(db, q, payload)}
        if q.question_type == "MATRIX":
            item["rows"] = [{
                "label": row.row_label, "row_key": row.row_key,
                "your_answer": (payload or {}).get("rows", {}).get(row.row_key),
                "correct_answer": next((c.choice_key for c in cells if c.is_correct), None),
            } for row, cells in _matrix(db, q)]
        else:
            chosen = set((payload or {}).get("selected", []))
            item["options"] = [{"key": o.option_key, "text": o.option_text,
                                "selected": o.option_key in chosen, "is_correct": o.is_correct}
                               for o in _options(db, q)]
        review.append(item)
    exam = db.get(Exam, a.exam_id)
    return {
        "attempt_id": a.id, "exam_id": a.exam_id, "exam_number": exam.exam_number,
        "title": exam.title,
        "attempt_number": a.attempt_number, "status": a.status,
        "submitted_at": iso(a.submitted_at), "auto_submitted": a.status == EXPIRED,
        "total_questions": res.total_questions, "correct_count": res.correct_count,
        "incorrect_count": res.incorrect_count, "unanswered_count": res.unanswered_count,
        "score_percent": res.score_percent, "duration_seconds": res.duration_seconds,
        "review": review,
    }


def history(db: Session, user: UserProfile, exam_id: str | None = None) -> list[dict]:
    q = select(Attempt).where(Attempt.user_profile_id == user.id)
    if exam_id:
        q = q.where(Attempt.exam_id == exam_id)
    out = []
    for a in db.scalars(q.order_by(Attempt.started_at.desc())):
        enforce_deadline(db, a)
        res = db.scalar(select(Result).where(Result.attempt_id == a.id))
        out.append({
            "attempt_id": a.id, "exam_id": a.exam_id, "title": db.get(Exam, a.exam_id).title,
            "exam_number": db.get(Exam, a.exam_id).exam_number,
            "attempt_number": a.attempt_number, "status": a.status,
            "started_at": iso(a.started_at), "submitted_at": iso(a.submitted_at),
            "score_percent": res.score_percent if res else None,
            "correct_count": res.correct_count if res else None,
            "total_questions": res.total_questions if res else None,
        })
    return out


def sweep_expired(db: Session, limit: int = 200) -> int:
    """Close attempts whose deadline passed but whose owner never came back.

    Idempotent and safe to run on several workers at once: rows are claimed with SKIP LOCKED
    (ignored by SQLite) and finalize() is guarded by the unique Result row.
    """
    ids = list(db.scalars(select(Attempt.id).where(
        Attempt.status == IN_PROGRESS, Attempt.deadline_at < utc_now())
        .order_by(Attempt.deadline_at).limit(limit).with_for_update(skip_locked=True)))
    closed = 0
    for attempt_id in ids:
        a = db.scalar(select(Attempt).where(Attempt.id == attempt_id).with_for_update())
        if a and a.status == IN_PROGRESS:
            finalize(db, a, expired=True)
            closed += 1
        else:
            db.rollback()
    return closed
