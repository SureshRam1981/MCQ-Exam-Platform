import pymupdf
import pytest

from app.core.config import get_settings

API = "/api/v1"
PUBLISH = {"title": "My Exam", "exam_number": "EX-1", "duration_seconds": 3600, "max_attempts": 10,
           "confirm_reviewed": True}


@pytest.fixture()
def imported(client, tmp_path, monkeypatch):
    """Import a 3-question PDF: one clean single-select, one hotspot, one answerless."""
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path / "uploads"))
    text = (
        "Question 1: Capital of France?\nA. Paris\nB. Rome\nCorrect Answer: A\nExplanation: Geo.\n"
        "Question 2: HOTSPOT Judge each.\nCorrect Answer: Yes | No\nExplanation: M.\n"
        "Question 3: Pick two\nA. a\nB. b\nC. c\nExplanation: none given.\n"
    )
    doc = pymupdf.open()
    doc.new_page().insert_text((40, 60), text, fontsize=9)
    data = doc.tobytes()
    doc.close()
    r = client.post(f"{API}/imports", files={"file": ("q.pdf", data, "application/pdf")})
    iid = r.json()["import_id"]
    draft = client.get(f"{API}/imports/{iid}/draft").json()
    return iid, draft


def _by_num(draft):
    return {q["number"]: q for q in draft["questions"]}


def test_draft_reports_validation_and_blocks_publish(client, imported):
    iid, draft = imported
    qs = _by_num(draft)
    assert qs[1]["included"] and not qs[2]["included"] and not qs[3]["included"]
    assert draft["publishable"] is False  # duration is 0 until set
    r = client.post(f"{API}/imports/{iid}/publish", json=PUBLISH)
    assert r.status_code == 200  # only question 1 is included and valid


def test_publish_requires_review_confirmation(client, imported):
    iid, _ = imported
    r = client.post(f"{API}/imports/{iid}/publish", json={**PUBLISH, "confirm_reviewed": False})
    assert r.status_code == 409 and r.json()["error"]["code"] == "REVIEW_NOT_CONFIRMED"


def test_invalid_included_question_blocks_publication(client, imported):
    iid, draft = imported
    q2 = _by_num(draft)[2]
    # Include hotspot while its row labels are still placeholders.
    client.patch(f"{API}/draft-questions/{q2['question_id']}", json={"included": True})
    r = client.post(f"{API}/imports/{iid}/publish", json=PUBLISH)
    assert r.status_code == 409
    err = r.json()["error"]
    assert err["code"] == "PUBLICATION_BLOCKED" and "2" in err["details"]["questions"]
    # Fix the labels -> publishable.
    r = client.patch(f"{API}/draft-questions/{q2['question_id']}", json={"matrix_rows": [
        {"label": "Claude suits report drafting", "choices": ["Yes", "No"], "correct": "Yes"},
        {"label": "Claude suits 50ms fraud scoring", "choices": ["Yes", "No"], "correct": "No"},
    ]})
    assert r.status_code == 200 and r.json()["validation_errors"] == []
    assert client.post(f"{API}/imports/{iid}/publish", json=PUBLISH).status_code == 200


def test_fix_answerless_question_to_multi_select(client, imported):
    iid, draft = imported
    q3 = _by_num(draft)[3]
    assert q3["type"] == "UNKNOWN"
    r = client.patch(f"{API}/draft-questions/{q3['question_id']}", json={
        "question_type": "MULTI_SELECT", "included": True,
        "options": [{"key": "A", "text": "a", "is_correct": True},
                    {"key": "B", "text": "b", "is_correct": False},
                    {"key": "C", "text": "c", "is_correct": True}]})
    body = r.json()
    assert r.status_code == 200 and body["required_selections"] == 2
    assert body["validation_errors"] == []


def test_single_select_with_two_correct_is_invalid(client, imported):
    _, draft = imported
    q1 = _by_num(draft)[1]
    r = client.patch(f"{API}/draft-questions/{q1['question_id']}", json={"options": [
        {"key": "A", "text": "Paris", "is_correct": True},
        {"key": "B", "text": "Rome", "is_correct": True}]})
    assert any("exactly one" in e for e in r.json()["validation_errors"])


def test_invalid_duration_and_no_included_questions(client, imported):
    iid, draft = imported
    assert client.post(f"{API}/imports/{iid}/publish",
                       json={**PUBLISH, "duration_seconds": 0}).status_code == 422
    q1 = _by_num(draft)[1]
    client.patch(f"{API}/draft-questions/{q1['question_id']}", json={"included": False})
    r = client.post(f"{API}/imports/{iid}/publish", json=PUBLISH)
    assert r.status_code == 409 and r.json()["error"]["details"]["revision"]


def test_published_revision_is_immutable_and_new_revision_works(client, imported):
    iid, draft = imported
    q1 = _by_num(draft)[1]
    pub = client.post(f"{API}/imports/{iid}/publish", json=PUBLISH).json()
    assert pub["status"] == "PUBLISHED" and len(pub["content_hash"]) == 64

    r = client.patch(f"{API}/draft-questions/{q1['question_id']}", json={"prompt": "changed"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "REVISION_IMMUTABLE"
    assert client.post(f"{API}/imports/{iid}/publish", json=PUBLISH).status_code == 409

    rev2 = client.post(f"{API}/exams/{pub['exam_id']}/revisions")
    assert rev2.status_code == 201 and rev2.json()["revision_number"] == 2
    assert client.post(f"{API}/exams/{pub['exam_id']}/revisions").status_code == 409

    new_q = next(q for q in _questions(client, rev2.json()["revision_id"]) if q["number"] == 1)
    assert new_q["question_id"] != q1["question_id"]
    r = client.patch(f"{API}/draft-questions/{new_q['question_id']}", json={"prompt": "changed"})
    assert r.status_code == 200

    pub2 = client.post(f"{API}/exam-revisions/{rev2.json()['revision_id']}/publish",
                       json=PUBLISH).json()
    assert pub2["content_hash"] != pub["content_hash"]
    # Original revision is superseded, not altered.
    val = client.get(f"{API}/exam-revisions/{pub['revision_id']}/validation").json()
    assert val["status"] == "SUPERSEDED"


def _questions(client, revision_id):
    return client.get(f"{API}/exam-revisions/{revision_id}/draft").json()["questions"]
