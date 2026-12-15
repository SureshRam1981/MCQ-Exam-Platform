import json

from fastapi import APIRouter, Depends, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.config import get_settings
from app.core.errors import ApiError
from app.db.session import get_db
from app.models.entities import (
    ExamRevision,
    ParserRun,
    SourceDocument,
)
from app.services import drafts, jobs
from app.services.importer import delete_import, receive_pdf, reparse_import

router = APIRouter(tags=["imports"], dependencies=[Depends(require_admin)])


def _get_import(db: Session, import_id: str) -> tuple[SourceDocument, ParserRun | None]:
    src = db.get(SourceDocument, import_id)
    if not src:
        raise ApiError(404, "IMPORT_NOT_FOUND", "Unknown import.")
    run = db.scalar(
        select(ParserRun).where(ParserRun.source_document_id == src.id)
        .order_by(ParserRun.started_at.desc())
    )
    return src, run


@router.post("/imports", status_code=202)
async def create_import(file: UploadFile, db: Session = Depends(get_db)):
    settings = get_settings()
    limit = settings.max_upload_size_mb * 1024 * 1024
    data = await file.read(limit + 1)  # bounded read; receive_pdf rejects oversize
    src = receive_pdf(db, settings, file.filename or "upload.pdf", data)
    jobs.dispatch(db, settings, "process_import", {"source_document_id": src.id})
    db.refresh(src)
    run = _get_import(db, src.id)[1]
    return JSONResponse(status_code=202, content={
        "import_id": src.id, "status": src.status,
        "parser_status": run.status if run else "QUEUED"})


@router.post("/imports/{import_id}/reparse")
def reparse(import_id: str, db: Session = Depends(get_db)):
    src, _ = _get_import(db, import_id)
    settings = get_settings()
    reparse_import(db, settings, src)
    jobs.dispatch(db, settings, "process_import", {"source_document_id": src.id})
    db.refresh(src)
    run = _get_import(db, src.id)[1]
    return {"import_id": src.id, "status": src.status,
            "parser_status": run.status if run else "QUEUED"}


@router.delete("/imports/{import_id}")
def remove_import(import_id: str, force: bool = False, db: Session = Depends(get_db)):
    """Delete the uploaded PDF and everything built from it. Needs force=true if attempts exist."""
    src, _ = _get_import(db, import_id)
    return delete_import(db, get_settings(), src, force=force)


@router.get("/imports")
def list_imports(db: Session = Depends(get_db)):
    out = []
    for src in db.scalars(select(SourceDocument).order_by(SourceDocument.created_at.desc())):
        revs = list(db.scalars(select(ExamRevision).where(
            ExamRevision.source_document_id == src.id).order_by(ExamRevision.revision_number)))
        latest = revs[-1] if revs else None
        out.append({
            "import_id": src.id, "filename": src.original_filename, "status": src.status,
            "page_count": src.page_count, "created_at": src.created_at.isoformat(),
            "exam_id": latest.exam_id if latest else None,
            "revisions": [{"revision_id": r.id, "number": r.revision_number, "status": r.status}
                          for r in revs],
        })
    return out


@router.get("/imports/{import_id}")
def get_import(import_id: str, db: Session = Depends(get_db)):
    src, run = _get_import(db, import_id)
    warnings = json.loads(run.warnings_json) if run and run.warnings_json else []
    return {
        "import_id": src.id, "filename": src.original_filename, "status": src.status,
        "page_count": src.page_count,
        "parser_status": run.status if run else None,
        "warning_count": len(warnings),
        "statistics": json.loads(run.statistics_json) if run and run.statistics_json else None,
    }


@router.get("/imports/{import_id}/draft")
def get_draft(import_id: str, db: Session = Depends(get_db)):
    """Review-stage view: includes the answer key. Never use for active attempts."""
    src, run = _get_import(db, import_id)
    revision = drafts.revision_for_import(db, src.id)
    if not revision:
        raise ApiError(409, "NO_DRAFT", "No draft available for this import.")
    all_warnings = json.loads(run.warnings_json) if run and run.warnings_json else []
    questions = drafts.revision_questions(db, revision)
    out = [drafts.serialize_question(db, q, all_warnings) for q in questions]
    problems = drafts.validate_revision(db, revision)
    return {"import_id": src.id, "exam_revision_id": revision.id, "status": revision.status,
            "publishable": not problems["revision"] and not problems["questions"],
            "revision_problems": problems["revision"], "questions": out}
