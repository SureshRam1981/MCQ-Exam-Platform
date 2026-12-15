"""Read hotspot / drag-and-drop / matrix questions from their answer-area image via OCR.

Handles layouts generically (nothing here is tied to one PDF):
  * REPEAT  - every statement row has its own dropdown listing the same choices
              (Yes/No, Pre/Post-Processing, ...). Choices may be on the left OR the right.
  * PALETTE - choices are listed once (drag options) and statements sit on the other side.
The correct answers always come from the PDF's own text ("Correct Answer: a | b | c"), never
from OCR. If the image can't be read, the question is still included: it shows the image with
numbered items so it can be answered, and is flagged for review.
"""
import difflib
import io
import re
from collections import Counter
from functools import lru_cache

from app.services.parser import DraftQuestion, ParseWarning

HEADER_WORDS = ("answer area", "drag", "select", "choose", "options", "instructions")


@lru_cache(maxsize=1)
def _engine():
    try:
        from rapidocr import RapidOCR
        return RapidOCR()
    except Exception:  # OCR is optional
        return None


def ocr_available() -> bool:
    return _engine() is not None


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _is_header(text: str) -> bool:
    t = text.strip().lower()
    return t.endswith(":") or len(t) < 2 or any(t.startswith(w) for w in HEADER_WORDS)


def _read_items(png: bytes, engine):
    import pymupdf
    pix = pymupdf.Pixmap(io.BytesIO(png))
    res = engine(png)
    if res is None or res.boxes is None or not len(res.txts):
        return [], pix.width
    items = []
    for box, text, score in zip(res.boxes, res.txts, res.scores, strict=True):
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        items.append({"x0": min(xs), "y": sum(ys) / len(ys), "text": text.strip(),
                      "score": float(score)})
    return items, pix.width


def _split_columns(items: list[dict], width: float) -> tuple[list[dict], list[dict]]:
    """Split into left/right columns at the widest horizontal gap between text starts."""
    xs = sorted(i["x0"] for i in items)
    mid = width / 2
    if len(xs) > 1:
        gap, at = max((xs[k + 1] - xs[k], (xs[k + 1] + xs[k]) / 2) for k in range(len(xs) - 1))
        if gap >= 0.12 * width:
            mid = at
    return [i for i in items if i["x0"] < mid], [i for i in items if i["x0"] >= mid]


def _repeated_keys(col: list[dict], n_rows: int) -> set[str]:
    counts = Counter(_norm(i["text"]) for i in col)
    if n_rows >= 2:
        return {k for k, c in counts.items() if c >= 2 and k}
    return {_norm(i["text"]) for i in col if not _is_header(i["text"])}


def _repeat_layout(choice_col, stmt_col, keys, n_rows) -> dict | None:
    choice_items = sorted((i for i in choice_col if _norm(i["text"]) in keys), key=lambda i: i["y"])
    if not choice_items:
        return None
    chunks: list[list[dict]] = []  # a new row starts when a choice repeats
    cur: list[dict] = []
    seen: set[str] = set()
    for it in choice_items:
        k = _norm(it["text"])
        if k in seen:
            chunks.append(cur)
            cur, seen = [], set()
        cur.append(it)
        seen.add(k)
    chunks.append(cur)
    if len(chunks) != n_rows:
        return None
    last_y = [max(i["y"] for i in c) for c in chunks]
    stmts: list[list[dict]] = [[] for _ in chunks]
    for it in sorted(stmt_col, key=lambda i: i["y"]):
        if _is_header(it["text"]):
            continue
        for r, ly in enumerate(last_y):
            if it["y"] <= ly + 3:
                stmts[r].append(it)
                break
    statements = [" ".join(i["text"] for i in s).strip() for s in stmts]
    used = [i for s in stmts for i in s] + [i for c in chunks for i in c]
    return {"statements": statements, "choices": [i["text"] for i in chunks[0]],
            "min_score": min(i["score"] for i in used) if used else 0.0}


def _palette_layout(left, right, answers: list[str]) -> dict | None:
    """Choices listed once on one side, N statements on the other side."""
    n = len(answers)
    distinct = [a for a in dict.fromkeys(answers) if a]

    def matched(col):
        texts = [i["text"] for i in col if not _is_header(i["text"])]
        return sum(1 for a in distinct if _match_choice(a, texts) is not None)

    ml, mr = matched(left), matched(right)
    if max(ml, mr) == 0 or max(ml, mr) < len(distinct) / 2:
        return None
    pal, stm = (left, right) if ml >= mr else (right, left)
    palette = sorted((i for i in pal if not _is_header(i["text"])), key=lambda i: i["y"])
    lines = sorted((i for i in stm if not _is_header(i["text"])), key=lambda i: i["y"])
    if len(palette) < 2 or len(lines) < n:
        return None
    if n == 1:
        groups = [lines]
    else:
        gaps = sorted(((lines[k + 1]["y"] - lines[k]["y"], k) for k in range(len(lines) - 1)),
                      reverse=True)
        cuts = sorted(k for _, k in gaps[: n - 1])
        inner = [g for g, k in gaps[n - 1:]]
        if len(cuts) != n - 1 or (inner and gaps[n - 2][0] < 1.15 * max(inner)):
            return None  # row boundaries are not distinguishable from wrapped lines
        groups, start = [], 0
        for c in cuts:
            groups.append(lines[start: c + 1])
            start = c + 1
        groups.append(lines[start:])
    statements = [" ".join(i["text"] for i in g).strip() for g in groups]
    used = [i["score"] for g in groups for i in g] + [i["score"] for i in palette]
    return {"statements": statements, "choices": [i["text"] for i in palette],
            "min_score": min(used)}


