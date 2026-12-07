"""Mobile app: forgot password and Google / Facebook sign-in.

Social sign-in reuses the website's OAuth flow (apps/accounts/oauth.py). The app opens
/auth/app/<provider>/?challenge=<sha256 of a secret> in the phone's browser; when the provider
is done the browser hands a one-time code back to the app, which trades it here for an API
token by proving it knows the secret (so a stolen code is useless to another app).
"""

import hashlib
import hmac

from django.contrib.auth import get_user_model
from django.core import signing
from django.core.cache import cache
from django.http import JsonResponse
from django.utils import timezone
from apps.accounts.forms import SELF_ROLES
from apps.accounts.models import AREAS, STAFF_ROLES, LoginAttempt
from apps.accounts.recovery import send_reset
from apps.core.audit import audit
from . import ser
from .core import data, endpoint, err
from .models import ApiToken

U = get_user_model()
TICKET_SALT = 'ca.appsocial'
TICKET_MAX_AGE = 900


@endpoint('POST', auth=False, rate=('forgot', 5, 600))
def forgot(request):
    """Email a password-reset link. The answer is the same whether or not the address exists."""
    email = str(data(request).get('email', '')).strip()
    u = U.objects.filter(email__iexact=email, is_active=True).first() if '@' in email else None
    if u:
        send_reset(u)
        audit(request, 'api.reset_requested', u.email, user=u)
    return JsonResponse({'ok': True})


def _signed_in(request, u, device):
    LoginAttempt.objects.filter(ident__in=[u.email, u.phone]).delete()
    token = ApiToken.issue(u, device)
    return JsonResponse({'token': token, 'user': ser.user(u)})


@endpoint('POST', auth=False, rate=('social-exchange', 20, 60))
def social_exchange(request):
    d = data(request)
    code = str(d.get('code', ''))
    verifier = str(d.get('verifier', ''))
    key = f'appauth:{code}'
    rec = cache.get(key)
    cache.delete(key)  # one use only
    if not rec or not hmac.compare_digest(hashlib.sha256(verifier.encode()).hexdigest(), rec['ch']):
        return err('Sign-in expired. Please try again.', 400)
    if 'uid' in rec:
        u = U.objects.filter(pk=rec['uid'], is_active=True).first()
        if u is None:
            return err('This account is not available.', 403)
        if u.role in STAFF_ROLES:
            return err('Staff accounts sign in with email and a one-time code.', 403)
        audit(request, 'api.social', u.email, user=u)
        return _signed_in(request, u, 'CircularAI app')
    p = rec['pending']
    ticket = signing.dumps(p, salt=TICKET_SALT)
    return JsonResponse({'pending': {'email': p['email'], 'name': p['name']}, 'ticket': ticket})


@endpoint('POST', auth=False, rate=('social-complete', 10, 600))
def social_complete(request):
    """New social user: choose an account type and area, then the account is created."""
    d = data(request)
    try:
        p = signing.loads(str(d.get('ticket', '')), salt=TICKET_SALT, max_age=TICKET_MAX_AGE)
    except signing.BadSignature:
        return err('That sign-up expired. Please start again.', 400)
    role = str(d.get('role', ''))
    area = str(d.get('area') or 'Kerugoya')
    if role not in dict(SELF_ROLES):
        return err('Choose a valid account type.', 400)
    if area not in AREAS:
        return err('Choose a valid area.', 400)
    if d.get('terms') not in (True, 'true', 'on', '1', 1):
        return err('Please accept the terms to continue.', 400)
    if U.objects.filter(email__iexact=p['email']).exists():
        return err('An account with this email already exists. Sign in instead.', 409)
    u = U.objects.create_user(
        p['email'],
        None,
        name=p['name'],
        role=role,
        area=area,
        provider=p['provider'],
        email_verified=True,
        terms_accepted_at=timezone.now(),
    )
    u.set_unusable_password()
    u.save()
    audit(request, 'api.signup', f"{u.email} via {p['provider']} as {role}", user=u)
    return _signed_in(request, u, 'CircularAI app')
