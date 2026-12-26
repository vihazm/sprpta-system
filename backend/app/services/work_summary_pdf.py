"""Draws a ground staff member's work of one month: the figures, the kinds of action, every case, and room to sign.

It has the look of the other SPRPTA documents (pdf_design). Nothing in it is about the complainants.
"""

from collections import Counter
from datetime import datetime

from fpdf import FPDF

from app.core.timezone import LOCAL
from app.schemas.is_cases import WorkRow
from app.services.pdf_design import MUTED, RULE, Document, fact_grid, figure_tiles, heading, style, table, title

SIGNATURE_ROOM = 26


def _day(moment: datetime) -> str:
    return f"{moment.astimezone(LOCAL):%d %b %Y}"


def _days_taken(row: WorkRow) -> int:
    """Calendar days from the solution document to the work."""
    return max(0, (row.carried_out_on.astimezone(LOCAL).date() - row.decided_on.astimezone(LOCAL).date()).days)


def _signatures(pdf: FPDF) -> None:
    if pdf.get_y() + SIGNATURE_ROOM > pdf.page_break_trigger:
        pdf.add_page()
    line = pdf.get_y() + 18
    width = pdf.epw / 2 - 8
    pdf.set_draw_color(*RULE)
    pdf.set_line_width(0.3)
    for x, label in ((pdf.l_margin, "Ground staff, signature and date"), (pdf.l_margin + pdf.epw / 2 + 8, "Supervisor, signature and date")):
        pdf.line(x, line, x + width, line)
        pdf.set_xy(x, line + 1.5)
        style(pdf, 8, MUTED)
        pdf.cell(width, 5, label)


def render(name: str, month: datetime, rows: list[WorkRow], now: datetime) -> bytes:
    generated = f"{now:%d %b %Y, %H:%M}"
    pdf = Document(f"Work summary {month:%B %Y}", f"Work summary, {month:%B %Y}", f"Generated {generated}")
    title(pdf, "Work summary")
    fact_grid(pdf, [("Name", name), ("Month", f"{month:%B %Y}"), ("Role", "Implementing staff"), ("Generated", generated)])

    approved = sum(row.approved_on is not None for row in rows)
    average = sum(map(_days_taken, rows)) / len(rows)
    figure_tiles(pdf, [
        ("Cases handled", f"{len(rows):,}"),
        ("Approved", f"{approved:,}"),
        ("Awaiting approval", f"{len(rows) - approved:,}"),
        ("With proof", f"{sum(row.proof_files > 0 for row in rows):,}"),
        ("Average days taken", f"{average:.1f}".removesuffix(".0")),
    ])
    style(pdf, 9, MUTED)
    pdf.cell(0, 5, "Days taken are counted from the solution document to the day of the work.", new_x="LMARGIN", new_y="NEXT")

    heading(pdf, "By action", keep=6)
    style(pdf, 10)
    actions = Counter(row.action for row in rows).most_common()
    pdf.multi_cell(0, 6, "  ·  ".join(f"{action} {count:,}" for action, count in actions), align="L", new_x="LMARGIN", new_y="NEXT")

    heading(pdf, "Cases", "In the order they were carried out")
    with table(
        pdf, ["Carried out", "Case ID", "Action", "Vehicle", "Area", "Approved"], [26, 42, 25, 27, 27, 27], ["L"] * 6
    ) as grid:
        for row in rows:
            grid.row([
                _day(row.carried_out_on), row.reference_number, row.action, row.vehicle or "–", row.area or "–",
                _day(row.approved_on) if row.approved_on else "Waiting",
            ])
    _signatures(pdf)
    return bytes(pdf.output())
