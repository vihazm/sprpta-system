"""Draws the administrator's statistics as an A4 PDF: the SPRPTA header, the filters, the summary figures, then each
breakdown as a table. It holds the same figures as the CSV export, counts and days only, with the look
of the other SPRPTA documents (pdf_design), so Sinhala and Tamil names print correctly."""

from datetime import datetime

from fpdf import FPDF

from app.core.enums import ComplaintStatus
from app.schemas.statistics import CountRow, Stage, StatisticsFilters, StatisticsOut
from app.services.complaint_view_service import STATUS_NAMES
from app.services.pdf_design import CRIMSON, INK, MUTED, ROW_HEIGHT, TINT, Document, fact_grid, heading, style, table, title

BAR_TRACK = (236, 228, 231)
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _rows_kept(rows: int) -> float:
    """The room a section needs with its table, or at least its first rows."""
    return ROW_HEIGHT * (min(rows, 14) + 1)


def _share(part: int, whole: int) -> str:
    return f"{round(100 * part / whole)}%" if whole else "–"


def _breakdown(pdf: FPDF, section: str, note: str, column: str, rows: list[CountRow], total: int, label=str) -> None:
    """One count table with each row's share of the total, drawn as a figure and a bar."""
    heading(pdf, section, note, keep=_rows_kept(len(rows)))
    if not rows:
        style(pdf, 9, MUTED)
        pdf.cell(0, 6, "Nothing to count.", new_x="LMARGIN", new_y="NEXT")
        return
    widest = max([1, *(r.count for r in rows)])
    widths = [70, 28, 20, 56]
    with table(pdf, [column, "Complaints", "Share", ""], widths, ["L", "R", "R", "L"]) as grid:
        for row in rows:
            cells = grid.row()
            cells.cell(label(row.key))
            cells.cell(f"{row.count:,}")
            cells.cell(_share(row.count, total))
            cells.cell(img=_bar(row.count / widest), img_fill_width=True)


def _bar(fraction: float):
    """A small horizontal bar as an image, so it sits inside its table cell."""
    from PIL import Image, ImageDraw

    width, height = 600, 84  # the empty top puts the bar level with the row's text
    image = Image.new("RGB", (width, height), (255, 255, 255))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 32, width - 1, 52), radius=10, fill=BAR_TRACK)
    if fraction > 0:
        draw.rounded_rectangle((0, 32, max(20, int(width * fraction)), 52), radius=10, fill=CRIMSON)
    return image


def _summary(pdf: FPDF, stats: StatisticsOut) -> None:
    counts = {row.key: row.count for row in stats.by_status}
    closed, rejected = counts.get(ComplaintStatus.CLOSED.value, 0), counts.get(ComplaintStatus.REJECTED.value, 0)
    tiles = [
        ("Registered", stats.total),
        ("Open", stats.total - closed - rejected),
        ("Closed", closed),
        ("Rejected", rejected),
        ("Overdue now", stats.overdue.total),
    ]
    gap = 3
    width = (pdf.epw - gap * (len(tiles) - 1)) / len(tiles)
    pdf.ln(5)
    top = pdf.get_y()
    for index, (label, value) in enumerate(tiles):
        x = pdf.l_margin + index * (width + gap)
        pdf.set_fill_color(*TINT)
        pdf.rect(x, top, width, 21, style="F", round_corners=True, corner_radius=2.5)
        pdf.set_xy(x, top + 2.5)
        style(pdf, 17, CRIMSON if label == "Overdue now" and value else INK, bold=True)
        pdf.cell(width, 10, f"{value:,}", align="C")
        pdf.set_xy(x, top + 13)
        style(pdf, 8, MUTED)
        pdf.cell(width, 5, label, align="C")
    pdf.set_xy(pdf.l_margin, top + 24)
    overdue = stats.overdue
    style(pdf, 9, CRIMSON if overdue.total else MUTED)
    note = (
        f"Overdue now: {overdue.awaiting_decision:,} past decide-by and {overdue.awaiting_close:,} past close-by."
        if overdue.total
        else "No open case is past its time target."
    )
    pdf.cell(0, 5, note, new_x="LMARGIN", new_y="NEXT")


