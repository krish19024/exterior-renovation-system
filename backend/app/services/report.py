"""PDF report. Every number comes from the saved estimate; nothing is recalculated here."""

import io
import re
import threading
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    CondPageBreak,
    Frame,
    Image,
    KeepTogether,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from app.config import APP_DIR

_fonts = APP_DIR / "assets" / "fonts"


class _PlainFont(TTFont):
    """Takes part in shaped paragraphs but is itself left alone.

    Shaping would join "ff" and "fi" into one character, and a copied project ID would no longer match.
    ReportLab leaves a word unshaped when its font raises AttributeError here.
    """

    def hbFont(self, *_):
        raise AttributeError("not shaped")


pdfmetrics.registerFont(_PlainFont("Noto", _fonts / "NotoSans-Regular.ttf"))
pdfmetrics.registerFont(_PlainFont("Noto-Bold", _fonts / "NotoSans-Bold.ttf"))
pdfmetrics.registerFontFamily("Noto", normal="Noto", bold="Noto-Bold", italic="Noto", boldItalic="Noto-Bold")
_SCRIPTS = {"NotoDevanagari": "[\u0900-\u097f]", "NotoGujarati": "[\u0a80-\u0aff]"}
for _name in _SCRIPTS:
    _file = _name.replace("Noto", "NotoSans")
    pdfmetrics.registerFont(TTFont(_name, _fonts / f"{_file}-Regular.ttf"))
    pdfmetrics.registerFont(TTFont(f"{_name}-Bold", _fonts / f"{_file}-Bold.ttf"))
    pdfmetrics.registerFontFamily(_name, _name, f"{_name}-Bold", _name, f"{_name}-Bold")

_building = threading.Lock()  # shaping adds letters to the shared fonts, so build one report at a time

INK, MUTED, LINE = colors.HexColor("#16211f"), colors.HexColor("#5b6865"), colors.HexColor("#d5dcda")
BRAND, SOFT, SUN = colors.HexColor("#0e5a50"), colors.HexColor("#eef3f1"), colors.HexColor("#f2b233")
WIDTH = A4[0] - 36 * mm


def _style(name, size, lead, **kw):
    return ParagraphStyle(
        name,
        fontName=kw.pop("font", "Noto"),
        fontSize=size,
        leading=lead,
        textColor=kw.pop("color", INK),
        shaping=1,  # joins Hindi and Gujarati letters correctly
        **kw,
    )


TITLE = _style("title", 24, 30, font="Noto-Bold")
H1 = _style("h1", 16, 21, font="Noto-Bold", spaceAfter=6)
H2 = _style("h2", 11, 15, font="Noto-Bold", spaceBefore=10, spaceAfter=4)
BODY = _style("body", 9.5, 14)
SMALL = _style("small", 8, 11, color=MUTED)
CELL = _style("cell", 8, 10.5)
CELL_R = _style("cellr", 8, 10.5, alignment=TA_RIGHT)
HEAD = _style("head", 7.5, 10, font="Noto-Bold", color=MUTED)
HEAD_R = _style("headr", 7.5, 10, font="Noto-Bold", color=MUTED, alignment=TA_RIGHT)


def _word(word: str, bold: bool) -> str:
    """A word is shaped with one font, so the whole word is set in it, punctuation included."""
    for font, letters in _SCRIPTS.items():
        if re.search(letters, word):
            return f'<font name="{font}{"-Bold" if bold else ""}">{escape(word)}</font>'
    return escape(word)


def _text(value: str, bold: bool = False) -> str:
    """Escaped text, with Hindi and Gujarati words set in a font that has their letters."""
    return "".join(w if w.isspace() else _word(w, bold) for w in re.split(r"(\s+)", value))


