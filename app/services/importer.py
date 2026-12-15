"""PDF import orchestration (GMEP-006/007/009): store, hash, extract, parse, persist draft."""
import hashlib
import json
from pathlib import Path
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ApiError
from app.models.entities import (
    Attempt,
    Exam,
    ExamRevision,
    MatrixCell,
    MatrixRow,
    Option,
    ParserRun,
    Question,
    Response,
    Result,
    SourceDocument,
    utc_now,
)
from app.services import storage
from app.services.hotspot import ocr_available, resolve_matrix
from app.services.parser import ParseWarning, numbering_report, parse_pages
from app.services.pdf_extract import PdfError, extract_pages, open_pdf, render_clip


def receive_pdf(db: Session, settings: Settings, filename: str, data: bytes) -> SourceDocument:
    """Validate and store an uploaded PDF. Returns the SourceDocument (status RECEIVED)."""
    if len(data) > settings.max_upload_size_mb * 1024 * 1024:
        raise ApiError(413, "UPLOAD_TOO_LARGE", f"File exceeds {settings.max_upload_size_mb} MB limit.")
    if not data.startswith(b"%PDF-"):
        raise ApiError(415, "NOT_A_PDF", "Only PDF files are accepted.")

    digest = hashlib.sha256(data).hexdigest()
    existing = db.scalar(select(SourceDocument).where(SourceDocument.sha256 == digest))
    if existing:
        raise ApiError(409, "DUPLICATE_UPLOAD", "This PDF has already been imported.",
                       {"import_id": existing.id})

    try:  # validate in memory first so nothing invalid touches disk
        doc = open_pdf(data)
        page_count = doc.page_count
        doc.close()
    except PdfError as exc:
        raise ApiError(422, exc.code, exc.message) from exc
    if page_count > settings.max_pdf_pages:
        raise ApiError(413, "TOO_MANY_PAGES",
                       f"PDF has {page_count} pages; limit is {settings.max_pdf_pages}.")

    key = f"{uuid4().hex}.pdf"
    storage.write(settings, key, data)

    src = SourceDocument(
        original_filename=Path(filename or "upload.pdf").name[:255],
        stored_path=key, sha256=digest, file_size_bytes=len(data),
        page_count=page_count, status="RECEIVED",
    )
    db.add(src)
    try:
        db.commit()
    except IntegrityError as exc:  # same PDF uploaded concurrently on another instance
        db.rollback()
        storage.delete_file(settings, key)
        existing = db.scalar(select(SourceDocument).where(SourceDocument.sha256 == digest))
        raise ApiError(409, "DUPLICATE_UPLOAD", "This PDF has already been imported.",
                       {"import_id": existing.id if existing else None}) from exc
    return src


def _renumber_if_needed(drafts, report: dict) -> None:
    """question_number must be unique per revision; fall back to sequence if the PDF repeats."""
    if report["duplicates"]:
        for i, d in enumerate(drafts, start=1):
            d.number = i
            d.warnings.append(ParseWarning(
                "RENUMBERED", f"Source numbering repeats; shown as #{i} (source said {d.source_number})."))


def reparse_import(db: Session, settings: Settings, src: SourceDocument) -> None:
    """Discard all-draft revisions for this PDF and queue a fresh parse (e.g. after upgrades)."""
    if src.status == "PROCESSING":
        raise ApiError(409, "IMPORT_BUSY", "This import is being processed right now.")
    # Published/superseded revisions are immutable and kept; only drafts are discarded. A fresh
    # draft is then created, as a separate exam if published ones exist.
    revs = list(db.scalars(select(ExamRevision).where(
        ExamRevision.source_document_id == src.id, ExamRevision.status == "DRAFT")))
    for rev in revs:
        _purge_revision(db, rev)
    src.status = "RECEIVED"
    db.commit()


def _purge_revision(db: Session, rev: ExamRevision) -> None:
    """Delete a revision with its questions; delete the exam too once it has no revisions."""
    qids = list(db.scalars(select(Question.id).where(Question.exam_revision_id == rev.id)))
    if qids:
        row_ids = list(db.scalars(select(MatrixRow.id).where(MatrixRow.question_id.in_(qids))))
        if row_ids:
            db.execute(delete(MatrixCell).where(MatrixCell.matrix_row_id.in_(row_ids)))
        db.execute(delete(MatrixRow).where(MatrixRow.question_id.in_(qids)))
        db.execute(delete(Response).where(Response.question_id.in_(qids)))
        db.execute(delete(Option).where(Option.question_id.in_(qids)))
        db.execute(delete(Question).where(Question.id.in_(qids)))
    db.delete(rev)
    db.flush()
    exam = db.get(Exam, rev.exam_id)
    if exam and not db.scalar(select(ExamRevision.id).where(ExamRevision.exam_id == exam.id)):
        db.delete(exam)
        db.flush()


