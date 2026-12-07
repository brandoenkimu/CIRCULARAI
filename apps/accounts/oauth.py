"""Google / Facebook sign-in (OAuth 2.0 authorization-code flow with a per-request `state` to block CSRF).
New social users must choose a role on a short onboarding page; existing emails are linked to the same account.
Apple needs a signed JWT client secret and an Apple developer account, so it is not wired here."""

from django.utils import timezone
import logging, re, secrets
from urllib.parse import quote, urlparse
from urllib.parse import urlencode
import requests
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.http import HttpResponse
from django.utils.html import escape
from django.shortcuts import redirect, render
from apps.core.audit import audit
from .forms import SELF_ROLES
from .models import AREAS
from .views import _finish

U = get_user_model()
log = logging.getLogger(__name__)


def redirect_uri(provider):
    return f'{settings.SITE_URL}/auth/{provider}/callback/'


def _wrong_host(request):
    """The session cookie belongs to one host; if the browser is on another (127.0.0.1 vs localhost) the state check would fail. Bounce to SITE_URL first."""
    return urlparse(settings.SITE_URL).netloc != request.get_host()


APP_LINK = 'circularai://auth'  # the Android app listens for this address
_HEX64 = re.compile(r'^[0-9a-f]{64}$')


def _app_page(code='', error=''):
    """Small page shown in the phone's browser after sign-in; it hands control back to the app."""
    link = f'{APP_LINK}?' + (f'error={quote(error)}' if error else f'code={quote(code)}')
    title = 'Sign-in failed' if error else 'Signed in'
    msg = escape(error) if error else 'Returning to the CircularAI app...'
    return HttpResponse(
        f"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>CircularAI</title>
<style>body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#0b1530;color:#eaf1ff;
font-family:system-ui,sans-serif;text-align:center;padding:24px}}a{{display:inline-block;margin-top:18px;
padding:14px 26px;border-radius:14px;background:#17c3b2;color:#06222a;font-weight:700;text-decoration:none}}</style></head>
<body><div><h2>{title}</h2><p>{msg}</p>
<a href="{escape(link)}">Open CircularAI</a></div>
<script>setTimeout(function(){{location.href={link!r};}},350);</script></body></html>"""
    )


def app_start(request, provider):
    """Mobile app entry: the app opens this in the browser with a PKCE-style challenge (sha256 of a secret it keeps)."""
    ch = request.GET.get('challenge', '')
    if not _HEX64.match(ch):
        return _app_page(error='Bad request. Please start again from the app.')
    if _wrong_host(request):
        return redirect(f'{settings.SITE_URL}{request.get_full_path()}')
    cfg = settings.OAUTH.get(provider)
    if not cfg or not (cfg['id'] and cfg['secret']):
        return _app_page(error=f'{provider.title()} sign-in is not configured on this server.')
    request.session['oauth_app'] = ch
    return start(request, provider)


def _app_done(payload, ch):
    code = secrets.token_urlsafe(24)
    cache.set(f'appauth:{code}', {**payload, 'ch': ch}, 120)
    return _app_page(code=code)


def enabled():
    return {k: bool(v['id'] and v['secret']) for k, v in settings.OAUTH.items()}


def start(request, provider):
    if _wrong_host(request):
        return redirect(f'{settings.SITE_URL}{request.path}')
    cfg = settings.OAUTH.get(provider)
    if not cfg or not (cfg['id'] and cfg['secret']):
        messages.error(request, f'{provider.title()} sign-in is not configured on this server.')
        return redirect('login')
    state = secrets.token_urlsafe(24)
    request.session['oauth_state'] = state
    q = urlencode(
        {
            'client_id': cfg['id'],
            'redirect_uri': redirect_uri(provider),
            'response_type': 'code',
            'scope': cfg['scope'],
            'state': state,
        }
    )
    return redirect(f"{cfg['auth']}?{q}")


def callback(request, provider):
    app = request.session.pop('oauth_app', None)  # set when the sign-in was started from the mobile app

    def fail(msg):
        if app:
            return _app_page(error=msg)
        messages.error(request, msg)
        return redirect('login')

    cfg = settings.OAUTH.get(provider)
    if request.GET.get('error'):
        return fail('Sign-in was cancelled.')
    if (
        not cfg
        or request.GET.get('state') != request.session.pop('oauth_state', None)
        or 'code' not in request.GET
    ):
        return fail('Sign-in was cancelled or could not be verified.')
    try:
        t = requests.post(
            cfg['token'],
            data={
                'client_id': cfg['id'],
                'client_secret': cfg['secret'],
                'code': request.GET['code'],
                'grant_type': 'authorization_code',
                'redirect_uri': redirect_uri(provider),
            },
            timeout=15,
        ).json()
        if 'access_token' not in t:
            log.warning('%s token error: %s', provider, t)
            return fail(
                f"{provider.title()} refused the sign-in ({t.get('error_description') or t.get('error') or t.get('message', 'check the redirect URI and secret')})."
            )
        tok = t['access_token']
        info = requests.get(
            cfg['info'], headers={'Authorization': f'Bearer {tok}'}, timeout=15
        ).json()
    except (requests.RequestException, KeyError, ValueError) as e:
        log.warning('%s sign-in failed: %s', provider, e)
        return fail('Could not reach the provider to complete sign-in. Check the server has internet access.')
    email = (info.get('email') or '').lower()
    if not email or info.get('email_verified') is False:
        return fail('Your account has no verified email address.')
    user = U.objects.filter(email__iexact=email).first()
    if user:
        if user.needs_otp:
            return fail('Staff accounts must sign in with email and a one-time code.')
        if not user.provider:
            user.provider = provider
            user.save(update_fields=['provider'])
        audit(request, 'auth.social', f'{provider} {email}', user=user)
        if app:
            return _app_done({'uid': user.pk}, app)
        return _finish(request, user)
    pending = {
        'email': email,
        'name': (info.get('name') or email.split('@')[0])[:80],
        'provider': provider,
    }
    if app:
        return _app_done({'pending': pending}, app)
    request.session['oauth_pending'] = pending
    return redirect('onboard')


def onboard(request):
    p = request.session.get('oauth_pending')
    if not p:
        return redirect('login')
    if request.method == 'POST':
        role = request.POST.get('role')
        area = request.POST.get('area')
        if role in dict(SELF_ROLES) and area in AREAS:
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
            request.session.pop('oauth_pending')
            audit(request, 'auth.signup', f"{u.email} via {p['provider']} as {role}", user=u)
            return _finish(request, u)
    return render(request, 'accounts/onboard.html', {'p': p, 'roles': SELF_ROLES, 'areas': AREAS})
