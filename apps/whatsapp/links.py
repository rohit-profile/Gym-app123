"""Click-to-chat links (wa.me). They need no WhatsApp Business account: staff tap the button, WhatsApp opens
with the member's number and a ready message, and staff press send."""
from urllib.parse import quote

from apps.core.utils import money
from apps.settings_app.models import GymSettings

from .services import international

MESSAGES = {
    "welcome": "Hello {name}! Welcome to {gym} 💪\nMember ID: {id}\nMembership: {plan}, valid until {until}.\nSee you at the gym!",
    "expiry": "Hello {name}, your {gym} membership expires on {date}.\nPlease visit reception to renew.\nMember ID: {id}\nThank you!",
    "expired": "Hello {name}, your {gym} membership expired on {date}.\nRenew now to continue your training. Member ID: {id}",
    "pending": "Hello {name}, a fee of ₹{amount} is pending at {gym} (invoice {invoice}).\nPlease pay at reception. Thank you!",
    "birthday": "Happy Birthday {name}! 🎉🎂\nAll of us at {gym} wish you a great year. Stay fit, stay strong!",
    "inactive": "Hello {name}, we have not seen you at the gym for a while. Is everything okay? 😊\nCome back soon, {gym} is waiting for you 💪",
    "hello": "Hello {name},",
}


def message(member, kind, **extra):
    gym = GymSettings.load().title
    sub = member.current_subscription
    context = {"name": member.full_name.split()[0] if member.full_name else "", "gym": gym, "id": member.member_id,
               "plan": sub.plan_name if sub else "", "until": f"{member.expiry_date:%d %b %Y}" if member.expiry_date else "",
               "date": "", "amount": "", "invoice": ""}
    for key, value in extra.items():
        if hasattr(value, "strftime"):
            value = f"{value:%d %b %Y}"
        elif key == "amount":
            value = money(value)
        context[key] = value
    return MESSAGES[kind].format(**context)


def chat_url(member, kind, **extra):
    return f"https://wa.me/{international(member.whatsapp or member.mobile)}?text={quote(message(member, kind, **extra))}"
