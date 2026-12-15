import json

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.core.config import get_settings
from app.core.errors import ApiError
from app.db.session import get_db
from app.models.entities import ExamRevision, Question, UserProfile
from app.services import storage

router = APIRouter(tags=["assets"])


@router.get("/questions/{question_id}/images/{index}")
def question_image(question_id: str, index: int, user: UserProfile = Depends(current_user),
                   db: Session = Depends(get_db)):
    """Serve an image attached to a question. Candidates never see draft images."""
    q = db.get(Question, question_id)
    paths = json.loads(q.assets_json or "[]") if q else []
    if not q or not 0 <= index < len(paths):
        raise ApiError(404, "IMAGE_NOT_FOUND", "No such image.")
    if user.role != "ADMIN":
        rev = db.get(ExamRevision, q.exam_revision_id)
        if not rev or rev.status == "DRAFT":
            raise ApiError(404, "IMAGE_NOT_FOUND", "No such image.")
    try:
        file = storage.resolve(get_settings(), paths[index])
    except ValueError:
        raise ApiError(404, "IMAGE_NOT_FOUND", "No such image.") from None
    if not file.is_file():
        raise ApiError(404, "IMAGE_NOT_FOUND", "No such image.")
    return FileResponse(file, media_type="image/png",
                        headers={"Cache-Control": "private, max-age=3600"})
