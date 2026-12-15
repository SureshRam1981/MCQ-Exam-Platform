"""Administrator view of exams: name/number and who may take each one."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.db.session import get_db
from app.models.entities import UserProfile
from app.services import exams as svc

router = APIRouter(prefix="/admin/exams", tags=["admin"], dependencies=[Depends(require_admin)])


class ExamPatch(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    exam_number: str | None = Field(default=None, max_length=50)
    description: str | None = None


class AccessIn(BaseModel):
    access_mode: str | None = None          # ASSIGNED | ALL
    user_ids: list[str] | None = None       # replaces the assigned list when given


@router.get("")
def list_exams(db: Session = Depends(get_db)):
    return svc.list_exams(db)


@router.patch("/{exam_id}")
def patch_exam(exam_id: str, body: ExamPatch, db: Session = Depends(get_db)):
    exam = svc.update_exam(db, svc.get_exam(db, exam_id), body.model_dump(exclude_unset=True))
    return {"exam_id": exam.id, "exam_number": exam.exam_number, "title": exam.title}


@router.get("/{exam_id}/access")
def get_access(exam_id: str, db: Session = Depends(get_db)):
    return svc.access_view(db, svc.get_exam(db, exam_id))


@router.put("/{exam_id}/access")
def put_access(exam_id: str, body: AccessIn, admin: UserProfile = Depends(require_admin),
               db: Session = Depends(get_db)):
    return svc.set_access(db, svc.get_exam(db, exam_id), admin, body.access_mode, body.user_ids)
