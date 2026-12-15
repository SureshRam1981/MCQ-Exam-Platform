from datetime import timedelta

import pymupdf
import pytest

from app.core.config import get_settings
from app.models.entities import Attempt, utc_now

API = "/api/v1"
PDF_TEXT = (
    "Question 1: Capital of France?\nA. Paris\nB. Rome\nCorrect Answer: A\nExplanation: Geo.\n"
    "Question 2: Pick the primes (Choose two.)\nA. 2\nB. 4\nC. 3\nCorrect Answer: AC\n"
    "Explanation: Primes.\n"
    "Question 3: HOTSPOT Judge.\nCorrect Answer: Yes | No\nExplanation: M.\n"
)


@pytest.fixture()
def exam(client, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path / "uploads"))
    doc = pymupdf.open()
    doc.new_page().insert_text((40, 60), PDF_TEXT, fontsize=9)
    data = doc.tobytes()
    doc.close()
    iid = client.post(f"{API}/imports",
                      files={"file": ("e.pdf", data, "application/pdf")}).json()["import_id"]
    draft = client.get(f"{API}/imports/{iid}/draft").json()
    q3 = next(q for q in draft["questions"] if q["number"] == 3)
    r = client.patch(f"{API}/draft-questions/{q3['question_id']}", json={
        "included": True, "matrix_rows": [
            {"label": "S1", "choices": ["Yes", "No"], "correct": "Yes"},
            {"label": "S2", "choices": ["Yes", "No"], "correct": "No"}]})
    assert r.status_code == 200
    pub = client.post(f"{API}/imports/{iid}/publish", json={
        "title": "T", "exam_number": "EX-1", "duration_seconds": 600, "max_attempts": 2, "confirm_reviewed": True}).json()
    return pub["exam_id"]


def _start(client, exam_id):
    r = client.post(f"{API}/exams/{exam_id}/attempts")
    assert r.status_code in (200, 201), r.text
    return r.json()["attempt_id"]


def _qs(client, aid):
    return {q["number"]: q for q in client.get(f"{API}/attempts/{aid}").json()["questions"]}


def _answer_all_correct(client, aid):
    qs = _qs(client, aid)
    put = lambda n, body: client.put(  # noqa: E731
        f"{API}/attempts/{aid}/responses/{qs[n]['question_id']}", json=body)
    assert put(1, {"selected": ["A"]}).status_code == 200
    assert put(2, {"selected": ["A", "C"]}).status_code == 200
    assert put(3, {"rows": {"R1": "Yes", "R2": "No"}}).status_code == 200


def test_catalogue_and_no_answer_key_leak(client, exam):
    cat = client.get(f"{API}/exams").json()
    assert cat[0]["question_count"] == 3 and cat[0]["attempts_remaining"] == 2
    aid = _start(client, exam)
    text = client.get(f"{API}/attempts/{aid}").text
    for forbidden in ("is_correct", "explanation", "Geo.", "Primes."):
        assert forbidden not in text


def test_start_resumes_active_attempt(client, exam):
    a1 = _start(client, exam)
    r = client.post(f"{API}/exams/{exam}/attempts")
    assert r.status_code == 200 and r.json()["attempt_id"] == a1 and r.json()["resumed"]
    assert client.get(f"{API}/exams").json()[0]["active_attempt_id"] == a1


def test_full_attempt_scores_and_reviews(client, exam):
    aid = _start(client, exam)
    _answer_all_correct(client, aid)
    assert client.get(f"{API}/attempts/{aid}/result").status_code == 409  # not before submit
    res = client.post(f"{API}/attempts/{aid}/submit").json()
    assert (res["correct_count"], res["incorrect_count"], res["unanswered_count"]) == (3, 0, 0)
    assert res["score_percent"] == 100.0 and not res["auto_submitted"]
    q2 = next(q for q in res["review"] if q["number"] == 2)
    assert [o["is_correct"] for o in q2["options"]] == [True, False, True]
    assert q2["explanation"] == "Primes."


