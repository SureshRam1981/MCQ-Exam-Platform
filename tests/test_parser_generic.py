"""The parser must not depend on a particular PDF: any count, numbering or answer layout."""
import pymupdf
import pytest

from app.core.config import get_settings
from app.services.hotspot import ocr_available, parse_matrix_image
from app.services.parser import numbering_report, parse_pages
from app.services.pdf_extract import PageText

API = "/api/v1"


def _parse(text):
    return parse_pages([PageText(1, text)])


def test_any_question_count_and_numbering_start():
    text = "".join(
        f"Question {n}: Prompt {n}\nA. a\nB. b\nCorrect Answer: A\nExplanation: e\n"
        for n in (7, 8, 9)
    )
    qs = _parse(text)
    assert [q.number for q in qs] == [7, 8, 9]
    rep = numbering_report(qs)
    assert rep["found"] == 3 and rep["missing"] == [] and rep["first"] == 7


def test_large_count_is_fully_read():
    text = "".join(f"Question {n}: P\nA. a\nB. b\nCorrect Answer: B\n" for n in range(1, 301))
    qs = _parse(text)
    assert len(qs) == 300 and all(q.correct_keys == ["B"] for q in qs)


def test_header_option_and_answer_variants():
    text = (
        "Q1. First?\n(A) one\n(B) two\nAnswer: B\n"
        "Question 2) Second? (Choose two.)\nA) x\nB) y\nC) z\nCorrect Answers: A, C\n"
        "Question #3 - Third?\nA. p\nB. q\nAns: A and B\nRationale: because\n"
    )
    qs = {q.number: q for q in _parse(text)}
    assert qs[1].correct_keys == ["B"] and qs[1].options[1] == ("B", "two")
    assert qs[2].correct_keys == ["A", "C"] and qs[2].question_type == "MULTI_SELECT"
    assert qs[3].correct_keys == ["A", "B"] and qs[3].explanation == "because"


def test_multiline_answer_and_hyphen_wrap():
    text = (
        "Question 1: HOTSPOT x\nCorrect Answer: Model Stage | Post-Processing | Pre-\n"
        "Processing | Model Stage\nExplanation: e\n"
        "Question 2: A purpose-\nbuilt tool?\nA. a\nB. b\nCorrect Answer: A\n"
    )
    q1, q2 = _parse(text)
    assert q1.matrix_answers == ["Model Stage", "Post-Processing", "Pre-Processing", "Model Stage"]
    assert "purpose-built" in q2.prompt


def test_numbering_gaps_and_duplicates_reported():
    text = "".join(f"Question {n}: P\nA. a\nB. b\nCorrect Answer: A\n" for n in (1, 2, 4, 4))
    rep = numbering_report(_parse(text))
    assert rep["missing"] == [3] and rep["duplicates"] == [4] and not rep["sequential"]


def test_image_attaches_to_the_question_it_follows():
    pages = [
        PageText(1, "Question 1: One\nA. a\nB. b\nCorrect Answer: A\n[[IMG 1:0]]\n"
                    "Question 2: Two\nA. a\nB. b\nCorrect Answer: B\n",
                 images=[(0, 0, 100, 100)]),
    ]
    q1, q2 = parse_pages(pages)
    assert len(q1.images) == 1 and q2.images == []
    assert "IMG" not in q1.prompt and q1.options[1] == ("B", "b")


# ---- OCR on a generated hotspot image (skipped when OCR isn't installed) ----

def _hotspot_png(statements, choices):
    doc = pymupdf.open()
    page = doc.new_page(width=700, height=60 + 120 * len(statements))
    for i, s in enumerate(statements):
        y = 60 + 120 * i
        page.insert_text((30, y), s, fontsize=14)
        for j, c in enumerate(choices):
            page.insert_text((470, y + 20 + 24 * j), c, fontsize=14)
    page.insert_text((470, 25), "Select Yes or No:", fontsize=14)
    page.insert_text((30, 25), "Answer Area", fontsize=14)
    png = page.get_pixmap(dpi=150).tobytes("png")
    doc.close()
    return png


