"""Multiple exams with name + number, and per-candidate access."""
import pymupdf
import pytest

from app.core.config import get_settings

API = "/api/v1"


def _pdf(n: int) -> bytes:
    doc = pymupdf.open()
    doc.new_page().insert_text(
        (40, 60), f"Question 1: Exam {n} question?\nA. Yes\nB. No\nCorrect Answer: A\n"
                  "Explanation: x.\n", fontsize=9)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture(autouse=True)
def _uploads(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path / "uploads"))


def publish(admin, n: int, number: str | None, title: str | None = None):
    iid = admin.post(f"{API}/imports", files={"file": (f"e{n}.pdf", _pdf(n), "application/pdf")}
                     ).json()["import_id"]
    body = {"title": title or f"Exam {n}", "duration_seconds": 600, "confirm_reviewed": True}
    if number:
        body["exam_number"] = number
    return admin.post(f"{API}/imports/{iid}/publish", json=body)


def test_number_required_normalised_and_unique(client):
    r = publish(client, 1, None)
    assert r.status_code == 422 and r.json()["error"]["code"] == "EXAM_NUMBER_REQUIRED"
    assert publish(client, 1, "az 104").status_code == 422  # space not allowed
    ok = publish(client, 1, "az-104")
    assert ok.status_code == 200
    dup = publish(client, 2, "AZ-104")
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "EXAM_NUMBER_TAKEN"
    exams = client.get(f"{API}/admin/exams").json()
    assert {e["exam_number"] for e in exams if e["published_revision"]} == {"AZ-104"}


def test_new_revision_keeps_number(client):
    exam_id = publish(client, 1, "AZ-104").json()["exam_id"]
    rev = client.post(f"{API}/exams/{exam_id}/revisions").json()["revision_id"]
    r = client.post(f"{API}/exam-revisions/{rev}/publish", json={
        "title": "Exam 1 v2", "duration_seconds": 600, "confirm_reviewed": True})
    assert r.status_code == 200
    assert client.get(f"{API}/admin/exams").json()[0]["exam_number"] == "AZ-104"


def test_candidates_only_see_and_start_assigned_exams(client, make_client):
    e1 = publish(client, 1, "AZ-104", "Azure Admin").json()["exam_id"]
    e2 = publish(client, 2, "AZ-900", "Azure Fundamentals").json()["exam_id"]
    alice = make_client("alice@example.com", "alice-password-1")
    bob = make_client("bob@example.com", "bob-password-1")
    alice_id = alice.get(f"{API}/auth/me").json()["id"]

    # default is assigned-only: nobody sees anything yet
    assert alice.get(f"{API}/exams").json() == []
    r = alice.post(f"{API}/exams/{e1}/attempts")
    assert r.status_code == 403 and r.json()["error"]["code"] == "EXAM_ACCESS_DENIED"

    out = client.put(f"{API}/admin/exams/{e1}/access", json={"user_ids": [alice_id]}).json()
    assert [c["email"] for c in out["candidates"] if c["assigned"]] == ["alice@example.com"]
    cat = alice.get(f"{API}/exams").json()
    assert [(e["exam_number"], e["title"]) for e in cat] == [("AZ-104", "Azure Admin")]
    assert alice.post(f"{API}/exams/{e1}/attempts").status_code == 201
    assert alice.post(f"{API}/exams/{e2}/attempts").status_code == 403
    assert bob.get(f"{API}/exams").json() == []
    assert bob.post(f"{API}/exams/{e1}/attempts").status_code == 403

    # open an exam to everyone
    client.put(f"{API}/admin/exams/{e2}/access", json={"access_mode": "ALL"})
    assert {e["exam_number"] for e in bob.get(f"{API}/exams").json()} == {"AZ-900"}
    assert {e["exam_number"] for e in alice.get(f"{API}/exams").json()} == {"AZ-104", "AZ-900"}


def test_revoking_access_hides_exam_but_keeps_history(client, make_client):
    e1 = publish(client, 1, "AZ-104").json()["exam_id"]
    alice = make_client("alice@example.com", "alice-password-1")
    uid = alice.get(f"{API}/auth/me").json()["id"]
    client.put(f"{API}/admin/exams/{e1}/access", json={"user_ids": [uid]})
    aid = alice.post(f"{API}/exams/{e1}/attempts").json()["attempt_id"]
    alice.post(f"{API}/attempts/{aid}/submit")
    client.put(f"{API}/admin/exams/{e1}/access", json={"user_ids": []})
    assert alice.get(f"{API}/exams").json() == []
    assert alice.post(f"{API}/exams/{e1}/attempts").status_code == 403
    hist = alice.get(f"{API}/attempts").json()
    assert len(hist) == 1 and hist[0]["exam_number"] == "AZ-104"
    assert alice.get(f"{API}/attempts/{aid}/result").status_code == 200


def test_admin_can_take_any_exam(client):
    e1 = publish(client, 1, "AZ-104").json()["exam_id"]
    assert [e["exam_number"] for e in client.get(f"{API}/exams").json()] == ["AZ-104"]
    assert client.post(f"{API}/exams/{e1}/attempts").status_code == 201


def test_edit_name_and_number(client):
    e1 = publish(client, 1, "AZ-104").json()["exam_id"]
    publish(client, 2, "AZ-900")
    ok = client.patch(f"{API}/admin/exams/{e1}", json={"exam_number": "az-305", "title": "Renamed"})
    assert ok.json()["exam_number"] == "AZ-305" and ok.json()["title"] == "Renamed"
    clash = client.patch(f"{API}/admin/exams/{e1}", json={"exam_number": "AZ-900"})
    assert clash.status_code == 409


def test_access_api_is_admin_only_and_validates(client, make_client):
    e1 = publish(client, 1, "AZ-104").json()["exam_id"]
    cand = make_client("c@example.com", "candidate-pass-1")
    assert cand.get(f"{API}/admin/exams").status_code == 403
    assert cand.put(f"{API}/admin/exams/{e1}/access", json={"access_mode": "ALL"}).status_code == 403
    assert client.put(f"{API}/admin/exams/{e1}/access", json={"access_mode": "X"}).status_code == 422
    assert client.put(f"{API}/admin/exams/{e1}/access", json={"user_ids": ["nope"]}).status_code == 422
