"""Draws the Level 2 area report as an A4 PDF: the SPRPTA header, the area, the period and the date it was made, then
the figures, in the look of the other SPRPTA documents (pdf_design). Counts and days only, never a name or a contact."""

from itertools import groupby
from typing import Any

from app.schemas.l2_reports import AreaReportOut
from app.services.pdf_design import MUTED, ROW_HEIGHT, Document, fact_grid, heading, style, table, title

WIDTHS = [90, 42, 42]


def _shown(value: Any) -> str:
    return "–" if value == "" or value is None else str(value)


def render(data: AreaReportOut, rows: list[tuple[str, str, Any, Any]]) -> bytes:
    pdf = Document(f"Area report {data.area} {data.date_from} to {data.date_to}", "Area report")
    title(pdf, "Area report")
    fact_grid(pdf, [
        ("Area", data.area),
        ("Period", f"{data.date_from:%d %b %Y} to {data.date_to:%d %b %Y}"),
        ("Generated", f"{data.generated_at:%d %B %Y, %H:%M}"),
        ("Compared with", f"{data.previous_from:%d %b %Y} to {data.previous_to:%d %b %Y}"),
    ])

    for section, group in groupby(rows, key=lambda row: row[0]):
        items = list(group)
        heading(pdf, section, keep=ROW_HEIGHT * (min(len(items), 8) + 1))
        with table(pdf, ["", "This period", "Previous period"], WIDTHS, ["L", "R", "R"]) as grid:
            for _, item, current, previous in items:
                grid.row([item, _shown(current), _shown(previous)])

    pdf.ln(8)
    style(pdf, 8.5, MUTED)
    pdf.multi_cell(
        0,
        4.6,
        align="L",
        text="Counts and days only: no complainant or crew names. Received is counted by the day a case was forwarded "
        "to the area; the other figures by the day they happened. Days are in Sri Lanka time.",
    )
    return bytes(pdf.output())
