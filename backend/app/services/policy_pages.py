"""Show a policy clause where it stands in the original PDF: highlighted on its page, as an image or in the PDF itself."""

import re

import pymupdf

from app.core.config import settings

HIGHLIGHT = (1.0, 0.85, 0.2)  # yellow
PREVIEW_DPI = 110
RUN = 3  # this many words in a row, in the clause's order, mark a page word as part of the clause
SKIP = 4  # words a link of the chain may skip on the page (a margin note) or in the clause (an OCR slip)


def _key(word: str) -> str:
    return re.sub(r"[^\w]", "", word.lower())


def _page_words(page: pymupdf.Page) -> list[tuple]:
    words = page.get_text("words")
    if not words and settings.tessdata_prefix:  # a scan without a text layer: read it now
        words = page.get_text("words", textpage=page.get_textpage_ocr(
            language="sin+eng", dpi=200, full=True, tessdata=settings.tessdata_prefix,
        ))
    return words


def clause_boxes(page: pymupdf.Page, clause_text: str) -> list[pymupdf.Rect]:
    """The boxes of the page's words that belong to the clause.

    The stored clause text is the page text cleaned up (lines joined, quotes fixed), so it is matched word by word:
    a page word counts when it starts, ends or sits inside a run of RUN words that also appears in the clause.
    """
    wanted = [_key(word) for word in clause_text.split()]
    wanted = [word for word in wanted if word]
    runs: dict[tuple, list[int]] = {}
    for j in range(len(wanted) - RUN + 1):
        runs.setdefault(tuple(wanted[j:j + RUN]), []).append(j)
    words = [(word, _key(word[4])) for word in _page_words(page)]
    words = [(word, key) for word, key in words if key]
    keys = [key for _, key in words]
    # (page position, clause position) of every shared run
    pairs = [(i, j) for i in range(len(keys) - RUN + 1) for j in runs.get(tuple(keys[i:i + RUN]), [])]
    # A phrase such as "should not allow" also opens the rules around the clause, so keep only the longest chain of runs
    # that follows the clause in order (both positions rising) without long jumps.
    best = [1] * len(pairs)
    back = [-1] * len(pairs)
    for b, (i, j) in enumerate(pairs):
        for a in range(b):
            page_gap, clause_gap = i - pairs[a][0], j - pairs[a][1]
            if page_gap > 0 and clause_gap > 0 and abs(page_gap - clause_gap) <= SKIP and best[a] + 1 > best[b]:
                best[b], back[b] = best[a] + 1, a
    marked: set[int] = set()
    b = max(range(len(pairs)), key=best.__getitem__, default=-1)
    while b >= 0:
        marked.update(range(pairs[b][0], pairs[b][0] + RUN))
        b = back[b]
    return [pymupdf.Rect(words[i][0][:4]) for i in sorted(marked)]


def _check_page(pdf: pymupdf.Document, page: int) -> None:
    if not 1 <= page <= pdf.page_count:
        raise ValueError("No such page")


def page_preview(pdf_bytes: bytes, clause_text: str, page: int) -> bytes:
    """A PNG of one page with the clause highlighted."""
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
        _check_page(pdf, page)
        sheet = pdf[page - 1]
        for box in clause_boxes(sheet, clause_text):
            sheet.draw_rect(box, color=None, fill=HIGHLIGHT, fill_opacity=0.4, overlay=True)
        return sheet.get_pixmap(dpi=PREVIEW_DPI).tobytes("png")


def highlighted_pdf(pdf_bytes: bytes, clause_text: str, page_start: int, page_end: int) -> bytes:
    """The whole PDF, with the clause marked by highlight annotations on its pages."""
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
        _check_page(pdf, page_start)
        for number in range(page_start, min(page_end, pdf.page_count) + 1):
            sheet = pdf[number - 1]
            boxes = clause_boxes(sheet, clause_text)
            if boxes:
                note = sheet.add_highlight_annot(boxes)
                note.set_colors(stroke=HIGHLIGHT)
                note.update()
        return pdf.tobytes(garbage=1, deflate=True)
