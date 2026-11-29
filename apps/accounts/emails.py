"""Branded HTML + plain-text email builder for CircularAI.

The logo is referenced as cid:circularai-logo. recovery.mail_ok() attaches the
PNG under that Content-ID, so it displays without any public URL.
"""

from django.template.loader import render_to_string

LOGO_CID = 'cid:circularai-logo'


def build(heading, lines, code=None, button=None, button_label=None, footnote='', alert=None):
    """Return (plain_text, html) for a branded CircularAI email.

    heading      -- large title at the top of the card
    lines        -- list of paragraphs (plain text, escaped by the template)
    code         -- optional one-time code, shown in a copy-friendly box
    button       -- optional URL for a call-to-action button
    button_label -- text on that button (required if button is given)
    footnote     -- optional small print below the content
    alert        -- optional security box: dict with 'title', 'text', 'label', 'url'
    """
    html = render_to_string('emails/base.html', {
        'heading': heading,
        'lines': lines,
        'code': code,
        'button': button,
        'button_label': button_label,
        'footnote': footnote,
        'alert': alert,
        'logo_url': LOGO_CID,
        'site_url': _site_url(),
    })

    parts = list(lines)
    if code:
        parts.append(f'Your code: {code}')
    if button:
        parts.append(f'{button_label or "Open link"}: {button}')
    if alert:
        parts.append(f"{alert['title']} {alert['text']}")
        parts.append(f"{alert['label']}: {alert['url']}")
    if footnote:
        parts.append(footnote)
    return '\n\n'.join(parts), html


def _site_url():
    from django.conf import settings

    return settings.SITE_URL