@pytest.mark.skipif(not ocr_available(), reason="OCR engine not installed")
def test_ocr_reads_statements_and_choices_for_any_row_count():
    for n in (2, 3, 6):
        stmts = [f"Statement number {i} about caching" for i in range(1, n + 1)]
        out = parse_matrix_image(_hotspot_png(stmts, ["Yes", "No"]), n)
        assert out is not None, n
        assert out["choices"] == ["Yes", "No"]
        assert len(out["statements"]) == n
        assert all("Statement number" in s for s in out["statements"])


@pytest.mark.skipif(not ocr_available(), reason="OCR engine not installed")
def test_full_import_with_hotspot_image_includes_question(client, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path / "up"))
    png = _hotspot_png(["Alpha claim about caching", "Beta claim about routing"], ["Yes", "No"])
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((40, 60), "Question 1: HOTSPOT Judge each claim.", fontsize=10)
    page.insert_image(pymupdf.Rect(40, 80, 440, 300), stream=png)
    page.insert_text((40, 340), "Correct Answer: Yes | No", fontsize=10)
    page.insert_text((40, 360), "Explanation: Because.", fontsize=10)
    data = doc.tobytes()
    doc.close()

    iid = client.post(f"{API}/imports", files={"file": ("h.pdf", data, "application/pdf")}
                      ).json()["import_id"]
    info = client.get(f"{API}/imports/{iid}").json()
    assert info["statistics"]["included"] == 1
    q = client.get(f"{API}/imports/{iid}/draft").json()["questions"][0]
    assert q["included"] and len(q["images"]) == 1
    assert [r["label"][:5] for r in q["matrix_rows"]] == ["Alpha", "Beta "]
    assert [[c["key"] for c in r["choices"] if c["is_correct"]] for r in q["matrix_rows"]] == \
        [["Yes"], ["No"]]
    assert client.get(q["images"][0]).status_code == 200


def test_reparse_replaces_draft_and_keeps_published(client, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path / "up"))
    doc = pymupdf.open()
    text = "Question 1: P?" + chr(10) + "A. a" + chr(10) + "B. b" + chr(10)
    text += "Correct Answer: A" + chr(10) + "Explanation: e" + chr(10)
    doc.new_page().insert_text((40, 60), text, fontsize=10)
    data = doc.tobytes()
    doc.close()
    iid = client.post(f"{API}/imports", files={"file": ("r.pdf", data, "application/pdf")}
                      ).json()["import_id"]
    # Re-parsing a draft replaces it (no leftover duplicates).
    assert client.post(f"{API}/imports/{iid}/reparse").status_code == 200
    revs = client.get(f"{API}/imports").json()[0]["revisions"]
    assert [r["status"] for r in revs] == ["DRAFT"]

    pub = client.post(f"{API}/imports/{iid}/publish", json={
        "title": "T", "exam_number": "EX-1", "duration_seconds": 60, "confirm_reviewed": True}).json()
    # Re-parsing after publishing keeps the published exam and creates a new draft beside it.
    assert client.post(f"{API}/imports/{iid}/reparse").status_code == 200
    revs = client.get(f"{API}/imports").json()[0]["revisions"]
    assert sorted(r["status"] for r in revs) == ["DRAFT", "PUBLISHED"]
    assert any(r["revision_id"] == pub["revision_id"] and r["status"] == "PUBLISHED" for r in revs)
    draft = client.get(f"{API}/imports/{iid}/draft").json()
    assert draft["status"] == "DRAFT" and draft["exam_revision_id"] != pub["revision_id"]


