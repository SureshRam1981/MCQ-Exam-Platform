from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.errors import ApiError
from app.db.session import get_db
from app.models.entities import ExamRevision
from app.services import drafts

router = APIRouter(tags=["drafts"], dependencies=[Depends(require_admin)])


class OptionIn(BaseModel):
    key: str = Field(min_length=1, max_length=20)
    text: str
    is_correct: bool


class MatrixRowIn(BaseModel):
    label: str = Field(min_length=1)
    choices: list[str] = Field(min_length=2)
    correct: str


class QuestionPatch(BaseModel):
    prompt: str | None = None
    explanation: str | None = None
    question_type: str | None = None
    included: bool | None = None
    required_selections: int | None = None
    options: list[OptionIn] | None = None
    matrix_rows: list[MatrixRowIn] | None = None


class PublishRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    exam_number: str | None = Field(default=None, max_length=50)
    duration_seconds: int = Field(gt=0, le=24 * 3600)
    max_attempts: int = Field(default=10, ge=1, le=10)
    confirm_reviewed: bool = False


@router.patch("/draft-questions/{question_id}")
def patch_question(question_id: str, body: QuestionPatch, db: Session = Depends(get_db)):
    changes = body.model_dump(exclude_unset=True)
    q = drafts.update_question(db, question_id, changes)
    return drafts.serialize_question(db, q)


@router.get("/exam-revisions/{revision_id}/draft")
def revision_draft(revision_id: str, db: Session = Depends(get_db)):
    """Review-stage view of any revision (includes answer key; never for active attempts)."""
    rev = _revision(db, revision_id)
    problems = drafts.validate_revision(db, rev)
    return {"exam_id": rev.exam_id, "exam_revision_id": rev.id, "status": rev.status,
            "publishable": not problems["revision"] and not problems["questions"],
            "revision_problems": problems["revision"],
            "questions": [drafts.serialize_question(db, q)
                          for q in drafts.revision_questions(db, rev)]}


@router.get("/exam-revisions/{revision_id}/validation")
def revision_validation(revision_id: str, db: Session = Depends(get_db)):
    rev = _revision(db, revision_id)
    problems = drafts.validate_revision(db, rev)
    return {"revision_id": rev.id, "status": rev.status,
            "publishable": not problems["revision"] and not problems["questions"], **problems}


@router.post("/exam-revisions/{revision_id}/publish")
def publish(revision_id: str, body: PublishRequest, db: Session = Depends(get_db)):
    rev = _revision(db, revision_id)
    if not body.confirm_reviewed:
        raise ApiError(409, "REVIEW_NOT_CONFIRMED",
                       "Set confirm_reviewed=true after reviewing the draft; parser output is "
                       "never published automatically.")
    rev = drafts.publish_revision(db, rev, body.title, body.duration_seconds, body.max_attempts,
                                 body.exam_number)
    return {"exam_id": rev.exam_id, "revision_id": rev.id, "revision_number": rev.revision_number,
            "status": rev.status, "content_hash": rev.content_hash}


@router.post("/exams/{exam_id}/revisions", status_code=201)
def new_revision(exam_id: str, db: Session = Depends(get_db)):
    rev = drafts.create_revision(db, exam_id)
    return {"exam_id": exam_id, "revision_id": rev.id,
            "revision_number": rev.revision_number, "status": rev.status}


def _revision(db: Session, revision_id: str) -> ExamRevision:
    rev = db.get(ExamRevision, revision_id)
    if not rev:
        raise ApiError(404, "REVISION_NOT_FOUND", "Unknown exam revision.")
    return rev


@router.post("/imports/{import_id}/publish")
def publish_import(import_id: str, body: PublishRequest, db: Session = Depends(get_db)):
    rev = drafts.revision_for_import(db, import_id)
    if not rev:
        raise ApiError(404, "DRAFT_NOT_FOUND", "No draft exists for this import.")
    return publish(rev.id, body, db)
