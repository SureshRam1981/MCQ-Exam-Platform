"""Exam identity (name + number) and who may take which exam."""
import re

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models.entities import (
    Attempt,
    Exam,
    ExamAccess,
    ExamRevision,
    UserProfile,
    utc_now,
)

ACCESS_MODES = ("ASSIGNED", "ALL")
_NUMBER = re.compile(r"^[A-Z0-9][A-Z0-9._/-]{0,49}$")


def normalise_number(value: str) -> str:
    number = (value or "").strip().upper()
    if not _NUMBER.match(number):
        raise ApiError(422, "INVALID_EXAM_NUMBER",
                       "Exam number may contain letters, digits and . _ / - (max 50 characters).")
    return number


def ensure_number_free(db: Session, number: str, exam_id: str) -> None:
    other = db.scalar(select(Exam.id).where(Exam.exam_number == number, Exam.id != exam_id))
    if other:
        raise ApiError(409, "EXAM_NUMBER_TAKEN", f"Exam number {number} is already used.")


def can_take(db: Session, user: UserProfile, exam: Exam) -> bool:
    if user.role == "ADMIN" or exam.access_mode == "ALL":
        return True
    return db.scalar(select(ExamAccess.id).where(
        ExamAccess.exam_id == exam.id, ExamAccess.user_profile_id == user.id)) is not None


def require_access(db: Session, user: UserProfile, exam: Exam) -> None:
    if not can_take(db, user, exam):
        raise ApiError(403, "EXAM_ACCESS_DENIED", "You have not been given access to this exam.")


def get_exam(db: Session, exam_id: str) -> Exam:
    exam = db.get(Exam, exam_id)
    if not exam:
        raise ApiError(404, "EXAM_NOT_FOUND", "Unknown exam.")
    return exam


def list_exams(db: Session) -> list[dict]:
    out = []
    for exam in db.scalars(select(Exam).order_by(Exam.created_at.desc())):
        revs = list(db.scalars(select(ExamRevision).where(ExamRevision.exam_id == exam.id)
                               .order_by(ExamRevision.revision_number)))
        published = next((r for r in revs if r.status == "PUBLISHED"), None)
        out.append({
            "exam_id": exam.id, "exam_number": exam.exam_number, "title": exam.title,
            "description": exam.description, "access_mode": exam.access_mode,
            "assigned_count": db.scalar(select(func.count()).select_from(ExamAccess)
                                        .where(ExamAccess.exam_id == exam.id)),
            "attempt_count": db.scalar(select(func.count()).select_from(Attempt)
                                       .where(Attempt.exam_id == exam.id)),
            "published_revision": published.revision_number if published else None,
            "revisions": [{"revision_id": r.id, "number": r.revision_number, "status": r.status}
                          for r in revs],
        })
    return out


def update_exam(db: Session, exam: Exam, changes: dict) -> Exam:
    if "title" in changes and changes["title"] is not None:
        title = changes["title"].strip()
        if not title:
            raise ApiError(422, "INVALID_TITLE", "Exam name cannot be empty.")
        exam.title = title[:255]
    if "description" in changes:
        exam.description = changes["description"]
    if changes.get("exam_number") is not None:
        number = normalise_number(changes["exam_number"])
        ensure_number_free(db, number, exam.id)
        exam.exam_number = number
    try:
        db.commit()
    except IntegrityError as exc:  # concurrent edit on another instance
        db.rollback()
        raise ApiError(409, "EXAM_NUMBER_TAKEN", "That exam number is already used.") from exc
    return exam


def access_view(db: Session, exam: Exam) -> dict:
    assigned = {a.user_profile_id for a in db.scalars(
        select(ExamAccess).where(ExamAccess.exam_id == exam.id))}
    users = db.scalars(select(UserProfile).where(
        UserProfile.email.is_not(None), UserProfile.role == "CANDIDATE", UserProfile.is_active)
        .order_by(UserProfile.email))
    return {"exam_id": exam.id, "exam_number": exam.exam_number, "title": exam.title,
            "access_mode": exam.access_mode,
            "candidates": [{"id": u.id, "email": u.email, "display_name": u.display_name,
                            "assigned": u.id in assigned} for u in users]}


def set_access(db: Session, exam: Exam, admin: UserProfile, mode: str | None,
               user_ids: list[str] | None) -> dict:
    if mode is not None:
        if mode not in ACCESS_MODES:
            raise ApiError(422, "INVALID_ACCESS_MODE", "Access mode must be ASSIGNED or ALL.")
        exam.access_mode = mode
    if user_ids is not None:
        wanted = set(user_ids)
        valid = set(db.scalars(select(UserProfile.id).where(
            UserProfile.id.in_(wanted), UserProfile.email.is_not(None)))) if wanted else set()
        if wanted - valid:
            raise ApiError(422, "UNKNOWN_USER", "One or more users do not exist.")
        current = set(db.scalars(select(ExamAccess.user_profile_id).where(
            ExamAccess.exam_id == exam.id)))
        if current - wanted:
            db.execute(delete(ExamAccess).where(ExamAccess.exam_id == exam.id,
                                                ExamAccess.user_profile_id.in_(current - wanted)))
        for uid in wanted - current:
            db.add(ExamAccess(exam_id=exam.id, user_profile_id=uid, granted_by=admin.id,
                              granted_at=utc_now()))
    try:
        db.commit()
    except IntegrityError:  # two admins granting at once: the grant already exists
        db.rollback()
        raise ApiError(409, "ACCESS_CONFLICT", "Access changed concurrently; please retry.") from None
    return access_view(db, exam)