def delete_import(db: Session, settings: Settings, src: SourceDocument,
                  force: bool = False) -> dict:
    """Remove an uploaded PDF and everything derived from it, so it can be uploaded afresh.

    Attempts taken on its exams are kept unless `force` is set, because deleting them
    destroys scores and history.
    """
    revs = list(db.scalars(select(ExamRevision).where(ExamRevision.source_document_id == src.id)))
    rev_ids = [r.id for r in revs]
    attempt_ids = list(db.scalars(select(Attempt.id).where(
        Attempt.exam_revision_id.in_(rev_ids)))) if rev_ids else []
    if attempt_ids and not force:
        raise ApiError(409, "HAS_ATTEMPTS",
                       f"{len(attempt_ids)} attempt(s) were taken on exams from this file; "
                       "deleting removes their scores and history too.",
                       {"attempts": len(attempt_ids),
                        "published": sum(r.status != "DRAFT" for r in revs)})
    if attempt_ids:
        db.execute(delete(Response).where(Response.attempt_id.in_(attempt_ids)))
        db.execute(delete(Result).where(Result.attempt_id.in_(attempt_ids)))
        db.execute(delete(Attempt).where(Attempt.id.in_(attempt_ids)))
    for rev in revs:
        _purge_revision(db, rev)
    db.execute(delete(ParserRun).where(ParserRun.source_document_id == src.id))
    stored_key = src.stored_path
    summary = {"import_id": src.id, "revisions_removed": len(revs),
               "attempts_removed": len(attempt_ids)}
    db.delete(src)
    db.commit()
    # Files go last so a failed DB delete never leaves rows pointing at missing files.
    storage.delete_file(settings, stored_key)
    storage.delete_tree(settings, f"assets/{src.id}")
    return summary


def process_import(db: Session, settings: Settings, src: SourceDocument) -> ParserRun:
    src.status = "PROCESSING"
    run = ParserRun(source_document_id=src.id, parser_version=settings.parser_version,
                    started_at=utc_now(), status="RUNNING")
    db.add(run)
    db.flush()
    pdf_path = str(storage.resolve(settings, src.stored_path))
    try:
        pages = extract_pages(pdf_path, settings.low_text_char_threshold)
        drafts = parse_pages(pages)
    except PdfError as exc:
        run.status, run.completed_at = "FAILED", utc_now()
        run.warnings_json = json.dumps([{"code": exc.code, "message": exc.message}])
        src.status = "FAILED"
        db.commit()
        return run

    report = numbering_report(drafts)
    _renumber_if_needed(drafts, report)

    exam = Exam(title=Path(src.original_filename).stem)
    db.add(exam)
    db.flush()
    revision = ExamRevision(exam_id=exam.id, source_document_id=src.id, revision_number=1,
                            duration_seconds=0, status="DRAFT")
    db.add(revision)
    db.flush()

    warnings = [{"page": p.page_number, "code": "LOW_TEXT", "message": w}
                for p in pages for w in p.warnings]
    if report["missing"]:
        warnings.append({"code": "NUMBERING_GAPS", "message":
                         f"Question numbers missing between {report['first']} and "
                         f"{report['last']}: {report['missing']}. Check the PDF for questions "
                         "the parser could not see."})
    if report["duplicates"]:
        warnings.append({"code": "NUMBERING_DUPLICATES", "message":
                         f"Question numbers repeat: {report['duplicates']}; questions were "
                         "renumbered in order."})
    if not drafts:
        warnings.append({"code": "NO_QUESTIONS", "message":
                         "No questions were recognised. Expected lines like 'Question 1:'."})

    for d in drafts:
        asset_paths, pngs = [], []
        for k, (page_no, bbox) in enumerate(d.images):
            png = render_clip(pdf_path, page_no, bbox)
            rel = f"assets/{src.id}/q{d.number}_{k}.png"
            storage.write(settings, rel, png)
            asset_paths.append(rel)
            pngs.append(png)
        if d.question_type == "MATRIX":
            resolve_matrix(d, pngs)

        q = Question(
            exam_revision_id=revision.id, question_number=d.number,
            question_type=d.question_type, prompt=d.prompt, explanation=d.explanation,
            source_pages_json=json.dumps(d.pages), parser_confidence=d.confidence,
            assets_json=json.dumps(asset_paths) if asset_paths else None,
            required_selections=len(d.correct_keys) if d.question_type == "MULTI_SELECT" else None,
            is_included=d.include and not d.warnings_blocking(),
        )
        db.add(q)
        db.flush()
        for order, (key, text) in enumerate(d.options, start=1):
            db.add(Option(question_id=q.id, option_key=key, option_text=text,
                          is_correct=key in d.correct_keys, display_order=order))
        for order, row_data in enumerate(d.matrix_rows, start=1):
            row = MatrixRow(question_id=q.id, row_key=f"R{order}", row_label=row_data["label"],
                            display_order=order)
            db.add(row)
            db.flush()
            for choice in row_data["choices"]:
                db.add(MatrixCell(matrix_row_id=row.id, choice_key=choice, choice_label=choice,
                                  is_correct=(choice == row_data["correct"])))
        warnings += [{"question_number": d.number, "pages": d.pages, "code": w.code,
                      "message": w.message} for w in d.warnings]

    by_type: dict[str, int] = {}
    for d in drafts:
        by_type[d.question_type] = by_type.get(d.question_type, 0) + 1
    included = sum(1 for d in drafts if d.include and not d.warnings_blocking())
    run.status = "COMPLETED"
    run.completed_at = utc_now()
    run.warnings_json = json.dumps(warnings)
    run.statistics_json = json.dumps({
        "pages": len(pages), "questions": len(drafts), "included": included,
        "excluded": len(drafts) - included, "by_type": by_type, "numbering": report,
        "ocr_available": ocr_available(),
        "low_text_pages": [p.page_number for p in pages if p.needs_ocr],
        "exam_revision_id": revision.id,
    })
    src.status = "PARSED"
    db.commit()
    return run