def _simple_pdf() -> bytes:
    doc = pymupdf.open()
    text = chr(10).join(["Question 1: P?", "A. a", "B. b", "Correct Answer: A", "Explanation: e"])
    doc.new_page().insert_text((40, 60), text, fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data


def test_delete_import_allows_uploading_same_file_again(client, tmp_path, monkeypatch):
    up = tmp_path / "up"
    monkeypatch.setattr(get_settings(), "upload_dir", str(up))
    data = _simple_pdf()
    iid = client.post(f"{API}/imports", files={"file": ("d.pdf", data, "application/pdf")}
                      ).json()["import_id"]
    assert len(list(up.glob("*.pdf"))) == 1
    # Same file is refused while it exists...
    assert client.post(f"{API}/imports", files={"file": ("d.pdf", data, "application/pdf")}
                       ).status_code == 409
    r = client.delete(f"{API}/imports/{iid}")
    assert r.status_code == 200 and r.json()["revisions_removed"] == 1
    # ...and everything is gone, including the stored file.
    assert client.get(f"{API}/imports").json() == []
    assert client.get(f"{API}/imports/{iid}").status_code == 404
    assert not list(up.glob("*.pdf"))
    # Now it can be uploaded again.
    again = client.post(f"{API}/imports", files={"file": ("d.pdf", data, "application/pdf")})
    assert again.status_code == 202 and again.json()["import_id"] != iid
    assert client.delete(f"{API}/imports/nope").status_code == 404


def test_delete_import_with_attempts_needs_force(client, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path / "up"))
    iid = client.post(f"{API}/imports", files={"file": ("a.pdf", _simple_pdf(), "application/pdf")}
                      ).json()["import_id"]
    pub = client.post(f"{API}/imports/{iid}/publish", json={
        "title": "T", "exam_number": "EX-1", "duration_seconds": 60, "confirm_reviewed": True}).json()
    aid = client.post(f"{API}/exams/{pub['exam_id']}/attempts").json()["attempt_id"]
    client.post(f"{API}/attempts/{aid}/submit")

    r = client.delete(f"{API}/imports/{iid}")
    assert r.status_code == 409 and r.json()["error"]["code"] == "HAS_ATTEMPTS"
    assert r.json()["error"]["details"]["attempts"] == 1
    assert client.get(f"{API}/attempts/{aid}").status_code == 200  # nothing deleted yet

    r = client.delete(f"{API}/imports/{iid}", params={"force": "true"})
    assert r.status_code == 200 and r.json()["attempts_removed"] == 1
    assert client.get(f"{API}/attempts/{aid}").status_code == 404
    assert client.get(f"{API}/exams").json() == []
    assert client.get(f"{API}/attempts").json() == []


# ---- drag-and-drop / mirrored layouts ----

def _layout_png(statements, side_items, stmt_x, choice_x, repeat: bool, extra_header=True):
    """Draw statements at stmt_x (2 wrapped lines each) and choices at choice_x."""
    doc = pymupdf.open()
    page = doc.new_page(width=720, height=80 + 130 * len(statements))
    if extra_header:
        page.insert_text((stmt_x, 25), "Answer Area", fontsize=14)
    for i, s in enumerate(statements):
        y = 70 + 130 * i
        page.insert_text((stmt_x, y), s, fontsize=14)
        page.insert_text((stmt_x, y + 20), f"(continued line {i + 1})", fontsize=14)
        if repeat:
            for j, c in enumerate(side_items):
                page.insert_text((choice_x, y + 24 * j), c, fontsize=14)
    if not repeat:
        for j, c in enumerate(side_items):
            page.insert_text((choice_x, 70 + 40 * j), c, fontsize=14)
    png = page.get_pixmap(dpi=150).tobytes("png")
    doc.close()
    return png


needs_ocr = pytest.mark.skipif(not ocr_available(), reason="OCR engine not installed")


@needs_ocr
def test_choices_on_the_left_dropdown_layout():
    png = _layout_png(["Claim one about caching", "Claim two about routing"],
                      ["Yes", "No"], stmt_x=380, choice_x=30, repeat=True)
    out = parse_matrix_image(png, ["Yes", "No"])
    assert out and out["choices"] == ["Yes", "No"] and len(out["statements"]) == 2
    assert out["statements"][0].startswith("Claim one")


