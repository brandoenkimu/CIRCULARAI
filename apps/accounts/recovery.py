"""Password reset and email verification: signed, expiring links sent by email (console in dev, SMTP via EMAIL_* env in production)."""

import logging
import re
from email.mime.image import MIMEImage

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.contrib.staticfiles import finders
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.mail import EmailMultiAlternatives
from django.shortcuts import redirect, render
from django.utils.encoding import force_bytes, force_str
from django.utils.html import escape
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from apps.core.audit import audit
from apps.core.ratelimit import limit
from .emails import LOGO_CID, build
from .models import LoginAttempt

U = get_user_model()
VERIFY_SALT = 'ca.verify'
VERIFY_MAX_AGE = 3 * 24 * 3600
LOGO_PATH = 'img/icon-512.png'

log = logging.getLogger(__name__)
_BODY_OPEN = re.compile(r'(<body[^>]*>)', re.IGNORECASE)


def _logo_part():
    """Return the logo as an inline MIME part, or None if the file is missing."""
    path = finders.find(LOGO_PATH)
    if not path:
        log.warning('Email logo not found at static/%s; sending without it.', LOGO_PATH)
        return None
    with open(path, 'rb') as f:
        img = MIMEImage(f.read(), 'png')
    img.add_header('Content-ID', f'<{LOGO_CID.removeprefix("cid:")}>')
    img.add_header('Content-Disposition', 'inline', filename='logo.png')
    return img


def mail_ok(to, subject, body, html=None):
    """Send an email; return True on success. Failures are logged, never silent.

    `body` is the plain-text version and `html` the optional branded version.
    Placeholder addresses (see FAKE_EMAIL_DOMAINS) have no inbox, so their mail
    goes to OWNER_EMAIL with a note saying who it was meant for.
    """
    dom = to.rsplit('@', 1)[-1].lower()
    if dom in settings.FAKE_EMAIL_DOMAINS and settings.OWNER_EMAIL:
        note = f'This message was addressed to {to}, which has no inbox, so it was sent to the site owner.'
        subject = f'[for {to}] {subject}'
        body = f'{note}\n\n{body}'
        if html:
            banner = f'<p style="margin:0 0 16px;font-size:13px;color:#b45309;">{escape(note)}</p>'
            html = _BODY_OPEN.sub(lambda m: m.group(1) + banner, html, count=1)
        to = settings.OWNER_EMAIL
    try:
        msg = EmailMultiAlternatives(subject, body, settings.DEFAULT_FROM_EMAIL, [to])
        if html:
            msg.attach_alternative(html, 'text/html')
            logo = _logo_part()
            if logo is not None:
                msg.mixed_subtype = 'related'  # lets the HTML reference the inline logo
                msg.attach(logo)
        return bool(msg.send())
    except Exception as e:
        log.error('Email to %s failed: %s', to, e)
        return False


def _send(user, subject, heading, lines, button=None, button_label=None, footnote=''):
    """Build the branded email for one user and send it."""
    text, html = build(
        heading,
        lines,
        button=button,
        button_label=button_label,
        footnote=footnote,
    )
    return mail_ok(user.email, subject, text, html)


def reset_link(u):
    return f"{settings.SITE_URL}/reset/{urlsafe_base64_encode(force_bytes(u.pk))}/{default_token_generator.make_token(u)}/"


def send_invite(u, inviter=''):
    """Staff invitation: a one-time link where the person chooses their own password."""
    return _send(
        u,
        'You have been added to CircularAI',
        'Welcome to CircularAI',
        [
            f'Hi {u.name},',
            f'{inviter or "An administrator"} created a {u.get_role_display()} account for you on CircularAI. '
            'Use the button below to choose your password.',
        ],
        button=reset_link(u),
        button_label='Set my password',
        footnote=(
            f'The link works once and expires in a few hours. Afterwards sign in at '
            f'{settings.SITE_URL}/login/ with {u.email}. Staff sign-in also asks for a '
            'one-time code sent to this email address.'
        ),
    )


def send_reset(u):
    """Password-reset email with a one-time link (used by the website and the mobile app)."""
    return _send(
        u,
        'Reset your CircularAI password',
        'Reset your password',
        [
            f'Hi {u.name},',
            'Choose a new password for your CircularAI account using the button below.',
        ],
        button=reset_link(u),
        button_label='Choose new password',
        footnote='The link works once and expires in a few hours. If you did not ask for this, ignore this message.',
    )


def send_verification(user):
    tok = signing.dumps({'u': user.pk, 'e': user.email}, salt=VERIFY_SALT)
    return _send(
        user,
        'Confirm your CircularAI email',
        'Confirm your email',
        [
            f'Hi {user.name},',
            'Confirm your email to unlock payments on CircularAI.',
        ],
        button=f'{settings.SITE_URL}/verify/{tok}/',
        button_label='Confirm email',
        footnote='The link works for 3 days. If you did not sign up, ignore this message.',
    )


def verify(request, token):
    try:
        d = signing.loads(token, salt=VERIFY_SALT, max_age=VERIFY_MAX_AGE)
    except signing.BadSignature:
        messages.error(
            request, 'That confirmation link is invalid or expired. Sign in and request a new one.'
        )
        return redirect('login')
    u = U.objects.filter(pk=d['u'], email=d['e']).first()
    if u and not u.email_verified:
        u.email_verified = True
        u.save(update_fields=['email_verified'])
        audit(request, 'auth.email_verified', u.email, user=u)
    messages.success(request, 'Email confirmed. Thank you!')
    return redirect('dashboard' if request.user.is_authenticated else 'login')


@login_required
@limit('verify-resend', 3, 600)
def resend(request):
    if request.user.email_verified:
        return redirect('dashboard')
    send_verification(request.user)
    messages.success(request, f'We sent a new link to {request.user.email}.')
    return redirect(request.POST.get('next') or 'profile')


@limit('forgot', 5, 600)
def forgot(request):
    sent = False
    if request.method == 'POST':
        u = U.objects.filter(
            email__iexact=request.POST.get('email', '').strip(), is_active=True
        ).first()
        if u:
            send_reset(u)
            audit(request, 'auth.reset_requested', u.email, user=u)
        # Same answer whether or not the address exists, so emails cannot be probed.
        sent = True
    return render(request, 'accounts/forgot.html', {'sent': sent})


def reset(request, uidb64, token):
    try:
        u = U.objects.get(pk=force_str(urlsafe_base64_decode(uidb64)))
    except (U.DoesNotExist, ValueError, TypeError, OverflowError):
        u = None
    if not u or not default_token_generator.check_token(u, token):
        return render(request, 'accounts/reset.html', {'bad': True})
    err = ''
    if request.method == 'POST':
        a, b = request.POST.get('password', ''), request.POST.get('confirm', '')
        try:
            if a != b:
                raise ValidationError('The two passwords do not match.')
            validate_password(a, u)
        except ValidationError as e:
            err = ' '.join(e.messages)
        else:
            u.set_password(a)
            u.email_verified = True
            u.save()  # they proved they own the inbox
            LoginAttempt.objects.filter(
                ident__in=[u.email.lower(), u.phone]
            ).delete()  # lift any lockout
            audit(request, 'auth.password_reset', u.email, user=u)
            messages.success(request, 'Password changed. Sign in with your new password.')
            return redirect('login')
    return render(request, 'accounts/reset.html', {'err': err})