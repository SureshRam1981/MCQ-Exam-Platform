"""Background worker: python -m app.worker

Runs queued jobs (PDF parsing/OCR) and periodically closes expired attempts. Start as many
copies as needed; they coordinate through the database.
"""
import logging
import os
import signal
import socket
import time

from app.core.config import get_settings, validate_for_startup
from app.core.logging import configure_logging
from app.db.session import SessionLocal
from app.services import jobs
from app.services.attempts import sweep_expired

log = logging.getLogger("gmep.worker")
_stop = False


def _handle_signal(*_):
    global _stop
    _stop = True


def run_once(settings, worker_id: str, db=None) -> bool:
    """Claim and run one job. Returns False when the queue is empty."""
    if db is None:
        with SessionLocal() as own:
            return run_once(settings, worker_id, own)
    job = jobs.claim(db, worker_id, settings.job_lease_seconds)
    if not job:
        return False
    log.info("job started", extra={"job_id": job.id, "kind": job.kind, "tries": job.tries})
    ok = jobs.run_job(db, settings, job)
    log.info("job finished", extra={"job_id": job.id, "ok": ok})
    return True


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json or settings.is_production)
    validate_for_startup(settings)
    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)
    worker_id = f"{socket.gethostname()}:{os.getpid()}"
    log.info("worker started", extra={"worker_id": worker_id})
    next_sweep = 0.0
    while not _stop:
        try:
            if time.monotonic() >= next_sweep:
                with SessionLocal() as db:
                    closed = sweep_expired(db)
                if closed:
                    log.info("closed expired attempts", extra={"count": closed})
                next_sweep = time.monotonic() + settings.sweep_interval_seconds
            if not run_once(settings, worker_id):
                time.sleep(settings.job_poll_seconds)
        except Exception:  # noqa: BLE001 - keep the worker alive through transient DB outages
            log.exception("worker loop error")
            time.sleep(settings.job_poll_seconds)
    log.info("worker stopped")


if __name__ == "__main__":
    main()
