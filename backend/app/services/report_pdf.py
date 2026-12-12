"""Draws the Level 2 area report as an A4 PDF: the SPRPTA header, the area, the period and the date it was made, then
the figures. It uses the same fonts and colours as the solution document (solution_pdf), so Sinhala and Tamil names
of categories print correctly. Counts and days only, never a name or a contact."""

from typing import Any

from fpdf import FPDF

from app.schemas.l2_reports import AreaReportOut
from app.services.solution_pdf import CRIMSON, INK, MUTED, _fonts

LABEL_WIDTH = 84
VALUE_WIDTH = 43


def _shown(value: Any) -> str:
    return "–" if value == "" or value is None else str(value)


def _fit(pdf: FPDF, text: str, width: float) -> str:
    """The text, cut with an ellipsis if it is wider than its column, so it never runs into the numbers."""
    room = width - 2
    if pdf.get_string_width(text) <= room:
        return text
    while text and pdf.get_string_width(text + "…") > room:
        text = text[:-1]
    return text + "…"


def _heading(pdf: FPDF, text: str) -> None:
    if pdf.get_y() > pdf.h - 55:  # keep a heading with its first rows
        pdf.add_page()
    pdf.ln(4)
    pdf.set_font("Noto", "B", 11)
    pdf.set_text_color(*CRIMSON)
    pdf.cell(0, 7, text, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Noto", "", 8.5)
    pdf.set_text_color(*MUTED)
    pdf.cell(LABEL_WIDTH, 5, "")
    pdf.cell(VALUE_WIDTH, 5, "This period", align="R")
    pdf.cell(VALUE_WIDTH, 5, "Previous period", align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(*MUTED)
    pdf.set_line_width(0.2)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())


def render(data: AreaReportOut, table: list[tuple[str, str, Any, Any]]) -> bytes:
    pdf = FPDF(format="A4")
    pdf.set_title(f"Area report {data.area} {data.date_from} to {data.date_to}")
    pdf.set_margins(20, 18, 20)
    pdf.set_auto_page_break(True, margin=18)
    _fonts(pdf)
    pdf.add_page()

    pdf.set_font("Noto", "B", 9)
    pdf.set_text_color(*CRIMSON)
    pdf.cell(0, 5, "SOUTHERN PROVINCIAL ROAD PASSENGER TRANSPORT AUTHORITY", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Noto", "B", 20)
    pdf.set_text_color(*INK)
    pdf.cell(0, 12, "Area report", new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(*CRIMSON)
    pdf.set_line_width(0.6)
    pdf.line(pdf.l_margin, pdf.get_y() + 1, pdf.w - pdf.r_margin, pdf.get_y() + 1)
    pdf.ln(5)

    for label, value in (
        ("Area", data.area),
        ("Period", f"{data.date_from:%d %b %Y} to {data.date_to:%d %b %Y}"),
        ("Compared with", f"{data.previous_from:%d %b %Y} to {data.previous_to:%d %b %Y}"),
        ("Generated", f"{data.generated_at:%d %B %Y, %H:%M}"),
    ):
        pdf.set_font("Noto", "", 9.5)
        pdf.set_text_color(*MUTED)
        pdf.cell(38, 6.5, label)
        pdf.set_font("Noto", "B", 10.5)
        pdf.set_text_color(*INK)
        pdf.cell(0, 6.5, value, new_x="LMARGIN", new_y="NEXT")

    section = None
    for name, item, current, previous in table:
        if name != section:
            section = name
            _heading(pdf, name)
        pdf.set_font("Noto", "", 10)
        pdf.set_text_color(*INK)
        pdf.cell(LABEL_WIDTH, 6.5, _fit(pdf, item, LABEL_WIDTH))
        pdf.set_font("Noto", "B", 10)
        pdf.cell(VALUE_WIDTH, 6.5, _shown(current), align="R")
        pdf.set_font("Noto", "", 10)
        pdf.set_text_color(*MUTED)
        pdf.cell(VALUE_WIDTH, 6.5, _shown(previous), align="R", new_x="LMARGIN", new_y="NEXT")

    pdf.ln(8)
    pdf.set_font("Noto", "", 8.5)
    pdf.set_text_color(*MUTED)
    pdf.multi_cell(
        0,
        4.6,
        align="L",
        text="Counts and days only: no complainant or crew names. Received is counted by the day a case was forwarded "
        "to the area; the other figures by the day they happened. Days are in Sri Lanka time.",
    )
    return bytes(pdf.output())
