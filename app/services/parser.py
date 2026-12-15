"""Question parser (GMEP-009/010).

Written to be format-tolerant: question count, numbering, option style and answer layout may
all differ between PDFs. Nothing is hard-coded to one file. Never infers answers; anything
unrecognised becomes a warning, and numbering is reconciled after every parse.
"""
import re
from dataclasses import dataclass, field

from app.services.pdf_extract import IMG_MARKER, PageText

Q_START = re.compile(
    r"^[ \t]*(?:Question|Q)\s*\.?\s*#?\s*(\d+)\s*[:.)\-–—]\s*", re.M | re.I)
OPT_LINE = re.compile(r"^\(?([A-H])[.)]\s+(.*)$")
ANSWER = re.compile(r"^[ \t]*(?:Correct\s+Answers?|Answers?|Ans\.?)\s*[:\-]\s*", re.M | re.I)
EXPLANATION = re.compile(r"^[ \t]*(?:Explanation|Rationale)\s*:\s*", re.M | re.I)
LETTERS = re.compile(r"[A-H]+")
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
CHOOSE = re.compile(r"\((?:Choose|Select)\s+(\w+)\.?\)", re.I)

# Warnings that are informational and do not hold a question back from inclusion.
NON_BLOCKING = {"NO_EXPLANATION", "OCR_USED", "RENUMBERED", "MATRIX_OCR_UNCERTAIN",
                "MATRIX_IMAGE_FALLBACK"}


@dataclass
class ParseWarning:
    code: str
    message: str


@dataclass
class DraftQuestion:
    number: int
    question_type: str  # SINGLE_SELECT | MULTI_SELECT | MATRIX | UNKNOWN
    prompt: str
    source_number: int | None = None
    options: list[tuple[str, str]] = field(default_factory=list)  # (key, text)
    correct_keys: list[str] = field(default_factory=list)
    matrix_answers: list[str] = field(default_factory=list)  # raw answer text per row
    matrix_rows: list[dict] = field(default_factory=list)  # {label, choices, correct}; set by OCR
    explanation: str | None = None
    pages: list[int] = field(default_factory=list)
    images: list[tuple[int, tuple]] = field(default_factory=list)  # (page, bbox)
    warnings: list[ParseWarning] = field(default_factory=list)
    include: bool = True

    def warnings_blocking(self) -> bool:
        return any(w.code not in NON_BLOCKING for w in self.warnings)

    @property
    def confidence(self) -> float:
        return max(0.0, 1.0 - 0.25 * sum(w.code not in NON_BLOCKING for w in self.warnings))


def _clean(text: str) -> str:
    # PDF apostrophes often extract as U+FFFD between letters (e.g. "agent�s").
    return re.sub(r"(?<=\w)�(?=\w)", "'", text)


def join_lines(lines, tight_any_hyphen: bool = False) -> str:
    """Join wrapped lines; remove the space after a line-ending hyphen of a compound word."""
    out = ""
    for raw in lines:
        line = re.sub(r"\s+", " ", raw).strip()
        if not line:
            continue
        if out.endswith("-") and (tight_any_hyphen or line[0].islower()):
            out += line
        else:
            out = f"{out} {line}" if out else line
    return out


def parse_pages(pages: list[PageText]) -> list[DraftQuestion]:
    full, spans, pos = "", [], 0
    for p in pages:
        t = _clean(p.text)
        if t and not t.endswith("\n"):
            t += "\n"
        spans.append((pos, pos + len(t), p))
        full += t
        pos += len(t)

    def pages_for(start: int, end: int) -> list[int]:
        return [p.page_number for s, e, p in spans if s < end and e > start]

    starts = list(Q_START.finditer(full))
    drafts = []
    for i, m in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(full)
        body = full[m.end():end]
        images = []
        for im in IMG_MARKER.finditer(body):
            page = next(p for _, _, p in spans if p.page_number == int(im.group(1)))
            images.append((page.page_number, page.images[int(im.group(2))]))
        body = IMG_MARKER.sub("", body)
        q = _parse_block(int(m.group(1)), body, pages_for(m.start(), end))
        q.images = images
        drafts.append(q)
    return drafts


