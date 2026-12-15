"""Durable job queue on the database; safe with any number of web and worker instances.

A worker claims a job with a conditional UPDATE (only one claimer can win), holds a lease while
working, and a job whose lease expires is picked up again, so a crashed worker loses nothing.
"""
import json
import logging
from collections.abc import Callable
from datetime import timedelta

from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.entities import Job, SourceDocument, utc_now

log = logging.getLogger("gmep.jobs")
PENDING, RUNNING, DONE, FAILED = "PENDING", "RUNNING", "DONE", "FAILED"


def enqueue(db: Session, kind: str, payload: dict) -> Job:
    job = Job(kind=kind, payload_json=json.dumps(payload))
    db.add(job)
    db.commit()
    return job


def _claimable(now):
    return or_(and_(Job.status == PENDING, Job.run_after <= now),
               and_(Job.status == RUNNING, Job.locked_until < now))


def claim(db: Session, worker_id: str, lease_seconds: int) -> Job | None:
    now = utc_now()
    ids = list(db.scalars(select(Job.id).where(_claimable(now)).order_by(Job.created_at).limit(10)))
    for job_id in ids:
        res = db.execute(update(Job).where(Job.id == job_id, _claimable(now)).values(
            status=RUNNING, locked_by=worker_id, tries=Job.tries + 1, updated_at=now,
            locked_until=now + timedelta(seconds=lease_seconds)))
        db.commit()
        if res.rowcount == 1:
            job = db.get(Job, job_id)
            db.refresh(job)
            return job
    return None


# ---- handlers ----

def _process_import(db: Session, settings: Settings, payload: dict) -> None:
    from app.services.importer import process_import
    src = db.get(SourceDocument, payload["source_document_id"])
    if src is None:  # deleted while queued
        return
    if src.status == "PARSED":  # a previous attempt already finished
        return
    process_import(db, settings, src)


def _import_failed(db: Session, payload: dict, error: str) -> None:
    src = db.get(SourceDocument, payload["source_document_id"])
    if src:
        src.status = "FAILED"
        db.commit()


HANDLERS: dict[str, Callable[[Session, Settings, dict], None]] = {"process_import": _process_import}
ON_FINAL_FAILURE: dict[str, Callable[[Session, dict, str], None]] = {"process_import": _import_failed}


def run_job(db: Session, settings: Settings, job: Job) -> bool:
    """Execute a claimed job. Returns True on success."""
    payload = json.loads(job.payload_json or "{}")
    try:
        HANDLERS[job.kind](db, settings, payload)
    except Exception as exc:  # noqa: BLE001 - any failure must be recorded, never crash the worker
        db.rollback()
        log.exception("job failed", extra={"job_id": job.id, "kind": job.kind, "tries": job.tries})
        final = job.tries >= settings.job_max_tries
        values = {"last_error": f"{type(exc).__name__}: {exc}"[:2000], "updated_at": utc_now(),
                  "locked_by": None, "locked_until": None}
        if final:
            values["status"] = FAILED
        else:
            values["status"] = PENDING
            values["run_after"] = utc_now() + timedelta(seconds=min(300, 10 * 2 ** job.tries))
        db.execute(update(Job).where(Job.id == job.id).values(**values))
        db.commit()
        if final and job.kind in ON_FINAL_FAILURE:
            ON_FINAL_FAILURE[job.kind](db, payload, values["last_error"])
        return False
    db.execute(update(Job).where(Job.id == job.id).values(
        status=DONE, locked_by=None, locked_until=None, updated_at=utc_now(), last_error=None))
    db.commit()
    return True


def dispatch(db: Session, settings: Settings, kind: str, payload: dict) -> None:
    """Queue a job; with GMEP_INLINE_JOBS (dev/tests) run it immediately in-process."""
    job = enqueue(db, kind, payload)
    if settings.inline_jobs:
        claimed = claim(db, "inline", settings.job_lease_seconds)
        if claimed:
            run_job(db, settings, claimed)
    else:
        log.info("job queued", extra={"job_id": job.id, "kind": kind})
