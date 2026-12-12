"""A4 invoice in four themes, mirroring the HTML print templates."""
import io
from xml.sax.saxutils import escape

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.core.pdf import fonts, image_flow, para
from apps.core.utils import fmt, money
from apps.settings_app.models import GymSettings

THEMES = {
    "gold": {"page": "#fffdf7", "ink": "#2b2418", "muted": "#7a6f57", "accent": "#a67c1e", "head": "#a67c1e",
             "head_ink": "#ffffff", "line": "#e3d3a5", "border": "#c9a449", "serif": True},
    "black": {"page": "#101013", "ink": "#f2f0ea", "muted": "#a5a29a", "accent": "#d9b45b", "head": "#232328",
              "head_ink": "#d9b45b", "line": "#35353c", "border": "#d9b45b", "serif": True},
    "minimal": {"page": "#ffffff", "ink": "#17181a", "muted": "#6d7076", "accent": "#17181a", "head": "#f1f2f4",
                "head_ink": "#17181a", "line": "#e4e5e8", "border": None, "serif": False},
    "classic": {"page": "#ffffff", "ink": "#1c2740", "muted": "#5d6780", "accent": "#1f3a6d", "head": "#1f3a6d",
                "head_ink": "#ffffff", "line": "#cfd6e4", "border": "#1f3a6d", "serif": True},
}


def rs(value):
    return "₹ " + money(value)


def percent(value):
    return f"{value.normalize():f}"


