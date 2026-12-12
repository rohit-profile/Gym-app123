"""ReportLab helpers. DejaVu is bundled because the built-in PDF fonts have no rupee sign."""
import io
from xml.sax.saxutils import escape

from django.conf import settings
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.settings_app.models import GymSettings

from .utils import fmt

_registered = False


def fonts():
    global _registered
    if not _registered:
        base = settings.BASE_DIR / "static" / "fonts"
        for name, filename in {"Sans": "DejaVuSans.ttf", "SansB": "DejaVuSans-Bold.ttf",
                               "Serif": "DejaVuSerif.ttf", "SerifB": "DejaVuSerif-Bold.ttf"}.items():
            pdfmetrics.registerFont(TTFont(name, str(base / filename)))
        pdfmetrics.registerFontFamily("Sans", normal="Sans", bold="SansB", italic="Sans", boldItalic="SansB")
        pdfmetrics.registerFontFamily("Serif", normal="Serif", bold="SerifB", italic="Serif", boldItalic="SerifB")
        _registered = True


def style(name="Sans", size=9, color="#222222", align=0, leading=None):
    fonts()
    return ParagraphStyle(f"{name}{size}{color}{align}", fontName=name, fontSize=size,
                          textColor=colors.HexColor(color), alignment=align, leading=leading or size * 1.4)


def para(text, **kwargs):
    return Paragraph(escape(str(text)).replace("\n", "<br/>"), style(**kwargs))


def image_flow(field, max_w, max_h):
    if not field:
        return None
    try:
        import io

        from PIL import Image as PILImage
        with field.open("rb") as handle:
            raw = handle.read()
        with PILImage.open(io.BytesIO(raw)) as img:
            w, h = img.size
        scale = min(max_w / w, max_h / h)
        return Image(io.BytesIO(raw), width=w * scale, height=h * scale, mask="auto")
    except (OSError, ValueError):
        return None


def report_pdf(title, subtitle, sections):
    fonts()
    gym = GymSettings.load()
    out = io.BytesIO()
    wide = max((len(s["columns"]) for s in sections), default=0) > 6
    size = landscape(A4) if wide else A4
    doc = SimpleDocTemplate(out, pagesize=size, leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=12 * mm, bottomMargin=14 * mm, title=title)
    width = size[0] - 24 * mm
    story = []
    logo = image_flow(gym.logo, 28 * mm, 18 * mm)
    if logo:
        logo.hAlign = "LEFT"
        story.append(logo)
    story.append(para(gym.title, name="SerifB", size=16, color="#8a6d1d"))
    contact = " | ".join(x for x in [gym.address.replace("\n", ", "), gym.phone, gym.email] if x)
    if contact:
        story.append(para(contact, size=8, color="#666666"))
    story += [Spacer(1, 4 * mm), para(title, name="SansB", size=13)]
    if subtitle:
        story.append(para(subtitle, size=8, color="#666666"))
    for section in sections:
        story += [Spacer(1, 5 * mm), para(section["title"], name="SansB", size=10, color="#8a6d1d"), Spacer(1, 2 * mm)]
        columns = section["columns"]
        small = 7 if len(columns) > 6 else 8
        data = [[para(c, name="SansB", size=small, color="#ffffff") for c in columns]]
        data += [[para(fmt(c), size=small) for c in row] for row in section["rows"]]
        if not section["rows"]:
            data.append([para("No records", size=small, color="#888888")] + [""] * (len(columns) - 1))
        table = Table(data, colWidths=[width / len(columns)] * len(columns), repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f1f24")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f6f3ea")]),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d8d2c0")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        story.append(table)
        for label, value in section.get("summary", []):
            story.append(para(f"{label}: {fmt(value)}", name="SansB", size=8, align=2))

    def footer(canvas, document):
        canvas.setFont("Sans", 7)
        canvas.setFillColor(colors.HexColor("#888888"))
        canvas.drawRightString(size[0] - 12 * mm, 7 * mm, f"{gym.title} | Page {document.page}")

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()
