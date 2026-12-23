import json
from pathlib import Path
from django import template
from django.utils.html import format_html

register = template.Library()
_IC = json.loads((Path(__file__).resolve().parent.parent / 'icons.json').read_text())


@register.simple_tag
def icon(name, cls=''):
    """{% icon 'home' %} -> inline SVG using the shared icon set."""
    return format_html(
        '<svg class="ico {}" viewBox="0 0 24 24" aria-hidden="true"><path d="{}"/></svg>',
        cls,
        _IC.get(name, _IC['help']),
    )


@register.filter
def kes(v):
    try:
        return f'KES {int(round(float(v))):,}'
    except (TypeError, ValueError):
        return v


@register.filter
def pct(v):
    try:
        return f'{float(v) * 100:.0f}%'
    except (TypeError, ValueError):
        return v


@register.filter
def getitem(d, k):
    try:
        return d[k]
    except Exception:
        return ''


@register.filter
def bar(v, mx):
    try:
        return round(100 * float(v) / float(mx))
    except (TypeError, ValueError, ZeroDivisionError):
        return 0


@register.simple_tag
def stars(user):
    """Average rating as text, e.g. '4.6 (12)'."""
    from apps.trust.models import rating

    r = rating(user)
    return f"{r['avg']} \u2605 ({r['n']})" if r['avg'] else 'No reviews yet'


@register.simple_tag(takes_context=True)
def tr(context, text):
    from apps.core.i18n import translate

    return translate(text, context.get('LANG', 'en'))


@register.simple_tag(takes_context=True)
def assistant_data(context):
    """Everything the CircuraAI Assistant knows, as JSON: the help-centre FAQ, the sign-in state and the role."""
    from django.utils.html import json_script

    from apps.core.helpdesk import FAQ

    u = context.get('user')
    authed = bool(u and u.is_authenticated)
    data = {
        'auth': authed,
        'name': (u.name.split()[0] if authed and getattr(u, 'name', '') else ''),
        'role': getattr(u, 'role', '') if authed else '',
        'staff': bool(authed and getattr(u, 'is_staff_member', False)),
        'faq': [{'q': q, 'a': a, 'section': s} for s, items in FAQ for q, a in items],
        'email': 'help@circularai.app',
    }
    return json_script(data, 'caAsstData')
