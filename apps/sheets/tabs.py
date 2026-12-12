"""What each Google Sheet tab contains. Column A is always the unique key.

Each builder returns a list of cells, or None to remove the row (used by the Fee Pending view).
Passwords, QR tokens and health notes are never sent to the sheet.
"""
from django.utils import timezone

from apps.attendance.models import Attendance
from apps.core.models import ActivityLog
from apps.expenses.models import Expense
from apps.invoices.models import Invoice
from apps.members.models import Member
from apps.membership.models import Plan, Subscription
from apps.payments.models import Payment
from apps.settings_app.models import GymSettings
from apps.staff.models import Staff
from apps.whatsapp.models import MessageLog


def cell(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if hasattr(value, "hour"):
        return timezone.localtime(value).strftime("%Y-%m-%d %H:%M:%S")
    if hasattr(value, "year"):
        return value.isoformat()
    if isinstance(value, (int, float)):
        return value
    from decimal import Decimal
    return float(value) if isinstance(value, Decimal) else str(value)


def member_row(m):
    sub = m.current_subscription
    return [m.member_id, m.full_name, m.mobile, m.whatsapp or m.mobile, m.email, m.get_gender_display(),
            m.date_of_birth, m.age, m.address, m.joining_date, sub.start_date if sub else None, m.expiry_date,
            sub.plan_name if sub else "", m.payment_status, m.pending_amount, m.emergency_contact,
            "Deleted" if m.is_deleted else m.get_status_display()]


def payment_row(p):
    return [p.receipt_number, p.member.member_id, p.member.full_name, p.invoice.invoice_number, p.amount,
            p.get_method_display(), p.transaction_id, p.paid_on, "Void" if p.is_void else "Received", p.notes]


def fee_paid_row(p):
    if p.is_void:
        return None
    return [p.receipt_number, p.member.member_id, p.member.full_name, p.member.mobile, p.amount, p.paid_on,
            p.get_method_display(), p.transaction_id, p.invoice.subscription.next_renewal_date,
            p.invoice.invoice_number]


def fee_pending_row(i):
    if i.status not in {"pending", "partial"}:
        return None
    return [i.invoice_number, i.member.member_id, i.member.full_name, i.member.mobile, i.pending_amount,
            i.due_date, i.days_overdue, i.get_status_display()]


def plan_row(p):
    return [f"PLAN-{p.pk}", p.name, p.membership_type, p.duration_label, p.fee, p.discount, p.access_type,
            p.personal_training, p.locker, p.additional_services, "Active" if p.is_active else "Inactive"]


def subscription_row(s):
    return [s.subscription_id, s.member.member_id, s.member.full_name, s.plan_name, s.start_date, s.end_date,
            s.kind.title(), s.state.title()]


def attendance_row(a):
    return [a.attendance_id, a.member.member_id, a.member.full_name, a.date, a.check_in, a.scheduled_checkout,
            a.check_out, a.duration_minutes, a.get_status_display(), a.get_checkout_type_display(), a.verification]


def invoice_row(i):
    return [i.invoice_number, i.member.member_id, i.member.full_name, i.issued_at, i.subscription.subscription_id,
            i.subscription.plan_name, i.subtotal, i.gst_amount, i.total, i.amount_paid, i.pending_amount,
            i.get_status_display()]


def message_row(m):
    return [f"MSG-{m.pk}", m.member.member_id, m.member.full_name, m.get_kind_display(), m.to,
            m.get_status_display(), m.attempts, m.created_at, m.sent_at, m.error]


def expense_row(e):
    return [e.expense_id, e.name, e.get_category_display(), e.amount, e.payment_date, e.get_method_display(),
            e.description, "Deleted" if e.is_deleted else "Active"]


def staff_row(s):
    return [s.staff_id, s.name, s.mobile, s.email, s.get_role_display(), s.salary, s.joining_date,
            s.get_status_display()]


def settings_row(g):
    return ["GYM", g.name, g.address, g.phone, g.email, g.gstin, g.website, g.invoice_template,
            g.gst_rate if g.gst_enabled else 0]


def activity_row(a):
    return [f"LOG-{a.pk}", a.created_at, a.user.username if a.user else "system", a.action, a.target, a.details]


# tab: (model, builder, key function, headers)
TABS = {
    "Members": (Member, member_row, lambda o: o.member_id, [
        "Member ID", "Name", "Mobile", "WhatsApp", "Email", "Gender", "Date of Birth", "Age", "Address", "Joining Date",
        "Start Date", "Expiry Date", "Plan", "Payment Status", "Pending Amount", "Emergency Contact", "Status"]),
    "Payments": (Payment, payment_row, lambda o: o.receipt_number, [
        "Receipt No", "Member ID", "Name", "Invoice No", "Amount", "Method", "Transaction ID", "Date", "Status",
        "Notes"]),
    "Fee Paid": (Payment, fee_paid_row, lambda o: o.receipt_number, [
        "Receipt No", "Member ID", "Name", "Mobile", "Amount", "Date", "Method", "Transaction ID", "Next Due Date",
        "Invoice No"]),
    "Fee Pending": (Invoice, fee_pending_row, lambda o: o.invoice_number, [
        "Invoice No", "Member ID", "Name", "Mobile", "Pending Amount", "Due Date", "Days Overdue", "Status"]),
    "Membership Plans": (Plan, plan_row, lambda o: f"PLAN-{o.pk}", [
        "Plan ID", "Name", "Type", "Duration", "Fee", "Discount", "Access", "Personal Training", "Locker",
        "Services", "Status"]),
    "Subscriptions": (Subscription, subscription_row, lambda o: o.subscription_id, [
        "Subscription ID", "Member ID", "Name", "Plan", "Start", "End", "Kind", "Status"]),
    "Attendance": (Attendance, attendance_row, lambda o: o.attendance_id, [
        "Attendance ID", "Member ID", "Member Name", "Date", "Check-in Time", "Scheduled Check-out Time",
        "Actual Check-out Time", "Total Duration (min)", "Attendance Status", "Check-out Type", "Verification Status"]),
    "Invoices": (Invoice, invoice_row, lambda o: o.invoice_number, [
        "Invoice No", "Member ID", "Name", "Issued", "Subscription ID", "Plan", "Subtotal", "GST", "Total", "Paid",
        "Pending", "Status"]),
    "WhatsApp Logs": (MessageLog, message_row, lambda o: f"MSG-{o.pk}", [
        "Log ID", "Member ID", "Name", "Type", "To", "Status", "Attempts", "Created", "Sent", "Error"]),
    "Expenses": (Expense, expense_row, lambda o: o.expense_id, [
        "Expense ID", "Name", "Category", "Amount", "Date", "Method", "Description", "Status"]),
    "Staff": (Staff, staff_row, lambda o: o.staff_id, [
        "Staff ID", "Name", "Mobile", "Email", "Role", "Salary", "Joining Date", "Status"]),
    "Gym Settings": (GymSettings, settings_row, lambda o: "GYM", [
        "Key", "Gym Name", "Address", "Phone", "Email", "GSTIN", "Website", "Invoice Template", "GST Rate"]),
    "Activity Logs": (ActivityLog, activity_row, lambda o: f"LOG-{o.pk}", [
        "Log ID", "Time", "User", "Action", "Target", "Details"]),
}