def inr(value: float) -> str:
    """Indian digit grouping: 1234567.5 -> ₹12,34,567.50 (paise only when present)."""
    whole, paise = f"{abs(value):.2f}".split(".")
    head, tail = whole[:-3], whole[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    text = ",".join([*groups, tail]) + (f".{paise}" if paise != "00" else "")
    return f"{'-' if value < 0 else ''}₹{text}"


def num(v: float) -> str:
    return f"{v:,.2f}".rstrip("0").rstrip(".")


def _image(path: Path, width: float, max_height: float) -> Image:
    with PILImage.open(path) as im:
        im = im.convert("RGB")
        im.thumbnail((1400, 1400))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=85)
        k = min(width / im.width, max_height / im.height)
        size = im.width * k, im.height * k
    buf.seek(0)
    return Image(buf, *size)


class Lines(str):
    """Cell text whose second line is shown small and muted."""


def _cell(value, style, bold: bool) -> Paragraph:
    text = _text(str(value), bold)
    if isinstance(value, Lines):
        first, _, rest = text.partition("\n")
        text = f'{first}<br/><font size="7" color="#5b6865">{rest}</font>'
    return Paragraph(f"<b>{text}</b>" if bold else text, style)


def _table(head: list[str], rows: list[list[str]], widths: list[float], right: set[int], total: bool = False) -> Table:
    data = [[Paragraph(_text(h), HEAD_R if i in right else HEAD) for i, h in enumerate(head)]]
    for n, row in enumerate(rows):
        bold = total and n == len(rows) - 1
        data.append([_cell(c, CELL_R if i in right else CELL, bold) for i, c in enumerate(row)])
    scale = WIDTH / sum(widths)
    t = Table(data, [w * scale for w in widths], repeatRows=1)
    style = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.9, INK),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]
    if total:
        style.append(("BACKGROUND", (0, -1), (-1, -1), SOFT))
    t.setStyle(TableStyle(style))
    return t


def _facts(pairs: list[tuple[str, str]]) -> Table:
    t = Table([[Paragraph(_text(k), SMALL), Paragraph(_text(v), BODY)] for k, v in pairs], [38 * mm, WIDTH - 38 * mm])
    t.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 1),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
            ]
        )
    )
    return t


def _bullets(items: list[str]) -> list:
    style = _style("bul", 9.5, 14, leftIndent=10, bulletIndent=0, spaceAfter=3)
    return [Paragraph(_text(i), style, bulletText="•") for i in items]


