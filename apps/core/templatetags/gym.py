from django import template
from django.utils.html import format_html

from apps.core.utils import money

register = template.Library()


@register.filter
def inr(value):
    return "₹" + money(value)


@register.simple_tag
def icon(name, cls=""):
    return format_html('<svg class="icon {}" aria-hidden="true"><use href="#i-{}"></use></svg>', cls, name)


@register.simple_tag
def badge(status, label=None):
    return format_html('<span class="badge badge-{}">{}</span>', str(status).replace("_", "-"),
                       label or str(status).replace("_", " ").title())


@register.simple_tag(takes_context=True)
def qs(context, **changes):
    query = context["request"].GET.copy()
    for key, value in changes.items():
        query[key] = value
    return "?" + query.urlencode()


@register.filter
def duration(minutes):
    if minutes is None or minutes == "":
        return "-"
    hours, mins = divmod(int(minutes), 60)
    return f"{hours}h {mins:02d}m" if hours else f"{mins} min"


@register.simple_tag
def wa_link(member, kind, **extra):
    from apps.whatsapp.links import chat_url

    return chat_url(member, kind, **extra)