@needs_ocr
@pytest.mark.parametrize("palette_on_right", [True, False])
def test_drag_palette_on_either_side(palette_on_right):
    stmts = ["Persist validated output", "Order prompt sections", "Validate schema"]
    palette = ["Input Preparation", "Prompt Construction", "Output Handling"]
    answers = ["Output Handling", "Prompt Construction", "Output Handling"]
    stmt_x, pal_x = (30, 430) if palette_on_right else (330, 30)
    out = parse_matrix_image(_layout_png(stmts, palette, stmt_x, pal_x, repeat=False), answers)
    assert out is not None
    assert out["choices"] == palette
    assert len(out["statements"]) == 3 and out["statements"][1].startswith("Order prompt")


def test_unreadable_image_still_included_with_numbered_items(monkeypatch):
    """No OCR (or unreadable layout): the question is included and shows its image."""
    from app.services import hotspot
    from app.services.parser import DraftQuestion

    monkeypatch.setattr(hotspot, "_engine", lambda: None)
    q = DraftQuestion(1, "MATRIX", "HOTSPOT x", matrix_answers=["Yes", "No", "Yes"])
    hotspot.resolve_matrix(q, [b"png-bytes"])
    assert q.include and not q.warnings_blocking()
    assert [r["label"] for r in q.matrix_rows] == [f"Item {n} (see image)" for n in (1, 2, 3)]
    assert [r["correct"] for r in q.matrix_rows] == ["Yes", "No", "Yes"]
    assert any(w.code == "MATRIX_IMAGE_FALLBACK" for w in q.warnings)

    # Without any image there is nothing to show, so it stays excluded.
    q2 = DraftQuestion(2, "MATRIX", "HOTSPOT y", matrix_answers=["Yes", "No"])
    hotspot.resolve_matrix(q2, [])
    assert not q2.include


def test_fallback_hotspot_is_included_published_and_scored(client, tmp_path, monkeypatch):
    """Even if OCR can't read the image, the question is usable end-to-end."""
    from app.services import hotspot

    monkeypatch.setattr(hotspot, "_engine", lambda: None)
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path / "up"))
    png = _layout_png(["Claim A", "Claim B", "Claim C"], ["Yes", "No"], 30, 430, repeat=True)
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((40, 60), "Question 1: HOTSPOT Judge each claim.", fontsize=10)
    page.insert_image(pymupdf.Rect(40, 80, 440, 330), stream=png)
    page.insert_text((40, 360), "Correct Answer: Yes | No | Yes", fontsize=10)
    page.insert_text((40, 380), "Explanation: Because.", fontsize=10)
    data = doc.tobytes()
    doc.close()

    iid = client.post(f"{API}/imports", files={"file": ("f.pdf", data, "application/pdf")}
                      ).json()["import_id"]
    stats = client.get(f"{API}/imports/{iid}").json()["statistics"]
    assert stats["included"] == 1 and stats["excluded"] == 0
    draft = client.get(f"{API}/imports/{iid}/draft").json()
    q = draft["questions"][0]
    assert q["included"] and q["validation_errors"] == [] and len(q["images"]) == 1
    assert [w["code"] for w in q["warnings"] if w["code"] != "NO_EXPLANATION"] == \
        ["MATRIX_IMAGE_FALLBACK"]
    assert [r["label"] for r in q["matrix_rows"]][0] == "Item 1 (see image)"

    pub = client.post(f"{API}/imports/{iid}/publish", json={
        "title": "H", "exam_number": "EX-1", "duration_seconds": 600, "confirm_reviewed": True})
    assert pub.status_code == 200
    aid = client.post(f"{API}/exams/{pub.json()['exam_id']}/attempts").json()["attempt_id"]
    state = client.get(f"{API}/attempts/{aid}").json()
    aq = state["questions"][0]
    assert aq["images"] and "is_correct" not in str(aq)  # image shown, no answer key
    assert client.put(f"{API}/attempts/{aid}/responses/{aq['question_id']}",
                      json={"rows": {"R1": "Yes", "R2": "No", "R3": "Yes"}}).status_code == 200
    assert client.post(f"{API}/attempts/{aid}/submit").json()["correct_count"] == 1
