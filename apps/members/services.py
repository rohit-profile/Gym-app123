import io
import secrets

from django.conf import settings
from django.contrib.auth.models import User
from django.db import transaction
from PIL import Image, ImageDraw, ImageFont, ImageOps

from apps.core.models import UserFlag
from apps.core.qr import qr_image
from apps.core.utils import fmt, log
from apps.settings_app.models import GymSettings

from .models import Member, new_token


@transaction.atomic
def register_member(member_form, subscription_data, actor):
    """Member, subscription, invoice and optional first payment succeed or fail together."""
    from apps.membership.services import create_subscription
    from apps.whatsapp.services import queue_welcome

    member = member_form.save()
    subscription = create_subscription(member, actor=actor, kind="new", **subscription_data)
    log(actor, "Registered member", member.member_id, member.full_name)
    queue_welcome(member, subscription)
    return member, subscription


def personal_qr_url(member):
    return f"{settings.SITE_URL}/attendance/scan/{member.qr_token}/"


def regenerate_qr(member, actor):
    member.qr_token = new_token()
    member.save(update_fields=["qr_token", "updated_at"])
    log(actor, "Regenerated member QR", member.member_id)


@transaction.atomic
def issue_portal_password(member, actor):
    """Returns a one-time temporary password; only its hash is stored."""
    # Easy to read out and type: a short gym word plus four digits, e.g. "iron4827". Members must change it at first sign-in.
    words = ["iron", "lift", "flex", "core", "pump", "rep", "set", "bulk", "burn", "fit", "gym", "grit", "peak",
             "bolt", "rise", "push", "pull", "squat", "sprint", "power", "boost", "strong", "swift", "champ"]
    password = secrets.choice(words) + "".join(secrets.choice("0123456789") for _ in range(4))
    user = member.user or User(username=f"m:{member.member_id}")
    user.is_active = True
    user.set_password(password)
    user.save()
    if member.user_id != user.pk:
        member.user = user
        member.save(update_fields=["user", "updated_at"])
    UserFlag.objects.update_or_create(user=user, defaults={"must_change_password": True})
    log(actor, "Issued portal password", member.member_id)
    return password


@transaction.atomic
def delete_member(member, actor):
    """Soft delete: financial history is kept, access is removed."""
    member.is_deleted = True
    member.status = "inactive"
    member.qr_token = new_token()
    member.save(update_fields=["is_deleted", "status", "qr_token", "updated_at"])
    if member.user:
        member.user.is_active = False
        member.user.save(update_fields=["is_active"])
    from apps.attendance.services import check_out
    from apps.whatsapp.models import MessageLog

    check_out(member, kind="staff")
    MessageLog.objects.filter(member=member, status="queued").update(status="skipped", error="Member deleted")
    log(actor, "Deleted member", member.member_id, member.full_name)


def _font(size, bold=False, serif=False):
    name = f"DejaVu{'Serif' if serif else 'Sans'}{'-Bold' if bold else ''}.ttf"
    return ImageFont.truetype(str(settings.BASE_DIR / "static" / "fonts" / name), size)


def _fit(draw, text, width, size, bold=False, serif=False):
    font = _font(size, bold, serif)
    while size > 18 and draw.textlength(text, font=font) > width:
        size -= 2
        font = _font(size, bold, serif)
    return font


def membership_card_png(member):
    """Black-and-gold card at 300 dpi CR80 size (1012 x 638)."""
    gym = GymSettings.load()
    gold, silver = (214, 178, 94), (190, 192, 198)
    card = Image.new("RGB", (1012, 638), (12, 12, 15))
    draw = ImageDraw.Draw(card)
    for y in range(638):
        shade = int(12 + 22 * (y / 638))
        draw.line([(0, y), (1012, y)], fill=(shade, shade, shade + 3))
    draw.rounded_rectangle([14, 14, 997, 623], radius=30, outline=gold, width=3)
    x = 48
    if gym.logo:
        try:
            with gym.logo.open('rb') as handle, Image.open(handle) as logo:
                logo = logo.convert("RGBA")
                logo.thumbnail((100, 80))
                card.paste(logo, (48, 40), logo)
                x = 48 + logo.width + 20
        except OSError:
            pass
    draw.text((x, 46), gym.title.upper(), fill=gold, font=_fit(draw, gym.title.upper(), 900 - x, 46, True, True))
    draw.text((x, 104), "MEMBERSHIP CARD", fill=silver, font=_font(20))
    photo_box = (48, 180, 258, 440)
    draw.rounded_rectangle(photo_box, radius=18, fill=(34, 34, 40), outline=gold, width=2)
    pasted = False
    if member.photo:
        try:
            with member.photo.open('rb') as handle, Image.open(handle) as photo:
                photo = ImageOps.fit(photo.convert("RGB"), (202, 252))
                card.paste(photo, (52, 184))
                pasted = True
        except OSError:
            pass
    if not pasted:
        initials = "".join(p[0] for p in member.full_name.split()[:2]).upper()
        draw.text((153, 310), initials, fill=gold, font=_font(72, True, True), anchor="mm")
    sub = member.current_subscription
    draw.text((292, 188), member.full_name, fill=(255, 255, 255), font=_fit(draw, member.full_name, 390, 40, True))
    rows = [("MEMBER ID", member.member_id),
            ("MEMBERSHIP", f"{sub.plan_name}" if sub else "-"),
            ("VALID UNTIL", fmt(member.expiry_date))]
    y = 258
    for label, value in rows:
        draw.text((292, y), label, fill=gold, font=_font(18))
        draw.text((292, y + 24), value, fill=(240, 240, 240), font=_fit(draw, value, 390, 28, True))
        y += 78
    qr = qr_image(personal_qr_url(member), box=8).resize((260, 260), Image.NEAREST)
    card.paste(qr, (704, 180))
    draw.text((834, 462), "Show at reception", fill=silver, font=_font(18), anchor="mm")
    draw.line([(48, 540), (964, 540)], fill=gold, width=1)
    footer = " | ".join(v for v in [gym.phone, gym.website] if v) or gym.footer_text
    draw.text((506, 578), footer, fill=silver, font=_fit(draw, footer, 900, 22), anchor="mm")
    out = io.BytesIO()
    card.save(out, "PNG", dpi=(300, 300))
    return out.getvalue()


