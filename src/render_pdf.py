"""Stage 5: story.json -> story.pdf. A4, exactly 2 pages. Layout: references/pdf_layout.md.

Draws from story.json only. If a page overflows, it fails loudly; text is never
shrunk below 10 pt body / 8 pt small.
"""

from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Flowable, Frame, Paragraph, Spacer, Table, TableStyle

from .schemas import Story

NAVY = colors.HexColor("#14213d")
TEAL = colors.HexColor("#1f8a8a")
GREY = colors.HexColor("#3b4a60")
LIGHT = colors.HexColor("#7b879a")
RULE = colors.HexColor("#cfd8e3")
BEFORE_BG = colors.HexColor("#fbf1ee")
BEFORE_FG = colors.HexColor("#a0472f")
AFTER_BG = colors.HexColor("#eaf6f5")
PLAN_FG = colors.HexColor("#9a5a0a")
RED = colors.HexColor("#b3261e")

MARGIN_X, MARGIN_TOP, MARGIN_BOTTOM = 40, 40, 52
BODY, SMALL = 10, 8.5  # pt minimums: 10 body, 8 small

FONT_CANDIDATES = [
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
     "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
    ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf"),
    ("/System/Library/Fonts/Supplemental/Arial.ttf",
     "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
]


class RenderOverflow(RuntimeError):
    """A page does not fit. Shorten the story; never shrink the text."""


def _fonts() -> tuple[str, str]:
    if "Story" in pdfmetrics.getRegisteredFontNames():
        return "Story", "Story-Bold"
    for regular, bold in FONT_CANDIDATES:
        if Path(regular).exists() and Path(bold).exists():
            pdfmetrics.registerFont(TTFont("Story", regular))
            pdfmetrics.registerFont(TTFont("Story-Bold", bold))
            registerFontFamily("Story", normal="Story", bold="Story-Bold",
                               italic="Story", boldItalic="Story-Bold")
            return "Story", "Story-Bold"
    return "Helvetica", "Helvetica-Bold"


def _styles() -> dict[str, ParagraphStyle]:
    reg, bold = _fonts()

    def st(name: str, size: float, font: str = reg, color=NAVY, lead: float = 1.25,
           **kw) -> ParagraphStyle:
        return ParagraphStyle(name, fontName=font, fontSize=size, leading=size * lead,
                              textColor=color, alignment=TA_LEFT, **kw)

    return {
        "label": st("label", SMALL, bold, TEAL),
        "flag": st("flag", SMALL + 0.5, bold, RED),
        "h1": st("h1", 24, bold, NAVY, 1.12, spaceBefore=3, spaceAfter=5),
        "sub": st("sub", 11.5, reg, GREY, 1.3, spaceAfter=10),
        "stat_v": st("stat_v", 18, bold, NAVY, 1.1),
        "stat_l": st("stat_l", 9.5, reg, GREY, 1.25),
        "h2": st("h2", SMALL + 0.5, bold, TEAL, spaceBefore=12, spaceAfter=4),
        "body": st("body", BODY),
        "body_b": st("body_b", BODY, bold),
        "th_b": st("th_b", SMALL, bold, BEFORE_FG),
        "th_a": st("th_a", SMALL, bold, TEAL),
        "when": st("when", 9, bold, TEAL),
        "tl": st("tl", 9.5, reg, NAVY, 1.25),
        "research": st("research", 9, reg, GREY, 1.35),
        "agent": st("agent", 14, bold, NAVY, 1.2),
        "status_s": st("status_s", SMALL, bold, TEAL),
        "status_p": st("status_p", SMALL, bold, PLAN_FG),
        "lab_b": st("lab_b", SMALL, bold, BEFORE_FG, spaceBefore=5),
        "lab_a": st("lab_a", SMALL, bold, TEAL, spaceBefore=5),
        "closing": st("closing", 13, bold, NAVY, 1.3, spaceBefore=12),
    }


class _Collector:
    """Paragraph factory that records every string it draws (for check 11)."""

    def __init__(self) -> None:
        self.text: list[str] = []

    def p(self, text: str, style: ParagraphStyle, markup: str | None = None) -> Paragraph:
        self.text.append(text)
        return Paragraph(markup if markup is not None else escape(text), style)


def _page1(s: Story, S: dict, c: _Collector, width: float) -> list[Flowable]:
    out: list[Flowable] = []
    if s.research_missing:
        out.append(c.p("RESEARCH MISSING", S["flag"]))
    out.append(c.p(f"CUSTOMER STORY · {s.customer} {s.region}".strip().upper(), S["label"]))
    out.append(c.p(s.headline, S["h1"]))
    out.append(c.p(s.subhead, S["sub"]))

    cells = [[c.p(x.value, S["stat_v"]), Spacer(1, 3), c.p(x.label, S["stat_l"])]
             for x in s.stat_strip]
    stats = Table([cells], colWidths=[width / max(len(cells), 1)] * len(cells))
    stats.setStyle(TableStyle([
        ("LINEABOVE", (0, 0), (-1, 0), 2, TEAL), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
    ]))
    out.append(stats)

    out.append(Paragraph("BEFORE AND AFTER", S["h2"]))
    rows = [["", Paragraph("BEFORE", S["th_b"]), Paragraph("AFTER", S["th_a"])]]
    for r in s.before_after:
        rows.append([c.p(r.row, S["body_b"]), c.p(r.before, S["body"]) if r.before else "",
                     c.p(r.after, S["body"])])
    ba = Table(rows, colWidths=[width * 0.17, width * 0.39, width * 0.44])
    shaded = [("BACKGROUND", (1, i), (1, i), BEFORE_BG)
              for i, r in enumerate(s.before_after, start=1) if r.before]
    ba.setStyle(TableStyle([
        *shaded,
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("BACKGROUND", (2, 1), (2, -1), AFTER_BG),
        ("LINEABOVE", (0, 1), (-1, -1), 0.5, RULE),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    out.append(ba)

    out.append(Paragraph("HOW FAST", S["h2"]))
    steps = [[c.p(t.when, S["when"]), Spacer(1, 2), c.p(t.what, S["tl"])] for t in s.timeline]
    tl = Table([steps], colWidths=[width / max(len(steps), 1)] * len(steps))
    tl.setStyle(TableStyle([
        ("LINEABOVE", (0, 0), (-1, 0), 2, RULE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
    ]))
    out.append(tl)

    if s.research:
        facts = " ".join(r.fact for r in s.research)
        out.append(Spacer(1, 14))
        out.append(c.p(f"About {s.customer}. {facts}", S["research"],
                       f"<b>About {escape(s.customer)}.</b> {escape(facts)}"))
    return out


def _page2(s: Story, S: dict, c: _Collector, width: float) -> list[Flowable]:
    out: list[Flowable] = []
    if s.agents:
        out.append(Paragraph("AGENTS ON TOP OF THE CMMS", S["label"]))
        out.append(Spacer(1, 6))
    for a in s.agents:
        badge = f"{a.status} {a.status_date}".strip().upper()
        style = S["status_p"] if a.status == "PLANNED" else S["status_s"]
        c.text += [a.name, badge]
        hex_color = style.textColor.hexval()[2:]
        parts: list[Flowable] = [Paragraph(
            f"{escape(a.name)}&nbsp;&nbsp;<font size='{SMALL}' color='#{hex_color}'>"
            f"{escape(badge)}</font>", S["agent"])]
        for lab, text, ls in (("BEFORE", a.before, "lab_b"), ("AFTER", a.after, "lab_a"),
                              ("SCALE", a.scale, "lab_a")):
            if text:
                parts += [Paragraph(lab, S[ls]), c.p(text, S["body"])]
        card = Table([[parts]], colWidths=[width])
        card.setStyle(TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.6, RULE), ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10), ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ]))
        out += [card, Spacer(1, 10)]
    if s.rollout:
        out += [Paragraph("ROLLOUT", S["h2"]), c.p(s.rollout, S["body"])]
    if s.closing_line:
        out.append(c.p(s.closing_line, S["closing"]))
    return out


def _footer(cv: Canvas, s: Story, page: int, font: str) -> None:
    w, _ = A4
    y = 26
    cv.setFont(font, SMALL)
    cv.setFillColor(LIGHT)
    cv.drawString(MARGIN_X, y, f"Facilio · {s.customer} customer story")
    right = f"{s.footer_note}   {page}".strip()
    cv.drawRightString(w - MARGIN_X, y, right)


def render(story: Story, path: Path) -> str:
    """Write the PDF. Returns every string drawn, for the PDF/web parity check."""
    S = _styles()
    c = _Collector()
    w, h = A4
    width = w - 2 * MARGIN_X
    cv = Canvas(str(path), pagesize=A4)
    cv.setTitle(f"{story.customer} customer story")
    cv.setAuthor("Facilio")
    for n, flows in enumerate((_page1(story, S, c, width), _page2(story, S, c, width)), 1):
        frame = Frame(MARGIN_X, MARGIN_BOTTOM, width, h - MARGIN_TOP - MARGIN_BOTTOM,
                      leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
        frame.addFromList(flows, cv)
        if flows:
            raise RenderOverflow(
                f"Page {n} overflows A4 by {len(flows)} block(s). Shorten the story "
                "(fewer or shorter rows); text is never shrunk below the minimum."
            )
        _footer(cv, story, n, S["body"].fontName)
        c.text.append(f"Facilio · {story.customer} customer story {story.footer_note}")
        cv.showPage()
    cv.save()
    return "\n".join(c.text)
