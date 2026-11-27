"""Google / Facebook sign-in (OAuth 2.0 authorization-code flow with a per-request `state` to block CSRF).
New social users must choose a role on a short onboarding page; existing emails are linked to the same account.
Apple needs a signed JWT client secret and an Apple developer account, so it is not wired here."""

from django.utils import timezone
import logging, secrets
from urllib.parse import urlparse
from urllib.parse import urlencode
import requests
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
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
    cfg = settings.OAUTH.get(provider)
    if request.GET.get('error'):
        messages.error(request, 'Sign-in was cancelled.')
        return redirect('login')
    if (
        not cfg
        or request.GET.get('state') != request.session.pop('oauth_state', None)
        or 'code' not in request.GET
    ):
        messages.error(request, 'Sign-in was cancelled or could not be verified.')
        return redirect('login')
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
            messages.error(
                request,
                f"{provider.title()} refused the sign-in ({t.get('error_description') or t.get('error') or t.get('message', 'check the redirect URI and secret')}).",
            )
            return redirect('login')
        tok = t['access_token']
        info = requests.get(
            cfg['info'], headers={'Authorization': f'Bearer {tok}'}, timeout=15
        ).json()
    except (requests.RequestException, KeyError, ValueError) as e:
        log.warning('%s sign-in failed: %s', provider, e)
        messages.error(
            request,
            'Could not reach the provider to complete sign-in. Check the server has internet access.',
        )
        return redirect('login')
    email = (info.get('email') or '').lower()
    if not email or info.get('email_verified') is False:
        messages.error(request, 'Your account has no verified email address.')
        return redirect('login')
    user = U.objects.filter(email__iexact=email).first()
    if user:
        if user.needs_otp:
            messages.error(request, 'Staff accounts must sign in with email and a one-time code.')
            return redirect('login')
        if not user.provider:
            user.provider = provider
            user.save(update_fields=['provider'])
        audit(request, 'auth.social', f'{provider} {email}', user=user)
        return _finish(request, user)
    request.session['oauth_pending'] = {
        'email': email,
        'name': (info.get('name') or email.split('@')[0])[:80],
        'provider': provider,
    }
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