def invoice_pdf(invoice, template=None):
    fonts()
    gym = GymSettings.load()
    theme = THEMES.get(template or gym.invoice_template, THEMES["gold"])
    head_font = "SerifB" if theme["serif"] else "SansB"
    ink, muted, accent = theme["ink"], theme["muted"], theme["accent"]
    member, sub = invoice.member, invoice.subscription
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm,
                            topMargin=11 * mm, bottomMargin=10 * mm, title=f"Invoice {invoice.invoice_number}")
    width = A4[0] - 28 * mm

    def p(text, size=8.5, color=ink, bold=False, align=0, font=None):
        return para(text, name=font or ("SansB" if bold else "Sans"), size=size, color=color, align=align,
                    leading=size * 1.25)

    def table(data, widths, extra=()):
        t = Table(data, colWidths=widths)
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 4),
                               ("RIGHTPADDING", (0, 0), (-1, -1), 4), ("TOPPADDING", (0, 0), (-1, -1), 0.8),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 1.2), *extra]))
        return t

    def heading(text):
        return table([[p(text.upper(), 8.5, accent, font=head_font)]], [width],
                     [("LINEBELOW", (0, 0), (-1, -1), 0.7, colors.HexColor(theme["line"]))])

    brand = []
    logo = image_flow(gym.logo, 32 * mm, 14 * mm)
    if logo:
        logo.hAlign = "LEFT"
        brand.append(logo)
    brand.append(p(gym.title, 18, accent, font=head_font))
    for line in [gym.address, " | ".join(x for x in [gym.phone, gym.email] if x),
                 f"GSTIN: {gym.gstin}" if gym.gstin else ""]:
        if line:
            brand.append(p(line, 8, muted))
    issued = timezone.localtime(invoice.issued_at)
    receipts = ", ".join(x.receipt_number for x in invoice.active_payments) or "Not yet paid"
    meta = [p("TAX INVOICE" if invoice.gst_amount else "INVOICE", 16, ink, align=2, font=head_font)]
    for label, value in [("Invoice no.", invoice.invoice_number), ("Date", issued.strftime("%d %b %Y")),
                         ("Time", issued.strftime("%I:%M %p")), ("Subscription ID", sub.subscription_id),
                         ("Receipt no.", receipts)]:
        meta.append(p(f"{label}: {value}", 8, muted, align=2))
    story = [table([[brand, meta]], [width * 0.55, width * 0.45]), Spacer(1, 2 * mm)]

    def pairs(rows):
        half = (len(rows) + 1) // 2
        data = []
        for i in range(half):
            left = rows[i]
            right = rows[i + half] if i + half < len(rows) else ("", "")
            data.append([p(left[0], 8, muted), p(left[1], 8), p(right[0], 8, muted), p(right[1], 8)])
        return table(data, [width * 0.17, width * 0.33, width * 0.2, width * 0.3])

    details = [("Member name", member.full_name), ("Member ID", member.member_id), ("Mobile", member.mobile),
               ("Email", member.email or "-"), ("Address", member.address or "-")]
    if member.age:
        details.append(("Age", member.age))
    if member.gender:
        details.append(("Gender", member.get_gender_display()))
    story += [heading("Member details"), pairs(details), Spacer(1, 1.5 * mm), heading("Subscription details"), pairs([
        ("Plan", sub.plan_name), ("Type", sub.membership_type), ("Billing cycle", sub.cycle),
        ("Duration", sub.duration_label), ("Gym access", sub.access_type),
        ("Start date", fmt(sub.start_date)), ("End date", fmt(sub.end_date)),
        ("Personal training", "Included" if sub.personal_training else "Not included"),
        ("Locker facility", "Included" if sub.locker else "Not included"),
        ("Additional services", sub.additional_services or "-")]), Spacer(1, 2 * mm)]

    rows = [("Membership fee", invoice.membership_fee), ("Registration fee", invoice.registration_fee),
            ("Personal training charges", invoice.pt_charge), ("Additional services charges", invoice.services_charge)]
    if invoice.discount:
        rows.append(("Discount", -invoice.discount))
    if invoice.coupon_discount:
        rows.append(("Coupon discount", -invoice.coupon_discount))
    rows.append(("Subtotal", invoice.subtotal))
    if invoice.cgst:
        rows += [(f"CGST @ {percent(invoice.gst_rate / 2)}%", invoice.cgst),
                 (f"SGST @ {percent(invoice.gst_rate / 2)}%", invoice.sgst)]
    if invoice.igst:
        rows.append((f"IGST @ {percent(invoice.gst_rate)}%", invoice.igst))
    rows += [("Total amount", invoice.total), ("Amount paid", invoice.amount_paid),
             ("Pending amount", invoice.pending_amount)]
    data = [[p("Description", 8.5, theme["head_ink"], True), p("Amount", 8.5, theme["head_ink"], True, 2)]]
    for label, value in rows:
        strong = label in {"Total amount", "Pending amount", "Subtotal"}
        data.append([p(label, bold=strong), p(("- " + rs(-value)) if value < 0 else rs(value), bold=strong, align=2)])
    story.append(table(data, [width * 0.7, width * 0.3], [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(theme["head"])),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, colors.HexColor(theme["line"]))]))
    modes = ", ".join(sorted({x.get_method_display() for x in invoice.active_payments})) or "-"
    refs = ", ".join(x.transaction_id for x in invoice.active_payments if x.transaction_id) or "-"
    story += [Spacer(1, 2 * mm), pairs([("Payment status", invoice.get_status_display().upper()),
                                        ("Payment mode", modes), ("Transaction ID", refs),
                                        ("Due date", fmt(invoice.due_date))]), Spacer(1, 1.5 * mm)]
    if gym.terms:
        story.append(heading("Terms & conditions"))
        story += [p(f"{label}: {text}", 7, muted) for label, text in gym.terms]

    def signature(field, title, name=""):
        picture = image_flow(field, 36 * mm, 12 * mm)
        if picture and theme is THEMES["black"]:
            # Dark ink needs a light backing on the black template.
            picture = Table([[picture]], colWidths=[picture.drawWidth + 6], style=[
                ("BACKGROUND", (0, 0), (-1, -1), colors.white), ("LEFTPADDING", (0, 0), (-1, -1), 3)])
        cell = [picture or Spacer(1, 12 * mm), p("_______________________", 8, muted, align=1),
                p(title, 8, ink, True, 1)]
        if name:
            cell.append(p(name, 7.5, muted, align=1))
        return cell

    signs = table([[signature(gym.signature, "Gym manager", gym.manager_name),
                    signature(gym.stamp, "Gym stamp"),
                    signature(None, "Member", member.full_name)]], [width / 3] * 3)
    footer = [Spacer(1, 2 * mm), signs]
    if gym.authorized_person:
        footer.append(p(f"Authorized person: {gym.authorized_person}", 8, muted))
    footer += [Spacer(1, 1.5 * mm), p(gym.footer_text, 10, accent, align=1, font=head_font)]
    contact = " | ".join(x for x in [
        f"Support: {gym.support_number}" if gym.support_number else "", gym.website,
        f"Instagram: {gym.instagram}" if gym.instagram else "",
        f"Facebook: {gym.facebook}" if gym.facebook else ""] if x)
    if contact:
        footer.append(p(contact, 7.5, muted, align=1))
    footer.append(p("This is a computer-generated invoice.", 7, muted, align=1))
    story.append(KeepTogether(footer))

    def background(canvas, document):
        canvas.saveState()
        canvas.setFillColor(colors.HexColor(theme["page"]))
        canvas.rect(0, 0, *A4, stroke=0, fill=1)
        if theme["border"]:
            canvas.setStrokeColor(colors.HexColor(theme["border"]))
            canvas.setLineWidth(1.4)
            canvas.rect(7 * mm, 7 * mm, A4[0] - 14 * mm, A4[1] - 14 * mm)
        if invoice.status == "cancelled":
            canvas.setFont("SansB", 70)
            canvas.setFillColor(colors.HexColor("#c0392b"), alpha=0.18)
            canvas.translate(A4[0] / 2, A4[1] / 2)
            canvas.rotate(35)
            canvas.drawCentredString(0, 0, "CANCELLED")
        canvas.restoreState()

    doc.build(story, onFirstPage=background, onLaterPages=background)
    return out.getvalue()
