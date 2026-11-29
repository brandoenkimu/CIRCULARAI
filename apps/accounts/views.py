"""Login (email or phone) with lockout, staff one-time code, signup, logout, profile."""

import hashlib
import secrets
import time
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import (
    authenticate,
    login,
    logout,
    get_user_model,
    update_session_auth_hash,
)
from django.contrib.auth.forms import PasswordChangeForm, SetPasswordForm
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from apps.core.audit import audit
from .emails import build
from .forms import SignupForm, ProfileForm
from .models import LoginAttempt, normalise_phone

U = get_user_model()
CARDS = [
    ('6', 'material classes recognised from a photo', 'bottle'),
    ('4', 'factors in every buyer match score', 'chart'),
    ('100%', 'of admin actions written to a tamper-evident audit log', 'shield'),
    ('5', 'roles, each with its own workspace', 'truck'),
]
DEMO = [
    ('amina@circularai.app', 'Generator'),
    ('kevin@circularai.app', 'Collector'),
    ('greenloop@circularai.app', 'Buyer'),
    ('help@circularai.app', 'Support'),
    ('admin@circularai.app', 'Admin'),
]


def _prov():
    from .oauth import enabled

    return enabled()


ROLE_HOME = {
    'generator': 'dash-generator',
    'collector': 'dash-collector',
    'buyer': 'dash-buyer',
    'manufacturer': 'dash-manufacturer',
    'support': 'dash-support',
    'developer': 'staff-portal',
    'maintenance': 'staff-portal',
    'analyst': 'staff-portal',
    'hr': 'staff-portal',
    'admin': 'admin-overview',
}


def _next(request, user):
    n = request.POST.get('next') or request.GET.get('next') or ''
    return (
        n if n and url_has_allowed_host_and_scheme(n, allowed_hosts={request.get_host()}) else None
    )


def _locked(ident):
    since = timezone.now() - timedelta(seconds=settings.LOGIN_LOCK_SECONDS)
    return (
        LoginAttempt.objects.filter(ident=ident, created__gte=since).count()
        >= settings.LOGIN_MAX_FAILURES
    )


def _finish(request, user):
    login(request, user, backend='apps.accounts.backends.EmailOrPhoneBackend')
    request.session['last_seen'] = time.time()
    LoginAttempt.objects.filter(ident__in=[user.email, user.phone]).delete()
    audit(request, 'auth.login', user.email, user=user)
    return redirect(_next(request, user) or ROLE_HOME[user.role])


def _send_otp_email(user, code, footnote):
    """Send a sign-in code as a branded HTML email with a plain-text fallback."""
    from .recovery import mail_ok

    text, html = build(
        'Your sign-in code',
        ['Use this one-time code to finish signing in to CircularAI.'],
        code=code,
        footnote=footnote,
        alert={
            'title': "Didn't try to sign in?",
            'text': (
                'Someone else may know your password. Change it now so they cannot '
                'sign in again, and make sure your email account is also secure.'
            ),
            'label': 'Change my password',
            'url': f'{settings.SITE_URL}/forgot/',
        },
    )
    return mail_ok(user.email, 'Your CircularAI sign-in code', text, html)


def login_view(request):
    if request.user.is_authenticated:
        return redirect(ROLE_HOME[request.user.role])
    ctx = {'mode': request.POST.get('mode', 'email')}
    if request.method == 'POST':
        ident = request.POST.get('ident', '').strip()
        pw = request.POST.get('password', '')
        if ctx['mode'] == 'phone':
            ident = normalise_phone(ident) or ident
        key = ident.lower()
        if _locked(key):
            ctx['error'] = 'Too many attempts. Try again in 15 minutes.'
            audit(request, 'auth.locked', key)
        else:
            user = authenticate(request, username=ident, password=pw)
            if user is None:
                LoginAttempt.objects.create(ident=key)
                audit(request, 'auth.failed', key)
                ctx['error'] = 'Incorrect email/phone or password.'
            elif user.needs_otp:
                code = f'{secrets.randbelow(10**6):06d}'
                request.session['otp'] = {
                    'uid': user.pk,
                    'h': hashlib.sha256(code.encode()).hexdigest(),
                    'exp': time.time() + 300,
                    'tries': 3,
                    'sent': time.time(),
                    'next': _next(request, user) or '',
                }
                sent = _send_otp_email(
                    user,
                    code,
                    footnote='It expires in 5 minutes. If this was not you, change your password.',
                )
                if settings.SHOW_DEMO_LOGINS:
                    messages.info(request, f'Developer mode code: {code}')
                elif not sent:
                    request.session.pop('otp', None)
                    ctx['error'] = (
                        'We could not send the code to your email right now. Try again, or contact an administrator.'
                    )
                    return render(
                        request,
                        'accounts/login.html',
                        {
                            **ctx,
                            'next': request.GET.get('next', ''),
                            'cards': CARDS,
                            'debug': settings.SHOW_DEMO_LOGINS,
                            'demo': DEMO,
                            'providers': _prov(),
                        },
                    )
                request.session['otp_sent'] = user.email
                return redirect('otp')
            else:
                return _finish(request, user)
    ctx.update(
        next=request.GET.get('next', ''),
        cards=CARDS,
        debug=settings.SHOW_DEMO_LOGINS,
        demo=DEMO,
        providers=_prov(),
    )
    return render(request, 'accounts/login.html', ctx)


