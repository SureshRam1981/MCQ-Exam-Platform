"""PDF text extraction (GMEP-007). Page numbers are 1-based.

Text is extracted block-by-block in reading order. Meaningful images are kept in that flow as
`[[IMG page:index]]` marker lines so the parser can attach each image to the question it
belongs to, whatever the question numbering or page layout happens to be.
"""
import re
from dataclasses import dataclass, field

import pymupdf

MIN_IMG_W, MIN_IMG_H = 80, 40  # points; ignores logos/rules/decoration
BLOCK_FLAGS = pymupdf.TEXTFLAGS_BLOCKS | pymupdf.TEXT_PRESERVE_IMAGES
IMG_MARKER = re.compile(r"^\[\[IMG (\d+):(\d+)\]\]\s*$", re.M)


class PdfError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class PageText:
    page_number: int
    text: str
    method: str = "TEXT"
    images: list[tuple[float, float, float, float]] = field(default_factory=list)  # bboxes
    needs_ocr: bool = False
    warnings: list[str] = field(default_factory=list)

    @property
    def image_count(self) -> int:
        return len(self.images)


def open_pdf(source: str | bytes) -> pymupdf.Document:
    """Open a PDF from a path or raw bytes, rejecting unreadable/encrypted files."""
    try:
        if isinstance(source, bytes):
            doc = pymupdf.open(stream=source, filetype="pdf")
        else:
            doc = pymupdf.open(source)
    except Exception as exc:  # corrupt / unreadable
        raise PdfError("PDF_UNREADABLE", "The file could not be read as a PDF.") from exc
    if doc.needs_pass or doc.is_encrypted:
        doc.close()
        raise PdfError("PDF_ENCRYPTED", "The PDF is encrypted; provide an unlocked copy.")
    return doc


def extract_pages(path: str, low_text_threshold: int = 30) -> list[PageText]:
    doc = open_pdf(path)
    try:
        pages = []
        for page in doc:
            parts: list[str] = []
            images: list[tuple[float, float, float, float]] = []
            for x0, y0, x1, y1, text, _no, kind in page.get_text("blocks", sort=True, flags=BLOCK_FLAGS):
                if kind == 1:  # image block
                    if (x1 - x0) >= MIN_IMG_W and (y1 - y0) >= MIN_IMG_H:
                        parts.append(f"[[IMG {page.number + 1}:{len(images)}]]\n")
                        images.append((x0, y0, x1, y1))
                else:
                    parts.append(text if text.endswith("\n") else text + "\n")
            text = "".join(parts)
            pt = PageText(page.number + 1, text, images=images)
            if len(IMG_MARKER.sub("", text).strip()) < low_text_threshold and not images:
                pt.needs_ocr = True
                pt.warnings.append("LOW_TEXT: page has little or no extractable text; OCR needed")
            pages.append(pt)
        return pages
    finally:
        doc.close()


def render_clip(path: str, page_number: int, bbox, dpi: int = 200) -> bytes:
    """Render a region of a page to PNG bytes."""
    doc = open_pdf(path)
    try:
        pix = doc[page_number - 1].get_pixmap(dpi=dpi, clip=pymupdf.Rect(*bbox))
        return pix.tobytes("png")
    finally:
        doc.close()