def parse_matrix_image(png: bytes, answers: list[str] | int) -> dict | None:
    """Return {'statements', 'choices', 'min_score'} or None if the layout isn't recognised."""
    engine = _engine()
    ans = answers if isinstance(answers, list) else [""] * answers
    n = len(ans)
    if engine is None or n < 1:
        return None
    items, width = _read_items(png, engine)
    if not items:
        return None
    left, right = _split_columns(items, width)
    rep_l, rep_r = _repeated_keys(left, n), _repeated_keys(right, n)
    if n >= 2 and (rep_l or rep_r):
        # The side with more repeated entries holds the per-row dropdown choices.
        count = lambda col, keys: sum(1 for i in col if _norm(i["text"]) in keys)  # noqa: E731
        if count(right, rep_r) >= count(left, rep_l):
            out = _repeat_layout(right, left, rep_r, n)
        else:
            out = _repeat_layout(left, right, rep_l, n)
    elif n == 1:
        out = _repeat_layout(right, left, rep_r, n)
    else:
        out = _palette_layout(left, right, ans)
    if not out or any(not s for s in out["statements"]) or len(out["choices"]) < 2:
        return None
    return out


def _match_choice(answer: str, choices: list[str]) -> str | None:
    n = _norm(answer)
    if not n:
        return None
    for c in choices:
        if _norm(c) == n:
            return c
    best = difflib.get_close_matches(n, [_norm(c) for c in choices], n=1, cutoff=0.85)
    return next((c for c in choices if _norm(c) == best[0]), None) if best else None


def resolve_matrix(q: DraftQuestion, images: list[bytes]) -> None:
    """Fill q.matrix_rows from its image(s) + text answers; update warnings/include."""
    answers = q.matrix_answers
    parsed = None
    for png in images:
        parsed = parse_matrix_image(png, answers)
        if parsed:
            break
    q.warnings = [w for w in q.warnings if w.code != "MATRIX_STATEMENTS_IN_IMAGE"]

    if not parsed:
        # Fallback: numbered items; choices inferred from the answer text. The question is
        # still included when an image exists, because the image shows what to answer.
        distinct = list(dict.fromkeys(a for a in answers if a))
        choices = ["Yes", "No"] if {_norm(a) for a in distinct} <= {"yes", "no"} else distinct
        if len(choices) < 2:
            choices = [*choices, "(other)"]
        page = q.pages[0] if q.pages else "?"
        label = (lambda n: f"Item {n} (see image)") if images else \
            (lambda n: f"Statement {n} (see source page {page})")
        q.matrix_rows = [{"label": label(n), "choices": choices,
                          "correct": _match_choice(a, choices) or a}
                         for n, a in enumerate(answers, start=1)]
        if images:
            reason = ("OCR is not installed" if not ocr_available()
                      else "its layout could not be read reliably")
            q.warnings.append(ParseWarning(
                "MATRIX_IMAGE_FALLBACK",
                f"The image was not transcribed ({reason}); the exam shows it with numbered "
                "items. Choices are inferred from the answer key and may be incomplete — "
                "enter the statements and full choice list in review if you can."))
            q.include = True
        else:
            q.warnings.append(ParseWarning(
                "MATRIX_STATEMENTS_IN_IMAGE",
                "No image was found for this matrix question; enter its statements in review."))
            q.include = False
        return

    choices = list(parsed["choices"])
    bad = []
    for ans in answers:
        if _match_choice(ans, choices) is None:
            bad.append(ans)
            if ans:
                choices.append(ans)
    rows = [{"label": stmt, "choices": choices, "correct": _match_choice(ans, choices) or ans}
            for stmt, ans in zip(parsed["statements"], answers, strict=True)]
    q.matrix_rows = rows
    q.include = True
    if bad or parsed["min_score"] < 0.8:
        q.warnings.append(ParseWarning(
            "MATRIX_OCR_UNCERTAIN",
            "Statements were read from the image but need checking"
            + (f"; answers not among the choices read from the image: {bad}" if bad else "")
            + "."))
    else:
        q.warnings.append(ParseWarning(
            "OCR_USED", "Statements and choices were read from the image by OCR; please verify."))