def otp_view(request):
    o = request.session.get('otp')
    if not o:
        return redirect('login')
    error = ''
    if request.method == 'POST':
        code = ''.join(request.POST.getlist('d')) or request.POST.get('code', '')
        if time.time() > o['exp']:
            error = 'This code has expired. Sign in again.'
            request.session.pop('otp')
        elif secrets.compare_digest(hashlib.sha256(code.encode()).hexdigest(), o['h']):
            user = U.objects.get(pk=o['uid'])
            request.session.pop('otp')
            return _finish(request, user)
        else:
            o['tries'] -= 1
            request.session['otp'] = o
            error = f"That code is not right. {max(o['tries'], 0)} tries left."
            audit(request, 'auth.otp_failed', str(o['uid']))
            if o['tries'] <= 0:
                request.session.pop('otp')
                return redirect('login')
    return render(
        request,
        'accounts/otp.html',
        {'error': error, 'email_hint': _mask(request.session.get('otp_sent', ''))},
    )


def _mask(e):
    n, _, d = e.partition('@')
    return (n[:2] + '***@' + d) if d else ''


@require_POST
def otp_resend(request):
    o = request.session.get('otp')
    if not o:
        return redirect('login')
    if time.time() - o.get('sent', 0) < 30:
        messages.info(request, 'Please wait a few seconds before asking for another code.')
        return redirect('otp')
    user = U.objects.filter(pk=o['uid']).first()
    if user:
        code = f'{secrets.randbelow(10**6):06d}'
        o.update(
            h=hashlib.sha256(code.encode()).hexdigest(),
            exp=time.time() + 300,
            tries=3,
            sent=time.time(),
        )
        request.session['otp'] = o
        ok = _send_otp_email(user, code, footnote='It expires in 5 minutes.')
        if settings.SHOW_DEMO_LOGINS:
            messages.info(request, f'Developer mode code: {code}')
        (
            messages.success(request, 'A new code was sent.')
            if ok
            else messages.error(request, 'Could not send the email. Try again shortly.')
        )
    return redirect('otp')


def signup_view(request):
    if request.user.is_authenticated:
        return redirect(ROLE_HOME[request.user.role])
    f = SignupForm(request.POST or None)
    if request.method == 'POST' and f.is_valid():
        d = f.cleaned_data
        user = U.objects.create_user(
            d['email'],
            d['password'],
            name=d['name'],
            phone=d['phone'],
            role=d['role'],
            area=d['area'] or 'Kerugoya',
            terms_accepted_at=timezone.now(),
        )
        audit(request, 'auth.signup', f"{user.email} as {user.role}", user=user)
        from .recovery import send_verification

        send_verification(user)
        return _finish(request, user)
    return render(
        request,
        'accounts/signup.html',
        {
            'form': f,
            'cards': CARDS,
            'providers': _prov(),
            'roles3': [
                ('generator', 'Waste generator', 'bin'),
                ('collector', 'Collector', 'truck'),
                ('buyer', 'Recycler or buyer', 'chart'),
                ('manufacturer', 'Manufacturer or firm', 'cpu'),
            ],
        },
    )


@require_POST
def logout_view(request):
    audit(request, 'auth.logout', request.user.email if request.user.is_authenticated else '')
    logout(request)
    return redirect('home')


@login_required
def profile_view(request):
    f = ProfileForm(request.POST or None, instance=request.user, prefix='p')
    if request.method == 'POST' and 'save_profile' in request.POST and f.is_valid():
        f.save()
        audit(request, 'profile.updated', request.user.email)
        messages.success(request, 'Profile saved.')
        return redirect('profile')
    has_pw = request.user.has_usable_password()
    Form = PasswordChangeForm if has_pw else SetPasswordForm
    pw = Form(request.user, request.POST or None, prefix='w')
    for fld in pw.fields.values():
        fld.widget.attrs.update({'class': 'form-control', 'autocomplete': 'new-password'})
    if has_pw:
        pw.fields['old_password'].widget.attrs['autocomplete'] = 'current-password'
    if request.method == 'POST' and 'change_password' in request.POST:
        if pw.is_valid():
            pw.save()
            update_session_auth_hash(
                request, pw.user
            )  # keep this session signed in, invalidate others
            audit(request, 'auth.password_changed', request.user.email)
            messages.success(request, 'Password updated.')
            return redirect('profile')
        audit(request, 'auth.password_change_failed', request.user.email)
    return render(
        request,
        'accounts/profile.html',
        {
            'form': f,
            'pw': pw,
            'has_pw': has_pw,
            'rules': [
                ('len', '8+ characters'),
                ('case', 'Upper and lower case'),
                ('num', 'A number'),
                ('sym', 'A symbol'),
            ],
        },
    )