def test_scoring_exact_set_and_unanswered(client, exam):
    aid = _start(client, exam)
    qs = _qs(client, aid)
    # multi-select with only one of two correct picks -> wrong (exact-set)
    client.put(f"{API}/attempts/{aid}/responses/{qs[2]['question_id']}", json={"selected": ["A"]})
    # matrix with one row wrong -> wrong
    client.put(f"{API}/attempts/{aid}/responses/{qs[3]['question_id']}",
               json={"rows": {"R1": "Yes", "R2": "Yes"}})
    res = client.post(f"{API}/attempts/{aid}/submit").json()
    assert (res["correct_count"], res["incorrect_count"], res["unanswered_count"]) == (0, 2, 1)
    assert res["correct_count"] + res["incorrect_count"] + res["unanswered_count"] == 3


def test_response_validation(client, exam):
    aid = _start(client, exam)
    qs = _qs(client, aid)
    url = lambda n: f"{API}/attempts/{aid}/responses/{qs[n]['question_id']}"  # noqa: E731
    assert client.put(url(1), json={"selected": ["Z"]}).status_code == 422
    assert client.put(url(1), json={"selected": ["A", "B"]}).status_code == 422  # single: max 1
    assert client.put(url(2), json={"selected": ["A", "B", "C"]}).status_code == 422  # max 2
    assert client.put(url(3), json={"rows": {"R9": "Yes"}}).status_code == 422
    assert client.put(url(3), json={"selected": ["A"]}).status_code == 422
    # clearing an answer makes it unanswered again
    client.put(url(1), json={"selected": ["A"]})
    client.put(url(1), json={"selected": []})
    assert _qs(client, aid)[1]["response"] is None


def test_answers_persist_across_reload(client, exam):
    aid = _start(client, exam)
    qs = _qs(client, aid)
    client.put(f"{API}/attempts/{aid}/responses/{qs[1]['question_id']}", json={"selected": ["B"]})
    assert _qs(client, aid)[1]["response"] == {"selected": ["B"]}


def test_submit_is_idempotent_and_closes_writes(client, exam):
    aid = _start(client, exam)
    _answer_all_correct(client, aid)
    first = client.post(f"{API}/attempts/{aid}/submit").json()
    second = client.post(f"{API}/attempts/{aid}/submit").json()
    assert first == second
    qid = _qs(client, aid)[1]["question_id"]
    r = client.put(f"{API}/attempts/{aid}/responses/{qid}", json={"selected": ["B"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "ATTEMPT_CLOSED"


def test_deadline_expiry_autosubmits_and_rejects_writes(client, exam, db_session):
    aid = _start(client, exam)
    qs = _qs(client, aid)
    client.put(f"{API}/attempts/{aid}/responses/{qs[1]['question_id']}", json={"selected": ["A"]})
    attempt = db_session.get(Attempt, aid)
    attempt.deadline_at = utc_now() - timedelta(seconds=5)
    db_session.commit()

    r = client.put(f"{API}/attempts/{aid}/responses/{qs[2]['question_id']}",
                   json={"selected": ["A", "C"]})
    assert r.status_code == 409  # write after expiry rejected
    state = client.get(f"{API}/attempts/{aid}").json()
    assert state["status"] == "EXPIRED" and state["remaining_seconds"] == 0
    res = client.get(f"{API}/attempts/{aid}/result").json()
    assert res["auto_submitted"] and res["correct_count"] == 1  # saved answer counted, late one not
    assert res["unanswered_count"] == 2


def test_attempt_limit_and_history(client, exam):
    for _ in range(2):
        aid = _start(client, exam)
        client.post(f"{API}/attempts/{aid}/submit")
    r = client.post(f"{API}/exams/{exam}/attempts")
    assert r.status_code == 409 and r.json()["error"]["code"] == "ATTEMPT_LIMIT_REACHED"
    hist = client.get(f"{API}/attempts", params={"exam_id": exam}).json()
    assert [h["attempt_number"] for h in hist] == [2, 1]
    assert client.get(f"{API}/exams").json()[0]["attempts_remaining"] == 0


def test_expired_active_attempt_does_not_block_new_start(client, exam, db_session):
    aid = _start(client, exam)
    a = db_session.get(Attempt, aid)
    a.deadline_at = utc_now() - timedelta(seconds=1)
    db_session.commit()
    new = client.post(f"{API}/exams/{exam}/attempts")
    assert new.status_code == 201 and new.json()["attempt_id"] != aid
    assert new.json()["attempt_number"] == 2
