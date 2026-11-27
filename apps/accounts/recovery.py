"""Password reset and email verification: signed, expiring links sent by email (console in dev, SMTP via EMAIL_* env in production)."""

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.shortcuts import redirect, render
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from apps.core.audit import audit
from apps.core.ratelimit import limit

U = get_user_model()
VERIFY_SALT = 'ca.verify'
VERIFY_MAX_AGE = 3 * 24 * 3600


import logging

log = logging.getLogger(__name__)


def mail_ok(to, subject, body):
    """Send an email; return True on success. Failures are logged, never silent.
    Placeholder addresses (see FAKE_EMAIL_DOMAINS) have no inbox, so their mail goes to OWNER_EMAIL with a note saying who it is for.
    """
    dom = to.rsplit('@', 1)[-1].lower()
    if dom in settings.FAKE_EMAIL_DOMAINS and settings.OWNER_EMAIL:
        subject = f'[for {to}] {subject}'
        body = f'This message was addressed to {to}, which has no inbox, so it was sent to the site owner.\n\n{body}'
        to = settings.OWNER_EMAIL
    try:
        return bool(send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [to]))
    except Exception as e:
        log.error('Email to %s failed: %s', to, e)
        return False


def _mail(user, subject, body):
    return mail_ok(user.email, subject, body)


def reset_link(u):
    return f"{settings.SITE_URL}/reset/{urlsafe_base64_encode(force_bytes(u.pk))}/{default_token_generator.make_token(u)}/"


def send_invite(u, inviter=''):
    """Staff invitation: a one-time link where the person chooses their own password."""
    return _mail(
        u,
        'You have been added to CircularAI',
        f'Hi {u.name},\n\n{inviter or "An administrator"} created a {u.get_role_display()} account for you on CircularAI.\nSet your password here:\n{reset_link(u)}\n\nThe link works once and expires in a few hours. Afterwards sign in at {settings.SITE_URL}/login/ with {u.email}; staff sign-in also asks for a one-time code sent to this email address.',
    )


def send_verification(user):
    tok = signing.dumps({'u': user.pk, 'e': user.email}, salt=VERIFY_SALT)
    _mail(
        user,
        'Confirm your CircularAI email',
        f'Hi {user.name},\n\nConfirm your email to unlock payments:\n{settings.SITE_URL}/verify/{tok}/\n\nThe link works for 3 days. If you did not sign up, ignore this message.',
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
            link = reset_link(u)
            _mail(
                u,
                'Reset your CircularAI password',
                f'Hi {u.name},\n\nChoose a new password here:\n{link}\n\nThe link works once and expires in a few hours. If you did not ask for this, ignore this message.',
            )
            audit(request, 'auth.reset_requested', u.email, user=u)
        sent = True  # same answer whether or not the address exists, so emails cannot be probed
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
            from .models import LoginAttempt

            LoginAttempt.objects.filter(
                ident__in=[u.email.lower(), u.phone]
            ).delete()  # lift any lockout
            audit(request, 'auth.password_reset', u.email, user=u)
            messages.success(request, 'Password changed. Sign in with your new password.')
            return redirect('login')
    return render(request, 'accounts/reset.html', {'err': err})