def _stage_cells(stage: Stage) -> list[str]:
    return [
        "–" if stage.target_days is None else str(stage.target_days),
        f"{stage.finished:,}",
        f"{stage.on_time:,}",
        _share(stage.on_time, stage.finished),
        "–" if stage.average_days is None else f"{stage.average_days:g}",
    ]


def _month(key: str) -> str:
    return f"{MONTHS[int(key[5:]) - 1]} {key[:4]}"


def _described(stats: StatisticsOut, f: StatisticsFilters, generated: str) -> list[tuple[str, str]]:
    def named(options, chosen: int | None, everything: str) -> str:
        return next((o.name for o in options if o.id == chosen), everything)

    day = lambda value: f"{value:%d %b %Y}"  # noqa: E731
    if f.date_from or f.date_to:
        period = f"{day(f.date_from) if f.date_from else 'The start'} to {day(f.date_to) if f.date_to else 'today'}"
    else:
        period = "All time"
    o = stats.options
    return [
        ("Period", period),
        ("Area", named(o.areas, f.area_id, "All areas")),
        ("Category", named(o.categories, f.category_id, "All categories")),
        ("Severity", named(o.severities, f.severity_id, "All severities")),
        ("Medium", named(o.mediums, f.medium_id, "All mediums")),
        ("Generated", generated),
    ]


def render(stats: StatisticsOut, filters: StatisticsFilters, now: datetime) -> bytes:
    generated = f"{now:%d %b %Y, %H:%M}"
    pdf = Document(
        "SPRPTA complaint statistics report", "Complaint statistics report",
        f"Generated {generated}  ·  Counts only, no personal data",
    )
    title(pdf, "Complaint statistics report")
    fact_grid(pdf, _described(stats, filters, generated))
    _summary(pdf, stats)
    total = stats.total
    status = lambda key: STATUS_NAMES[ComplaintStatus(key)]  # noqa: E731
    _breakdown(pdf, "By status", "Where the complaints are now", "Status", stats.by_status, total, status)
    _breakdown(pdf, "By month", "Month of registration", "Month", stats.by_month, total, _month)
    _breakdown(pdf, "By area", "The vehicle's registered area", "Area", stats.by_area, total)
    _breakdown(pdf, "By category", "What the complaints are about", "Category", stats.by_category, total)
    _breakdown(pdf, "By severity", "As set by Level 1", "Severity", stats.by_severity, total)
    _breakdown(pdf, "By medium", "How the complaints arrived", "Medium", stats.by_medium, total)

    heading(pdf, "Teams", "One row per area, for the complaints in the chosen period", keep=_rows_kept(len(stats.teams)))
    with table(
        pdf, ["Team (area)", "Complaints", "Closed", "Overdue now", "Decided", "On time"],
        [49, 27, 20, 28, 22, 28], ["L", "R", "R", "R", "R", "R"],
    ) as grid:
        for t in stats.teams:
            grid.row([
                t.area, f"{t.total:,}", f"{t.closed:,}", f"{t.overdue:,}", f"{t.decided:,}",
                f"{t.decided_on_time:,} ({_share(t.decided_on_time, t.decided)})" if t.decided else "–",
            ])

    stages = (("Forward by", "forward"), ("Decide by", "decide"), ("Close by", "close"))
    for index, (name, attribute) in enumerate(stages):
        note = "Calendar days from registration, without the time a complaint spent Incomplete"
        heading(pdf, f"Time target: {name.lower()}", note if index == 0 else "Calendar days from registration",
                keep=_rows_kept(len(stats.time_targets)))
        with table(
            pdf, ["Severity", "Target days", "Finished", "On time", "On time %", "Average days"],
            [49, 27, 24, 22, 24, 28], ["L", "R", "R", "R", "R", "R"],
        ) as grid:
            for row in stats.time_targets:
                grid.row([row.severity, *_stage_cells(getattr(row, attribute))])
    return bytes(pdf.output())
