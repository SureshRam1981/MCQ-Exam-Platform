import json
from pathlib import Path

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError
from app.db.session import get_db
from app.models.entities import Question

router = APIRouter(tags=["assets"])


@router.get("/questions/{question_id}/images/{index}")
def question_image(question_id: str, index: int, db: Session = Depends(get_db)):
    """Serve an image attached to a question (e.g. a hotspot answer area)."""
    q = db.get(Question, question_id)
    paths = json.loads(q.assets_json or "[]") if q else []
    if not q or not 0 <= index < len(paths):
        raise ApiError(404, "IMAGE_NOT_FOUND", "No such image.")
    root = Path(get_settings().upload_dir).resolve()
    file = (root / paths[index]).resolve()
    if root not in file.parents or not file.is_file():  # no path traversal outside upload dir
        raise ApiError(404, "IMAGE_NOT_FOUND", "No such image.")
    return FileResponse(file, media_type="image/png")