def membership_card_pdf(member):
    from reportlab.lib.units import mm
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    out = io.BytesIO()
    size = (85.6 * mm, 54 * mm)
    page = canvas.Canvas(out, pagesize=size)
    page.setTitle(f"Membership card {member.member_id}")
    page.drawImage(ImageReader(io.BytesIO(membership_card_png(member))), 0, 0, *size)
    page.save()
    return out.getvalue()


def member_sections(member, which="all", start=None, end=None):
    """Report sections for a single member, optionally limited to a date range."""
    from apps.core.templatetags.gym import duration

    def inside(day):
        return (start is None or day >= start) and (end is None or day <= end)

    def local(value):
        from django.utils import timezone
        return timezone.localtime(value).date()

    sections = []
    if which in {"all", "profile"}:
        sections.append({"title": "Personal information", "columns": ["Field", "Value"], "rows": [
            ["Member ID", member.member_id], ["Full name", member.full_name],
            ["Gender", member.get_gender_display()], ["Date of birth", member.date_of_birth], ["Age", member.age],
            ["Mobile", member.mobile], ["WhatsApp", member.whatsapp or member.mobile], ["Email", member.email],
            ["Address", member.address], ["Emergency contact", member.emergency_contact],
            ["Health notes", member.health_notes], ["Joining date", member.joining_date],
            ["Member status", member.get_status_display()]]})
    if which in {"all", "membership", "profile"}:
        sections.append({
            "title": "Membership & renewal history",
            "columns": ["Subscription ID", "Plan", "Type", "Start", "End", "Kind", "Status"],
            "rows": [[s.subscription_id, s.plan_name, s.membership_type, s.start_date, s.end_date,
                      s.kind.title(), s.state.title()]
                     for s in member.subscriptions.all() if inside(s.start_date) or inside(s.end_date)]})
    if which in {"all", "payments"}:
        payments = [p for p in member.payments.select_related("invoice") if inside(p.paid_on)]
        invoices = [i for i in member.invoices.all() if inside(local(i.issued_at))]
        sections.append({
            "title": "Payment history (fees paid)",
            "columns": ["Receipt", "Date", "Invoice", "Amount (Rs)", "Method", "Transaction ID", "Status"],
            "rows": [[p.receipt_number, p.paid_on, p.invoice.invoice_number, p.amount, p.get_method_display(),
                      p.transaction_id, "Void" if p.is_void else "Received"] for p in payments],
            "summary": [("Total paid (Rs)", sum((p.amount for p in payments if not p.is_void), 0))]})
        pending = [i for i in invoices if i.status in {"pending", "partial"}]
        sections.append({
            "title": "Fees pending",
            "columns": ["Invoice", "Due date", "Total (Rs)", "Paid (Rs)", "Pending (Rs)"],
            "rows": [[i.invoice_number, i.due_date, i.total, i.amount_paid, i.pending_amount] for i in pending],
            "summary": [("Total pending (Rs)", sum((i.pending_amount for i in pending), 0))]})
        sections.append({
            "title": "Invoice history",
            "columns": ["Invoice", "Date", "Plan", "Total (Rs)", "Paid (Rs)", "Pending (Rs)", "Status"],
            "rows": [[i.invoice_number, local(i.issued_at), i.subscription.plan_name, i.total, i.amount_paid,
                      i.pending_amount, i.get_status_display()] for i in invoices]})
    if which in {"all", "attendance"}:
        visits = [a for a in member.attendance.all() if inside(a.date)]
        sections.append({
            "title": "Attendance history",
            "columns": ["Attendance ID", "Date", "Check-in", "Check-out", "Duration", "Status", "Check-out type"],
            "rows": [[a.attendance_id, a.date, a.check_in, a.check_out, duration(a.duration_minutes),
                      a.get_status_display(), a.get_checkout_type_display()] for a in visits],
            "summary": [("Total attendance", len(visits))]})
    return sections
