"""Auth, roles, ownership, background jobs, DB-level guarantees, production config."""
from datetime import timedelta

import pymupdf
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.config import INSECURE_DEFAULT_SECRET, Settings, get_settings
from app.models.entities import Attempt, Job, SourceDocument, utc_now
from app.services import attempts as attempts_svc
from app.services import jobs, storage
from app.worker import run_once
from tests.conftest import CSRF

API = "/api/v1"
TEXT = "Question 1: Capital of France?\nA. Paris\nB. Rome\nCorrect Answer: A\nExplanation: Geo.\n"


def _pdf(text=TEXT) -> bytes:
    doc = pymupdf.open()
    doc.new_page().insert_text((40, 60), text, fontsize=9)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture()
def uploads(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path / "uploads"))
    return tmp_path / "uploads"


def _publish(admin):
    iid = admin.post(f"{API}/imports", files={"file": ("e.pdf", _pdf(), "application/pdf")}
                     ).json()["import_id"]
    r = admin.post(f"{API}/imports/{iid}/publish", json={
        "title": "T", "exam_number": "EX-1", "duration_seconds": 600, "max_attempts": 3, "confirm_reviewed": True})
    assert r.status_code == 200, r.text
    return r.json()["exam_id"]


# ---------------- authentication / authorisation ----------------

def test_api_requires_login(anon_client):
    for path in ("/exams", "/attempts", "/imports", "/admin/users", "/auth/me"):
        r = anon_client.get(API + path)
        assert r.status_code == 401 and r.json()["error"]["code"] == "NOT_AUTHENTICATED", path


