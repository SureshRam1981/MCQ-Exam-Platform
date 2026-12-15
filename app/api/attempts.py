from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.db.session import get_db
from app.models.entities import UserProfile
from app.services import attempts as svc

router = APIRouter(tags=["attempts"])


class ResponseIn(BaseModel):
    selected: list[str] | None = None  # single/multi-select option keys
    rows: dict[str, str] | None = None  # matrix: row_key -> choice_key


@router.get("/exams")
def list_exams(user: UserProfile = Depends(current_user), db: Session = Depends(get_db)):
    return svc.catalogue(db, user)


@router.post("/exams/{exam_id}/attempts")
def start_attempt(exam_id: str, user: UserProfile = Depends(current_user),
                  db: Session = Depends(get_db)):
    """Start a new attempt, or resume the active one (200 instead of 201)."""
    attempt, created = svc.start_or_resume(db, exam_id, user)
    return JSONResponse(status_code=201 if created else 200,
                        content={"attempt_id": attempt.id, "resumed": not created,
                                 "attempt_number": attempt.attempt_number})


@router.get("/attempts")
def attempt_history(exam_id: str | None = None, user: UserProfile = Depends(current_user),
                    db: Session = Depends(get_db)):
    return svc.history(db, user, exam_id)


@router.get("/attempts/{attempt_id}")
def get_attempt(attempt_id: str, user: UserProfile = Depends(current_user),
                db: Session = Depends(get_db)):
    a = svc.enforce_deadline(db, svc.get_attempt(db, attempt_id, user, lock=True))
    return svc.attempt_state(db, a)


@router.put("/attempts/{attempt_id}/responses/{question_id}")
def put_response(attempt_id: str, question_id: str, body: ResponseIn,
                 user: UserProfile = Depends(current_user), db: Session = Depends(get_db)):
    a = svc.get_attempt(db, attempt_id, user, lock=True)
    return svc.save_response(db, a, question_id, body.selected, body.rows)


@router.post("/attempts/{attempt_id}/submit")
def submit(attempt_id: str, user: UserProfile = Depends(current_user),
           db: Session = Depends(get_db)):
    a = svc.get_attempt(db, attempt_id, user, lock=True)
    return svc.submit(db, a)


@router.get("/attempts/{attempt_id}/result")
def result(attempt_id: str, user: UserProfile = Depends(current_user),
           db: Session = Depends(get_db)):
    return svc.result_view(db, svc.get_attempt(db, attempt_id, user, lock=True))
