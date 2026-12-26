"""The shared look of every PDF the system makes: the SPRPTA header, headings, fact lists, tables and page footer.

Text can be English, Sinhala or Tamil, so the pages use Noto Sans with the Sinhala and Tamil faces as fallbacks, and
HarfBuzz shapes the letters so they join the way they should. The fonts and the logo are in app/assets.
"""

from contextlib import contextmanager
from pathlib import Path

from fpdf import FPDF
from fpdf.fonts import FontFace

ASSETS = Path(__file__).resolve().parents[1] / "assets"
CRIMSON = (168, 16, 47)
INK = (22, 24, 29)
MUTED = (107, 114, 128)
TINT = (247, 244, 245)
RULE = (228, 221, 224)
MARGIN = 18
ROW_HEIGHT = 7.2
LABEL_WIDTH = 30  # of a fact's label, in millimetres


class Document(FPDF):
    """An A4 page set up with the fonts, margins, a running header from page two and a footer with page numbers."""

    def __init__(self, title: str, running_title: str, footer_note: str = "") -> None:
        super().__init__(format="A4")
        self.running_title = running_title
        self.footer_note = footer_note
        self.set_title(title)
        self.set_author("SPRPTA")
        self.set_margins(MARGIN, 15, MARGIN)
        self.set_auto_page_break(True, margin=20)
        for family, file in (("Noto", "NotoSans"), ("NotoSinhala", "NotoSansSinhala"), ("NotoTamil", "NotoSansTamil")):
            self.add_font(family, "", ASSETS / "fonts" / f"{file}-Regular.ttf")
            self.add_font(family, "B", ASSETS / "fonts" / f"{file}-Bold.ttf")
        self.set_fallback_fonts(["NotoSinhala", "NotoTamil"])
        self.set_text_shaping(True)
        self.add_page()

    def header(self) -> None:
        if self.page_no() == 1:
            return
        style(self, 8, MUTED)
        self.cell(0, 5, f"SPRPTA  ·  {self.running_title}", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*RULE)
        self.set_line_width(0.3)
        self.line(self.l_margin, self.get_y() + 1, self.w - self.r_margin, self.get_y() + 1)
        self.ln(5)

    def footer(self) -> None:
        self.set_y(-13)
        style(self, 7.5, MUTED)
        self.cell(self.epw * 0.75, 5, self.footer_note)
        self.cell(self.epw * 0.25, 5, f"Page {self.page_no()} of {{nb}}", align="R")


def style(pdf: FPDF, size: float, color=INK, bold: bool = False) -> None:
    pdf.set_font("Noto", "B" if bold else "", size)
    pdf.set_text_color(*color)


def title(pdf: FPDF, text: str) -> None:
    """The top of the first page: logo, the authority's name, the document's title and a crimson rule."""
    pdf.image(str(ASSETS / "images" / "sprpta-logo.png"), x=pdf.l_margin, y=pdf.get_y(), h=13)
    style(pdf, 8, MUTED, bold=True)
    pdf.set_xy(pdf.l_margin, pdf.get_y() + 2)
    pdf.cell(0, 4.5, "SOUTHERN PROVINCIAL ROAD", align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 4.5, "PASSENGER TRANSPORT AUTHORITY", align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(7)
    style(pdf, 21, INK, bold=True)
    pdf.cell(0, 11, text, new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(*CRIMSON)
    pdf.set_line_width(0.8)
    pdf.line(pdf.l_margin, pdf.get_y() + 1.5, pdf.w - pdf.r_margin, pdf.get_y() + 1.5)
    pdf.ln(6)


def fact_grid(pdf: FPDF, facts: list[tuple[str, str]]) -> None:
    """Short label and value pairs in two columns."""
    half = pdf.epw / 2
    for index, (name, value) in enumerate(facts):
        pdf.set_x(pdf.l_margin + half * (index % 2))
        style(pdf, 9, MUTED)
        pdf.cell(LABEL_WIDTH, 6.5, name)
        style(pdf, 9.5, INK, bold=True)
        pdf.cell(half - LABEL_WIDTH, 6.5, value)
        if index % 2 or index == len(facts) - 1:
            pdf.ln(6.5)


def figure_tiles(pdf: FPDF, tiles: list[tuple[str, str]], alert: str = "") -> None:
    """A row of key figures, each on its own tinted tile. The one named by `alert` is printed in crimson."""
    gap = 3
    width = (pdf.epw - gap * (len(tiles) - 1)) / len(tiles)
    pdf.ln(5)
    top = pdf.get_y()
    for index, (label, value) in enumerate(tiles):
        x = pdf.l_margin + index * (width + gap)
        pdf.set_fill_color(*TINT)
        pdf.rect(x, top, width, 21, style="F", round_corners=True, corner_radius=2.5)
        pdf.set_xy(x, top + 2.5)
        style(pdf, 17, CRIMSON if label == alert else INK, bold=True)
        pdf.cell(width, 10, value, align="C")
        pdf.set_xy(x, top + 13)
        style(pdf, 8, MUTED)
        pdf.cell(width, 5, label, align="C")
    pdf.set_xy(pdf.l_margin, top + 24)


def heading(pdf: FPDF, text: str, note: str = "", *, keep: float = 2 * ROW_HEIGHT) -> None:
    """A section title, on a new page unless it and `keep` millimetres of what follows fit on this one."""
    needed = 7 + (13 if note else 8) + keep
    if pdf.get_y() + needed > pdf.page_break_trigger:
        pdf.add_page()
    else:
        pdf.ln(7)
    style(pdf, 12, CRIMSON, bold=True)
    pdf.cell(0, 6.5, text, new_x="LMARGIN", new_y="NEXT")
    if note:
        style(pdf, 8.5, MUTED)
        pdf.cell(0, 5, note, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1.5)


@contextmanager
def table(pdf: FPDF, headings: list[str], widths: list[float], align: list[str]):
    """A table with a tinted heading row (repeated on a new page) and a rule under every row."""
    style(pdf, 9)
    pdf.set_fill_color(255, 255, 255)  # a tinted box drawn earlier must not become the colour of the rows
    pdf.set_draw_color(*RULE)
    pdf.set_line_width(0.2)
    with pdf.table(
        col_widths=widths,
        text_align=align,
        width=pdf.epw,
        line_height=ROW_HEIGHT,
        padding=(0, 2.5),
        borders_layout="HORIZONTAL_LINES",
        headings_style=FontFace(emphasis="BOLD", color=INK, fill_color=TINT),
    ) as rows:
        rows.row(headings)
        yield rows


def tinted_box(pdf: FPDF, top: float, height: float) -> None:
    """A rounded tinted panel across the page, behind what is written next."""
    pdf.set_fill_color(*TINT)
    pdf.rect(pdf.l_margin, top, pdf.epw, height, style="F", round_corners=True, corner_radius=2.5)