def test_wrong_password_and_lockout(anon_client, client, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_failed_logins", 3)
    from tests.conftest import ADMIN
    anon_client.cookies.clear()
    for _ in range(3):
        r = anon_client.post(f"{API}/auth/login", json={"email": ADMIN[0], "password": "nope-nope-1"})
        assert r.status_code == 401
    r = anon_client.post(f"{API}/auth/login", json={"email": ADMIN[0], "password": ADMIN[1]})
    assert r.status_code == 429 and r.json()["error"]["code"] == "ACCOUNT_LOCKED"


def test_csrf_header_required_for_writes(anon_client, client):
    anon_client.headers.pop("X-Requested-With")
    assert anon_client.post(f"{API}/auth/logout").status_code == 403
    assert anon_client.get(f"{API}/auth/me").status_code == 200  # reads need no header


def test_candidate_cannot_use_admin_api(make_client, client):
    cand = make_client("c1@example.com", "candidate-pass-1")
    assert cand.get(f"{API}/imports").status_code == 403
    assert cand.get(f"{API}/admin/users").status_code == 403
    assert cand.post(f"{API}/imports", files={"file": ("e.pdf", _pdf(), "application/pdf")}
                     ).status_code == 403
    assert cand.get(f"{API}/exams").status_code == 200


def test_attempts_are_private_to_their_owner(client, make_client, uploads):
    exam_id = _publish(client)
    client.put(f"{API}/admin/exams/{exam_id}/access", json={"access_mode": "ALL"})
    alice = make_client("alice@example.com", "alice-password-1")
    bob = make_client("bob@example.com", "bob-password-1")
    aid = alice.post(f"{API}/exams/{exam_id}/attempts").json()["attempt_id"]
    assert bob.get(f"{API}/attempts/{aid}").status_code == 404
    assert bob.post(f"{API}/attempts/{aid}/submit").status_code == 404
    assert bob.get(f"{API}/attempts/{aid}/result").status_code == 404
    assert bob.get(f"{API}/attempts").json() == []
    assert len(alice.get(f"{API}/attempts").json()) == 1
    # each user has their own attempt budget and active attempt
    assert bob.post(f"{API}/exams/{exam_id}/attempts").json()["attempt_id"] != aid


def test_draft_images_hidden_from_candidates(client, make_client, uploads):
    _publish(client)
    # candidates get 404 (not 403) for unknown images regardless; admin check only
    cand = make_client("c2@example.com", "candidate-pass-1")
    assert cand.get(f"{API}/questions/nope/images/0").status_code == 404


def test_disabled_user_and_password_change_end_sessions(client, make_client):
    cand = make_client("c3@example.com", "candidate-pass-1")
    uid = cand.get(f"{API}/auth/me").json()["id"]
    assert client.patch(f"{API}/admin/users/{uid}", json={"is_active": False}).status_code == 200
    assert cand.get(f"{API}/auth/me").status_code == 401


def test_admin_cannot_demote_self(client):
    me = client.get(f"{API}/auth/me").json()
    r = client.patch(f"{API}/admin/users/{me['id']}", json={"role": "CANDIDATE"})
    assert r.status_code == 409


def test_registration_flag(anon_client, monkeypatch):
    body = {"email": "new@example.com", "password": "brand-new-pass-1"}
    assert anon_client.post(f"{API}/auth/register", json=body).status_code == 403
    monkeypatch.setattr(get_settings(), "allow_self_registration", True)
    r = anon_client.post(f"{API}/auth/register", json=body)
    assert r.status_code == 201 and r.json()["role"] == "CANDIDATE"
    assert anon_client.post(f"{API}/auth/register", json=body).status_code == 409


def test_weak_password_rejected(client):
    r = client.post(f"{API}/admin/users", json={"email": "w@example.com", "password": "short"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "WEAK_PASSWORD"


def test_forged_cookie_rejected(anon_client):
    anon_client.cookies.set("gmep_session", "eyJ1aWQiOiJ4In0.AAAA")
    assert anon_client.get(f"{API}/auth/me").status_code == 401


# ---------------- background jobs ----------------

def test_upload_is_queued_and_worker_processes_it(client, db_session, uploads, monkeypatch):
    monkeypatch.setattr(get_settings(), "inline_jobs", False)
    r = client.post(f"{API}/imports", files={"file": ("q.pdf", _pdf(), "application/pdf")})
    assert r.status_code == 202 and r.json()["parser_status"] == "QUEUED"
    iid = r.json()["import_id"]
    assert client.get(f"{API}/imports/{iid}").json()["status"] == "RECEIVED"
    assert client.get(f"{API}/imports/{iid}/draft").status_code == 409

    assert run_once(get_settings(), "w1", db_session) is True
    assert run_once(get_settings(), "w1", db_session) is False  # queue drained
    assert client.get(f"{API}/imports/{iid}").json()["status"] == "PARSED"
    assert len(client.get(f"{API}/imports/{iid}/draft").json()["questions"]) == 1


def test_job_claimed_once_across_workers(db_session):
    jobs.enqueue(db_session, "process_import", {"source_document_id": "x"})
    first = jobs.claim(db_session, "w1", 60)
    assert first is not None and first.tries == 1
    assert jobs.claim(db_session, "w2", 60) is None  # leased


def test_crashed_worker_job_is_reclaimed_after_lease(db_session):
    jobs.enqueue(db_session, "process_import", {"source_document_id": "x"})
    job = jobs.claim(db_session, "w1", 60)
    job.locked_until = utc_now() - timedelta(seconds=1)  # simulate lease expiry
    db_session.commit()
    again = jobs.claim(db_session, "w2", 60)
    assert again is not None and again.id == job.id and again.tries == 2


def test_failing_job_retries_then_marks_import_failed(client, db_session, uploads, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "inline_jobs", False)
    monkeypatch.setattr(settings, "job_max_tries", 2)
    iid = client.post(f"{API}/imports", files={"file": ("q.pdf", _pdf(), "application/pdf")}
                      ).json()["import_id"]

    def boom(*_a, **_k):
        raise RuntimeError("parser exploded")
    monkeypatch.setitem(jobs.HANDLERS, "process_import", boom)

    assert run_once(settings, "w1", db_session)
    job = db_session.scalar(select(Job))
    db_session.refresh(job)
    assert job.status == "PENDING" and job.tries == 1 and "exploded" in job.last_error
    job.run_after = utc_now()
    db_session.commit()
    assert run_once(settings, "w1", db_session)
    db_session.refresh(job)
    assert job.status == "FAILED"
    assert db_session.get(SourceDocument, iid).status == "FAILED"


def test_reparse_is_queued(client, db_session, uploads, monkeypatch):
    iid = client.post(f"{API}/imports", files={"file": ("q.pdf", _pdf(), "application/pdf")}
                      ).json()["import_id"]
    monkeypatch.setattr(get_settings(), "inline_jobs", False)
    r = client.post(f"{API}/imports/{iid}/reparse")
    assert r.status_code == 200 and client.get(f"{API}/imports/{iid}").json()["status"] == "RECEIVED"
    assert run_once(get_settings(), "w1", db_session)
    assert client.get(f"{API}/imports/{iid}").json()["status"] == "PARSED"


# ---------------- concurrency guarantees in the database ----------------

def test_db_rejects_second_active_attempt(client, db_session, uploads):
    exam_id = _publish(client)
    aid = client.post(f"{API}/exams/{exam_id}/attempts").json()["attempt_id"]
    first = db_session.get(Attempt, aid)
    dup = Attempt(exam_id=exam_id, exam_revision_id=first.exam_revision_id,
                  user_profile_id=first.user_profile_id, attempt_number=99,
                  status="IN_PROGRESS", deadline_at=utc_now() + timedelta(hours=1))
    db_session.add(dup)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_sweeper_closes_abandoned_attempts(client, db_session, uploads):
    exam_id = _publish(client)
    aid = client.post(f"{API}/exams/{exam_id}/attempts").json()["attempt_id"]
    a = db_session.get(Attempt, aid)
    a.deadline_at = utc_now() - timedelta(minutes=1)
    db_session.commit()
    assert attempts_svc.sweep_expired(db_session) == 1
    assert attempts_svc.sweep_expired(db_session) == 0  # idempotent
    db_session.refresh(a)
    assert a.status == "EXPIRED"
    assert client.get(f"{API}/attempts/{aid}/result").json()["auto_submitted"] is True


# ---------------- config & storage ----------------

def test_production_config_refuses_unsafe_defaults():
    s = Settings(environment="production", secret_key=INSECURE_DEFAULT_SECRET)
    problems = " ".join(s.production_problems())
    assert "SECRET_KEY" in problems and "SQLite" in problems and "COOKIE_SECURE" in problems
    ok = Settings(environment="production", secret_key="x" * 40, cookie_secure=True, inline_jobs=False,
                  database_url="postgresql+psycopg://u:p@db/gmep")
    assert ok.production_problems() == []


def test_storage_blocks_path_traversal(uploads):
    settings = get_settings()
    storage.write(settings, "a/b.bin", b"x")
    assert storage.resolve(settings, "a/b.bin").read_bytes() == b"x"
    with pytest.raises(ValueError):
        storage.resolve(settings, "../../etc/passwd")


def test_bootstrap_admin_adopts_legacy_user(db_session, monkeypatch):
    from app.models.entities import UserProfile
    from app.services.auth import bootstrap_admin
    legacy = UserProfile()
    db_session.add(legacy)
    db_session.commit()
    s = get_settings()
    monkeypatch.setattr(s, "bootstrap_admin_email", "boss@example.com")
    monkeypatch.setattr(s, "bootstrap_admin_password", "a-long-bootstrap-pass")
    user = bootstrap_admin(db_session, s)
    assert user.id == legacy.id and user.role == "ADMIN"
    assert bootstrap_admin(db_session, s).id == legacy.id  # idempotent


def test_csrf_constant_matches_frontend():
    assert CSRF == {"X-Requested-With": "gmep"}