def _parse_block(number: int, body: str, pages: list[int]) -> DraftQuestion:
    q = DraftQuestion(number, "UNKNOWN", "", source_number=number, pages=pages)
    am = ANSWER.search(body)
    em = EXPLANATION.search(body, am.end() if am else 0)
    if am:
        head = body[: am.start()]
        answer_raw = join_lines(body[am.end(): em.start() if em else len(body)].splitlines(),
                                tight_any_hyphen=True)
        if em:
            q.explanation = join_lines(body[em.end():].splitlines()) or None
        else:
            q.warnings.append(ParseWarning("NO_EXPLANATION", "No explanation found."))
    else:
        answer_raw = ""
        q.warnings.append(ParseWarning("NO_ANSWER", "No answer line found."))
        em = EXPLANATION.search(body)
        head = body[: em.start()] if em else body
        if em:
            q.explanation = join_lines(body[em.end():].splitlines()) or None

    prompt_lines: list[str] = []
    options: list[list] = []
    for line in head.splitlines():
        line = line.strip()
        if not line:
            continue
        om = OPT_LINE.match(line)
        expected = chr(ord("A") + len(options))
        if om and om.group(1).upper() == expected:
            options.append([expected, [om.group(2)]])
        elif options:
            options[-1][1].append(line)
        else:
            prompt_lines.append(line)
    q.prompt = join_lines(prompt_lines)
    q.options = [(k, join_lines(t)) for k, t in options]
    if not q.prompt:
        q.warnings.append(ParseWarning("EMPTY_PROMPT", "Question prompt is empty."))

    if "|" in answer_raw:
        _matrix(q, answer_raw)
    elif answer_raw and (keys := _letters(answer_raw)):
        _choice(q, keys)
    elif am:
        q.warnings.append(
            ParseWarning("UNRECOGNISED_ANSWER", f"Unrecognised answer format: {answer_raw!r}"))
    return q


def _letters(raw: str) -> list[str] | None:
    """'B', 'AC', 'A, C', 'A and C', 'A & C' -> letters; anything else -> None."""
    compact = re.sub(r"\band\b|[,&/\s]+", "", raw, flags=re.I).upper()
    return list(compact) if LETTERS.fullmatch(compact) else None


def _choice(q: DraftQuestion, keys: list[str]) -> None:
    q.correct_keys = keys
    q.question_type = "SINGLE_SELECT" if len(keys) == 1 else "MULTI_SELECT"
    if len(q.options) < 2:
        q.warnings.append(ParseWarning("TOO_FEW_OPTIONS", f"Only {len(q.options)} options parsed."))
    have = {k for k, _ in q.options}
    if len(set(keys)) != len(keys) or not set(keys) <= have:
        q.warnings.append(ParseWarning(
            "ANSWER_NOT_IN_OPTIONS", f"Answer {''.join(keys)} does not match options {sorted(have)}."))
    cm = CHOOSE.search(q.prompt)
    if cm and NUMBER_WORDS.get(cm.group(1).lower(), len(keys)) != len(keys):
        q.warnings.append(ParseWarning(
            "COUNT_MISMATCH", f"Prompt says choose {cm.group(1)}, answer has {len(keys)}."))


def _matrix(q: DraftQuestion, raw: str) -> None:
    answers = [a.strip() for a in raw.split("|")]
    q.question_type = "MATRIX"
    q.matrix_answers = answers
    if any(not a for a in answers):
        q.warnings.append(ParseWarning("MATRIX_ANSWER_UNEXPECTED", f"Empty answer cell in: {raw!r}"))
    # Statements/choices live in an image; the OCR step (hotspot.py) fills matrix_rows.
    q.include = False
    q.warnings.append(ParseWarning(
        "MATRIX_STATEMENTS_IN_IMAGE",
        "Statements are in an image; they must be read from it before this question can be used."))


def numbering_report(drafts: list[DraftQuestion]) -> dict:
    """Reconcile question numbers: how many found, gaps and duplicates."""
    nums = [d.source_number for d in drafts]
    seen, dups = set(), []
    for n in nums:
        if n in seen and n not in dups:
            dups.append(n)
        seen.add(n)
    lo, hi = (min(nums), max(nums)) if nums else (0, 0)
    missing = [n for n in range(lo, hi + 1) if n not in seen] if nums else []
    return {"found": len(nums), "first": lo, "last": hi, "missing": missing,
            "duplicates": dups, "sequential": not missing and not dups and lo in (0, 1)}
