"""Draws the solution document (UC-L2-05): one A4 page with the case ID, the complaint summary and the verdict.

It has the look of the other SPRPTA documents (pdf_design), so English, Sinhala and Tamil case text all print.
"""

from datetime import datetime
from pathlib import Path

import segno
from fpdf import FPDF

from app.services.pdf_design import INK, MUTED, Document, heading, style, tinted_box, title

VALUE_LINE = 6.5
FACT_LABEL = 34


def _section(pdf: FPDF, name: str, text: str) -> None:
    heading(pdf, name, keep=18)
    style(pdf, 10.5)
    pdf.multi_cell(0, 5.8, text, align="L", new_x="LMARGIN", new_y="NEXT")


def _lines(pdf: FPDF, width: float, height: float, text: str) -> int:
    """How many lines the text takes at this width, in the current font."""
    return len(pdf.multi_cell(width, height, text, align="L", dry_run=True, output="LINES"))


def _facts(pdf: FPDF, facts: list[tuple[str, str]], case_url: str) -> None:
    """The case facts in a tinted panel with the QR code on its right."""
    padding = 5
    value_width = pdf.epw - 2 * padding - FACT_LABEL - QR_SIZE - 6  # leave the QR code's side free
    style(pdf, 10.5, bold=True)
    text_height = sum(_lines(pdf, value_width, VALUE_LINE, value or "–") * VALUE_LINE for _, value in facts)
    height = max(text_height, QR_SIZE + 5) + 2 * padding
    top = pdf.get_y()
    tinted_box(pdf, top, height)
    _qr(pdf, case_url, pdf.w - pdf.r_margin - QR_SIZE - padding, top + padding)
    pdf.set_xy(pdf.l_margin, top + padding)  # drawing the QR code moved the pen
    for label, value in facts:
        pdf.set_x(pdf.l_margin + padding)
        style(pdf, 9.5, MUTED)
        pdf.cell(FACT_LABEL, VALUE_LINE, label)
        style(pdf, 10.5, INK, bold=True)
        pdf.multi_cell(value_width, VALUE_LINE, value or "–", align="L", new_x="LMARGIN", new_y="NEXT")  # long ones wrap
    pdf.set_y(top + height)


QR_SIZE = 32  # millimetres, the quiet margin included


def _qr(pdf: FPDF, text: str, x: float, y: float) -> None:
    """Draws a QR code of `text` as small squares, so no imaging library is needed. Scanning it opens the case."""
    matrix = [list(row) for row in segno.make(text, error="m", boost_error=False).matrix]
    margin = 2  # modules of empty space around it, which scanners need
    cells = len(matrix) + 2 * margin
    cell = QR_SIZE / cells
    pdf.set_fill_color(255, 255, 255)
    pdf.rect(x, y, QR_SIZE, QR_SIZE, style="F")
    pdf.set_fill_color(*INK)
    for row, line in enumerate(matrix):
        for col, dark in enumerate(line):
            if dark:
                pdf.rect(x + (col + margin) * cell, y + (row + margin) * cell, cell + 0.02, cell + 0.02, style="F")
    pdf.set_font("Noto", "", 7.5)
    pdf.set_text_color(*MUTED)
    pdf.set_xy(x - 4, y + QR_SIZE + 0.5)
    pdf.cell(QR_SIZE + 8, 4, "Scan to open this case", align="C")


def render(
    *,
    reference: str,
    case_url: str,
    area: str,
    vehicle: str,
    route: str,
    against: str,
    officer: str,
    generated_at: datetime,
    summary: str,
    verdict: str,
    reasoning: str,
    solution_details: str,
    approver: str,  # who closes the case once the work is done
) -> bytes:
    pdf = Document(f"Solution document {reference}", "Solution document")
    title(pdf, "Solution document")

    facts = [
        ("Case reference", reference),
        ("Against", against),  # whom the implementing staff act on
        ("Vehicle", vehicle),
        ("Route or stand", route),
        ("Area", area),
        ("Decided by", officer),
        ("Date", generated_at.strftime("%d %B %Y, %H:%M")),
    ]
    _facts(pdf, facts, case_url)

    _section(pdf, "Complaint summary", summary)
    _section(pdf, "Verdict", verdict)
    _section(pdf, "Reasoning", reasoning)
    _section(pdf, "Solution to carry out", solution_details)

    note = (
        "Give this document to the implementing staff through official channels. When the work is done, they scan the "
        f"code above or search for case {reference} in the SPRPTA system and mark it as done. {approver} then "
        "approves it to close the case."
    )
    padding = 4
    style(pdf, 9, MUTED)
    height = _lines(pdf, pdf.epw - 2 * padding, 5, note) * 5 + 2 * padding
    if pdf.get_y() + 8 + height > pdf.page_break_trigger:
        pdf.add_page()
    else:
        pdf.ln(8)
    top = pdf.get_y()
    tinted_box(pdf, top, height)
    pdf.set_xy(pdf.l_margin + padding, top + padding)
    style(pdf, 9, MUTED)
    pdf.multi_cell(pdf.epw - 2 * padding, 5, note, align="L")
    return bytes(pdf.output())
