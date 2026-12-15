from pathlib import Path

import pymupdf
import pytest

from app.core.config import get_settings
from app.services.parser import parse_pages
from app.services.pdf_extract import PageText

SAMPLE = Path("data/samples/Q1-Q125-unlocked.pdf")

TEXT = """Question 1: Pick one thing about the agent�s design?
A. first
option wraps
B. second
C. third
Correct Answer: B
Explanation: Because B.

Question 2: Which two apply? (Choose two.)
A. a
B. b
C. c
Correct Answer: AC
Explanation: Reasons.

Question 3: HOTSPOT For each statement choose yes or no.

Correct Answer: Yes | No | Yes
Explanation: Matrix.

Question 4: Mismatch (Choose three.)
A. a
B. b
C. c
Correct Answer: AB
Question 5: No answer here
A. a
B. b
"""


def _pages(text: str) -> list[PageText]:
    return [PageText(1, text)]


def test_parser_single_multi_matrix_and_warnings():
    qs = {q.number: q for q in parse_pages(_pages(TEXT))}
    assert set(qs) == {1, 2, 3, 4, 5}

    q1 = qs[1]
    assert q1.question_type == "SINGLE_SELECT" and q1.correct_keys == ["B"]
    assert "agent's" in q1.prompt  # U+FFFD apostrophe repaired
    assert q1.options[0] == ("A", "first option wraps")
    assert q1.explanation == "Because B."
    assert q1.warnings == [] and q1.include

    q2 = qs[2]
    assert q2.question_type == "MULTI_SELECT" and q2.correct_keys == ["A", "C"]

    q3 = qs[3]
    assert q3.question_type == "MATRIX" and q3.matrix_answers == ["Yes", "No", "Yes"]
    assert not q3.include and q3.warnings[0].code == "MATRIX_STATEMENTS_IN_IMAGE"

    assert "COUNT_MISMATCH" in {w.code for w in qs[4].warnings}
    q5 = qs[5]
    assert q5.question_type == "UNKNOWN" and q5.correct_keys == []  # never guesses an answer
    assert "NO_ANSWER" in {w.code for w in q5.warnings}


def test_question_spanning_pages_records_both_pages():
    pages = [PageText(1, "Question 1: prompt part\n"),
             PageText(2, "A. x\nB. y\nCorrect Answer: A\nExplanation: e\n")]
    (q,) = parse_pages(pages)
    assert q.pages == [1, 2] and q.question_type == "SINGLE_SELECT"


@pytest.fixture()
def upload_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path / "uploads"))
    return tmp_path / "uploads"


def _make_pdf(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 72), text, fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data


def test_upload_rejects_non_pdf(client, upload_dir):
    r = client.post("/api/v1/imports", files={"file": ("x.pdf", b"hello", "application/pdf")})
    assert r.status_code == 415 and r.json()["error"]["code"] == "NOT_A_PDF"


def test_upload_rejects_oversize(client, upload_dir, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_size_mb", 0)
    r = client.post("/api/v1/imports", files={"file": ("x.pdf", b"%PDF-1.7 x", "application/pdf")})
    assert r.status_code == 413


def test_upload_rejects_corrupt_pdf(client, upload_dir):
    r = client.post("/api/v1/imports", files={"file": ("x.pdf", b"%PDF-garbage", "application/pdf")})
    assert r.status_code == 422
    assert not list(upload_dir.glob("*.pdf"))  # nothing left behind


def test_upload_parse_and_duplicate(client, upload_dir):
    pdf = _make_pdf("Question 1: Capital of France?\nA. Paris\nB. Rome\n"
                    "Correct Answer: A\nExplanation: Geography.")
    r = client.post("/api/v1/imports", files={"file": ("quiz.pdf", pdf, "application/pdf")})
    assert r.status_code == 202
    import_id = r.json()["import_id"]
    assert len(list(upload_dir.glob("*.pdf"))) == 1  # generated name, original not reused

    info = client.get(f"/api/v1/imports/{import_id}").json()
    assert info["status"] == "PARSED" and info["statistics"]["questions"] == 1

    draft = client.get(f"/api/v1/imports/{import_id}/draft").json()
    q = draft["questions"][0]
    assert q["type"] == "SINGLE_SELECT" and q["included"] and q["pages"] == [1]
    assert [o["is_correct"] for o in q["options"]] == [True, False]

    dup = client.post("/api/v1/imports", files={"file": ("quiz.pdf", pdf, "application/pdf")})
    assert dup.status_code == 409 and dup.json()["error"]["details"]["import_id"] == import_id


def test_unknown_import_404(client):
    assert client.get("/api/v1/imports/nope").status_code == 404


@pytest.mark.skipif(not SAMPLE.exists(), reason="sample PDF not present")
def test_real_sample_pdf(client, upload_dir):
    r = client.post("/api/v1/imports",
                    files={"file": (SAMPLE.name, SAMPLE.read_bytes(), "application/pdf")})
    assert r.status_code == 202
    iid = r.json()["import_id"]
    stats = client.get(f"/api/v1/imports/{iid}").json()["statistics"]
    assert stats["questions"] == 125
    assert stats["by_type"] == {"SINGLE_SELECT": 67, "MULTI_SELECT": 49, "MATRIX": 9}
    qs = client.get(f"/api/v1/imports/{iid}/draft").json()["questions"]
    assert [q["number"] for q in qs] == list(range(1, 126))
    for q in qs:
        if q["type"] in ("SINGLE_SELECT", "MULTI_SELECT"):
            assert len(q["options"]) >= 2
            assert sum(o["is_correct"] for o in q["options"]) >= 1