def build_report(*, app_name: str, project, design, estimate: dict, original: Path, redesigned: Path) -> bytes:
    m = estimate["measurements"]
    s, lines = m["summary"], estimate["lines"]
    now = datetime.now()

    def frame(c, doc):
        c.saveState()
        c.setFillColor(BRAND)
        c.rect(0, A4[1] - 5 * mm, A4[0], 5 * mm, stroke=0, fill=1)
        c.setFillColor(SUN)
        c.rect(0, A4[1] - 5 * mm, 18 * mm, 5 * mm, stroke=0, fill=1)
        c.setFont("Noto", 7.5)
        c.setFillColor(MUTED)
        c.drawString(18 * mm, 10 * mm, f"{app_name}. Advisory estimate, not a quotation.")
        c.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
        c.restoreState()

    story: list = [
        Paragraph("Exterior renovation report", TITLE),
        Spacer(1, 3 * mm),
        Paragraph(_text(project.name, bold=True), _style("sub", 14, 19, color=BRAND, font="Noto-Bold")),
        Spacer(1, 5 * mm),
        _facts(
            [
                ("Prepared with", app_name),
                ("Report date", f"{now:%d %B %Y, %H:%M}"),
                ("Project ID", project.id),
                ("Design", f"{design.name} (version {design.version})"),
                ("Estimated total", inr(estimate["grand_total"])),
            ]
        ),
        Spacer(1, 5 * mm),
        Paragraph("Original house", H2),
        _image(original, WIDTH, 125 * mm),
    ]
    if project.notes:
        story += [Paragraph("Notes", H2), Paragraph(_text(project.notes).replace("\n", "<br/>"), BODY)]

    ai = design.shown == "ai" and design.ai_path
    pair = Table(
        [
            [_image(original, WIDTH / 2 - 2 * mm, 62 * mm), _image(redesigned, WIDTH / 2 - 2 * mm, 62 * mm)],
            [Paragraph("Before", SMALL), Paragraph("After", SMALL)],
        ],
        [WIDTH / 2] * 2,
    )
    pair.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    story += [
        PageBreak(),
        Paragraph(f"Redesigned preview: {_text(design.name, bold=True)}", H1),
        _image(redesigned, WIDTH, 98 * mm),
        Paragraph(
            "Conceptual preview. "
            + (
                "AI-generated inside the selected regions; the rest is the original photo."
                if ai
                else "Materials are overlaid on the original photo."
            ),
            SMALL,
        ),
        Paragraph("Before and after", H2),
        pair,
        CondPageBreak(35 * mm),
        Paragraph("Selected materials", H2),
        _table(
            ["Section", "Material", "Category", "Colour"],
            [[f"{x['region_code']}  {x['region_name']}", x["material_name"], x["category"], x["color"]] for x in lines],
            [34, 40, 26, 14],
            set(),
        ),
        CondPageBreak(120 * mm),
        Spacer(1, 6 * mm),
        Paragraph("Areas and quantities", H1),
    ]
    totals = [
        ("Main walls", "wall_area"),
        ("Balconies", "balcony_area"),
        ("Pillars", "pillar_area"),
        ("Parapets", "parapet_area"),
        ("Gate areas", "gate_area"),
        ("Roof edges", "roof_edge_area"),
    ]
    rows = [[k, f"{num(s[f])} sq ft"] for k, f in totals if s[f] or f in ("wall_area", "balcony_area", "pillar_area")]
    rows += [
        ["Railing length", f"{num(s['railing_length'])} running ft"],
        ["Cladding (stone, tiles, panels)", f"{num(estimate['cladding_area'])} sq ft"],
    ]
    story += [
        _table(["Surface", "Net size"], rows, [60, 40], {1}),
        Spacer(1, 2 * mm),
        Paragraph(f"Photo scale: {_text(m['scale']['note'])}. {_text(m['scale']['method_label'])}.", SMALL),
        CondPageBreak(35 * mm),
        Paragraph("Measurements by section", H2),
        _table(
            ["Section", "W x H (ft)", "Gross", "Openings", "Overlaps", "Net", "How measured"],
            [
                [
                    f"{r['code']}  {r['name']}",
                    f"{num(r['width_ft'])} x {num(r['height_ft'])}",
                    num(r["gross_area"]),
                    num(r["openings_area"]) if r["openings_area"] else "-",
                    num(r["overlap_area"]) if r["overlap_area"] else "-",
                    f"{num(r['length_ft'])} rft" if r["type"] == "railing" else num(r["net_area"]),
                    r["method_label"].removesuffix(" estimate"),
                ]
                for r in m["regions"]
            ],
            [36, 24, 15, 16, 16, 18, 32],
            {2, 3, 4, 5},
        ),
        Paragraph("Areas in sq ft; rft is running feet. Net = gross - openings - overlaps + side faces.", SMALL),
        CondPageBreak(35 * mm),
        Paragraph("Material quantities", H2),
        _table(
            ["Section", "Material", "Base", "Wastage", "Required"],
            [
                [
                    x["region_name"],
                    Lines(f"{x['material_name']}\n{x['quantity']['formula']}"),
                    num(x["quantity"]["base"]),
                    f"{num(x['quantity']['wastage'])} ({num(x['wastage_pct'])}%)",
                    f"{num(x['quantity']['final'])} {x['quantity']['unit']}",
                ]
                for x in lines
            ],
            [28, 64, 14, 22, 24],
            {2, 3, 4},
        ),
        CondPageBreak(110 * mm),
        Spacer(1, 6 * mm),
        Paragraph("Cost estimate", H1),
        _table(
            ["Section and material", "Size", "Quantity", "Material rate", "Material", "Labour rate", "Labour", "Total"],
            [
                [
                    Lines(f"{x['region_name']}\n{x['material_name']}"),
                    f"{num(x['measure'])} {x['measure_unit']}",
                    f"{num(x['quantity']['final'])} {x['quantity']['unit']}",
                    f"{inr(x['material_rate'])} / {x['rate_unit']}",
                    inr(x["material_cost"]),
                    f"{inr(x['labour_rate'])} / {x['measure_unit']}",
                    inr(x["labour_cost"]),
                    inr(x["total_cost"]),
                ]
                for x in lines
            ],
            [40, 19, 19, 21, 21, 20, 20, 22],
            {1, 2, 3, 4, 5, 6, 7},
        ),
        KeepTogether(
            [
                Paragraph("Totals by category", H2),
                _table(
                    ["Category", "Material", "Labour", "Total"],
                    [
                        [c["category"], inr(c["material_cost"]), inr(c["labour_cost"]), inr(c["total_cost"])]
                        for c in estimate["categories"]
                    ]
                    + [
                        [
                            "Grand total",
                            inr(estimate["material_cost"]),
                            inr(estimate["labour_cost"]),
                            inr(estimate["grand_total"]),
                        ]
                    ],
                    [40, 20, 20, 20],
                    {1, 2, 3},
                    total=True,
                ),
            ]
        ),
        CondPageBreak(35 * mm),
        Paragraph("Rate assumptions", H2),
        *_bullets(
            [
                "Rates are configurable sample rates, plus any changes you made. They are not verified market quotes.",
                "Material cost = required quantity x material rate. Tiles are charged for whole tiles, per sq ft.",
                "Labour cost = net area (or railing length) x labour rate. Wastage does not add labour.",
                "Scaffolding, surface repair, demolition, transport and taxes are not included.",
            ]
        ),
        CondPageBreak(120 * mm),
        Spacer(1, 6 * mm),
        Paragraph("Assumptions and limitations", H1),
        Paragraph("Read this page before discussing prices with a contractor.", BODY),
        Paragraph("Measurements", H2),
        *_bullets(
            [
                "All measurements are approximate. They come from a photograph, not a site survey.",
                f"Scale used: {m['scale']['note']}.",
                "Reference dimensions may have been assumed. Rows marked Assumption-based carry the most uncertainty.",
                "Surfaces at a different depth or angle from the reference can be over- or under-measured.",
                "Only the visible face is counted. Sides and the back of the house are not.",
                "Pillars use the exposed perimeter; depth and exposed sides are assumed unless entered.",
            ]
        ),
        Paragraph("Preview images", H2),
        *_bullets(
            [
                "The redesigned image is a conceptual preview, not a construction drawing.",
                "Real colour, texture scale and joint layout will differ. Ask for physical samples.",
            ]
        ),
        Paragraph("Costs", H2),
        *_bullets(
            [
                "This report is advisory. It is not a construction quotation or a structural engineering document.",
                "Heavy cladding and new railings should be checked by a qualified professional before work starts.",
                "Have a contractor confirm measurements on site before ordering material.",
            ]
        ),
    ]
    if estimate["regions_without_material"]:
        story += [
            Paragraph("Not included in this estimate", H2),
            *_bullets([f"{n}: no material chosen." for n in estimate["regions_without_material"]]),
        ]

    buf = io.BytesIO()
    doc = BaseDocTemplate(buf, pagesize=A4, title=f"{project.name}: exterior renovation report", author=app_name)
    # No inner padding, so text lines up with the full-width tables
    body = Frame(18 * mm, 18 * mm, WIDTH, A4[1] - 34 * mm, 0, 0, 0, 0)
    doc.addPageTemplates(PageTemplate("page", [body], onPage=frame))
    with _building:
        doc.build(story)
    return buf.getvalue()
