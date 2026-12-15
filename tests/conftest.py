import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.db.session import build_engine, get_db
from app.main import app
from app.services import auth as auth_svc

ADMIN = ("admin@example.com", "admin-password-1")
CANDIDATE = ("cand@example.com", "candidate-pass-1")
CSRF = {"X-Requested-With": "gmep"}


@pytest.fixture(autouse=True)
def _settings(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "inline_jobs", True)
    monkeypatch.setattr(s, "secret_key", "t" * 40)
    monkeypatch.setattr(s, "allow_self_registration", False)


@pytest.fixture()
def test_engine(tmp_path):
    """SQLite by default; set GMEP_TEST_DATABASE_URL to run the whole suite on PostgreSQL."""
    url = os.environ.get("GMEP_TEST_DATABASE_URL") or f"sqlite:///{tmp_path / 'test.db'}"
    engine = build_engine(url)
    from app import models  # noqa: F401
    from app.db.base import Base
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()
    if url.startswith("postgresql"):
        cleanup = build_engine(url)
        Base.metadata.drop_all(cleanup)
        cleanup.dispose()


@pytest.fixture()
def db_session(test_engine):
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def anon_client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, headers=CSRF) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _login(c: TestClient, creds) -> TestClient:
    r = c.post("/api/v1/auth/login", json={"email": creds[0], "password": creds[1]})
    assert r.status_code == 200, r.text
    return c


@pytest.fixture()
def client(anon_client, db_session):
    """Administrator session (admins may also take exams, so existing flows keep working)."""
    auth_svc.create_user(db_session, get_settings(), *ADMIN[:1], ADMIN[1], "Admin", "ADMIN")
    return _login(anon_client, ADMIN)


@pytest.fixture()
def make_client(db_session):
    """Factory for independent sessions: make_client(email, password, role)."""
    created = []

    def factory(email, password, role="CANDIDATE"):
        auth_svc.create_user(db_session, get_settings(), email, password, email.split("@")[0], role)
        c = TestClient(app, headers=CSRF)
        c.__enter__()
        created.append(c)
        return _login(c, (email, password))

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    yield factory
    for c in created:
        c.__exit__(None, None, None)
    app.dependency_overrides.clear()
