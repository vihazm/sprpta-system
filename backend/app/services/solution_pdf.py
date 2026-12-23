"""Draws the solution document (UC-L2-05): one A4 page with the case ID, the complaint summary and the verdict.

Case text can be English, Sinhala or Tamil, so the page uses Noto Sans with the Sinhala and Tamil faces as
fallbacks, and HarfBuzz shapes the letters so they join the way they should. The fonts are in app/assets/fonts.
"""

from datetime import datetime
from pathlib import Path

import segno
from fpdf import FPDF

FONTS = Path(__file__).resolve().parents[1] / "assets" / "fonts"
CRIMSON = (168, 16, 47)
INK = (22, 24, 29)
MUTED = (107, 114, 128)


def _fonts(pdf: FPDF) -> None:
    for family, file in (("Noto", "NotoSans"), ("NotoSinhala", "NotoSansSinhala"), ("NotoTamil", "NotoSansTamil")):
        pdf.add_font(family, "", FONTS / f"{file}-Regular.ttf")
        pdf.add_font(family, "B", FONTS / f"{file}-Bold.ttf")
    pdf.set_fallback_fonts(["NotoSinhala", "NotoTamil"])
    pdf.set_text_shaping(True)


def _section(pdf: FPDF, heading: str, text: str) -> None:
    pdf.ln(4)
    pdf.set_font("Noto", "B", 11)
    pdf.set_text_color(*CRIMSON)
    pdf.cell(0, 7, heading, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Noto", "", 10.5)
    pdf.set_text_color(*INK)
    pdf.multi_cell(0, 5.6, text, align="L", new_x="LMARGIN", new_y="NEXT")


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
    pdf = FPDF(format="A4")
    pdf.set_title(f"Solution document {reference}")
    pdf.set_margins(20, 18, 20)
    pdf.set_auto_page_break(True, margin=18)
    _fonts(pdf)
    pdf.add_page()

    pdf.set_font("Noto", "B", 9)
    pdf.set_text_color(*CRIMSON)
    pdf.cell(0, 5, "SOUTHERN PROVINCIAL ROAD PASSENGER TRANSPORT AUTHORITY", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Noto", "B", 20)
    pdf.set_text_color(*INK)
    pdf.cell(0, 12, "Solution document", new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(*CRIMSON)
    pdf.set_line_width(0.6)
    pdf.line(pdf.l_margin, pdf.get_y() + 1, pdf.w - pdf.r_margin, pdf.get_y() + 1)
    pdf.ln(5)

    facts = [
        ("Case reference", reference),
        ("Against", against),  # whom the implementing staff act on
        ("Vehicle", vehicle),
        ("Route or stand", route),
        ("Area", area),
        ("Decided by", officer),
        ("Date", generated_at.strftime("%d %B %Y, %H:%M")),
    ]
    facts_top = pdf.get_y()
    _qr(pdf, case_url, pdf.w - pdf.r_margin - QR_SIZE, facts_top)
    pdf.set_xy(pdf.l_margin, facts_top)  # drawing the QR code moved the pen; the facts start at the same height
    value_width = pdf.w - pdf.l_margin - pdf.r_margin - 38 - QR_SIZE - 4  # leave the QR code's side free
    for label, value in facts:
        pdf.set_xy(pdf.l_margin, pdf.get_y())
        pdf.set_font("Noto", "", 9.5)
        pdf.set_text_color(*MUTED)
        pdf.cell(38, 6.5, label)
        pdf.set_font("Noto", "B", 10.5)
        pdf.set_text_color(*INK)
        pdf.multi_cell(value_width, 6.5, value or "–", align="L", new_x="LMARGIN", new_y="NEXT")  # a long name wraps
    pdf.set_y(max(pdf.get_y(), facts_top + QR_SIZE + 6))  # the sections below start under the QR code

    _section(pdf, "Complaint summary", summary)
    _section(pdf, "Verdict", verdict)
    _section(pdf, "Reasoning", reasoning)
    _section(pdf, "Solution to carry out", solution_details)

    pdf.ln(8)
    pdf.set_font("Noto", "", 9)
    pdf.set_text_color(*MUTED)
    pdf.multi_cell(
        0,
        5,
        align="L",
        text=
        "Give this document to the implementing staff through official channels. When the work is done, they scan the "
        f"code above or search for case {reference} in the SPRPTA system and mark it as done. {approver} then "
        "approves it to close the case.",
    )
    return bytes(pdf.output())
