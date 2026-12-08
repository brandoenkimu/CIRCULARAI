"""Sign in, sign up, profile, app settings data, privacy and notifications."""

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db.models import Count, Q
from django.http import JsonResponse
from django.utils import timezone
from apps.accounts.forms import SignupForm
from apps.accounts.models import AREAS, STAFF_ROLES, LoginAttempt, normalise_phone
from apps.core.audit import audit
from apps.core.models import Notification
from apps.marketplace.models import Listing, Material, Order
from . import ser
from .core import data, endpoint, err
from .models import ApiToken

U = get_user_model()
SELF_ROLES = ['generator', 'collector', 'buyer', 'manufacturer']


def _locked(key):
    since = timezone.now() - timezone.timedelta(seconds=settings.LOGIN_LOCK_SECONDS)
    return (
        LoginAttempt.objects.filter(ident=key, created__gte=since).count()
        >= settings.LOGIN_MAX_FAILURES
    )


@endpoint('POST', auth=False, rate=('login', 20, 60))
def login(request):
    """Email or phone + password. Staff accounts use the website (they need an emailed code)."""
    d = data(request)
    ident, pw = str(d.get('ident', '')).strip(), str(d.get('password', ''))
    if '@' not in ident:
        ident = normalise_phone(ident) or ident
    key = ident.lower()
    if _locked(key):
        audit(request, 'api.locked', key)
        return err('Too many attempts. Try again in 15 minutes.', 429)
    u = authenticate(request, username=ident, password=pw)
    if u is None:
        LoginAttempt.objects.create(ident=key)
        audit(request, 'api.login_failed', key)
        return err('Incorrect email/phone or password.', 401)
    if u.role in STAFF_ROLES:
        return err('Staff accounts sign in on the website.', 403)
    LoginAttempt.objects.filter(ident__in=[u.email, u.phone]).delete()
    token = ApiToken.issue(u, str(d.get('device', '')))
    audit(request, 'api.login', u.email, user=u)
    return JsonResponse({'token': token, 'user': ser.user(u)})


@endpoint('POST', auth=False, rate=('signup', 10, 3600))
def signup(request):
    d = data(request)
    f = SignupForm({**d, 'terms': d.get('terms') in (True, 'true', 'on', '1', 1)})
    if not f.is_valid():
        errors = {k: v[0] for k, v in f.errors.items()}
        return err(next(iter(errors.values())), 400, fields=errors)
    c = f.cleaned_data
    if c['role'] not in SELF_ROLES:
        return err('Choose a valid account type.', 400)
    u = U.objects.create_user(
        c['email'],
        c['password'],
        name=c['name'],
        phone=c['phone'],
        role=c['role'],
        area=c['area'] or 'Kerugoya',
        terms_accepted_at=timezone.now(),
    )
    audit(request, 'api.signup', f'{u.email} as {u.role}', user=u)
    from apps.accounts.recovery import send_verification

    send_verification(u)
    return JsonResponse({'token': ApiToken.issue(u, str(d.get('device', ''))), 'user': ser.user(u)})


@endpoint('POST', staff='any')
def logout(request):
    request.token.delete()
    return JsonResponse({'ok': True})


@endpoint('POST', rate=('resend', 3, 600))
def resend_verification(request):
    from apps.accounts.recovery import send_verification

    if not request.user.email_verified:
        send_verification(request.user)
    return JsonResponse({'ok': True})


@endpoint('GET', 'PATCH', staff='any')
def me(request):
    u = request.user
    if request.method == 'PATCH':
        d = data(request)
        if 'name' in d:
            name = str(d['name']).strip()
            if len(name) < 3:
                return err('Enter your full name.')
            u.name = name[:80]
        if 'phone' in d:
            p = normalise_phone(str(d['phone']))
            if d['phone'] and not p:
                return err('Enter a valid Kenyan phone number.')
            if p and U.objects.filter(phone=p).exclude(pk=u.pk).exists():
                return err('This phone number is already registered.')
            u.phone = p
        if 'area' in d:
            if d['area'] not in AREAS:
                return err('Unknown area.')
            u.area = d['area']
        try:
            if d.get('lat') not in (None, '') and d.get('lon') not in (None, ''):
                la, lo = float(d['lat']), float(d['lon'])
                if -90 <= la <= 90 and -180 <= lo <= 180:
                    u.lat, u.lon = la, lo
        except (TypeError, ValueError):
            return err('Bad position.')
        for k in ('sms_alerts', 'whatsapp_alerts'):
            if k in d:
                setattr(u, k, d[k] in (True, 'true', '1', 1, 'on'))
        u.save()
        audit(request, 'api.profile', u.email)
    return JsonResponse({'user': ser.user(u)})


@endpoint('POST', rate=('password', 5, 600), staff='any')
def change_password(request):
    d = data(request)
    u = request.user
    if not u.check_password(str(d.get('current', ''))):
        return err('Your current password is wrong.', 403)
    try:
        validate_password(str(d.get('new', '')), u)
    except ValidationError as e:
        return err(e.messages[0])
    u.set_password(d['new'])
    u.save()
    ApiToken.objects.filter(user=u).exclude(pk=request.token.pk).delete()  # sign out other phones
    audit(request, 'api.password_changed', u.email)
    return JsonResponse({'ok': True})


@endpoint('POST', roles=SELF_ROLES, rate=('delete', 3, 3600))
def delete_account(request):
    """Same rules as the website: password required, nothing may be owed to you, personal data is removed."""
    from apps.chat.models import Message
    from apps.payments import ledger

    u = request.user
    if not u.check_password(str(data(request).get('password', ''))):
        return err('Wrong password.', 403)
    owed = ledger.balances(u)['owed']
    if owed:
        return err(f'KES {owed} is still owed to you. Withdraw it first.', 409)
    audit(request, 'api.account_deleted', u.email)
    u.notifications.all().delete()
    u.push_subscriptions.all().delete()
    u.api_tokens.all().delete()
    Message.objects.filter(sender=u).update(body='', deleted=True)
    u.name, u.phone, u.lat, u.lon = 'Deleted user', '', None, None
    u.email = f'deleted-{u.pk}@deleted.invalid'
    u.is_active = u.whatsapp_alerts = u.sms_alerts = False
    u.set_unusable_password()
    u.save()
    return JsonResponse({'ok': True})


@endpoint('GET', auth=False)
def meta(request):
    """Static choices the app needs before sign-in (areas, materials, account types)."""
    return JsonResponse(
        {
            'areas': AREAS,
            'roles': SELF_ROLES,
            'materials': [ser.material(m) for m in Material.objects.all()],
            'tariff': settings.TARIFF,
            'platform_fee': settings.PLATFORM_FEE,
            'mpesa': __import__('apps.payments.daraja', fromlist=['x']).configured(),
            'social': __import__('apps.accounts.oauth', fromlist=['x']).enabled(),
        }
    )


@endpoint('GET')
def dashboard(request):
    from apps.chat.models import Message
    from apps.logistics.models import Pickup
    from apps.payments import ledger

    u = request.user
    out = {
        'unread_messages': Message.objects.filter(conversation__in=_convs(u), read=False)
        .exclude(sender=u)
        .count(),
        'unread_notifications': u.notifications.filter(read=False).count(),
        'scans': u.scans.count(),
        'wallet': ledger.balances(u),
    }
    if u.role == 'generator':
        out['open_listings'] = Listing.objects.filter(owner=u, status='open').count()
        out['pickups_active'] = Pickup.objects.filter(
            generator=u, status__in=['requested', 'scheduled', 'collected']
        ).count()
        out['orders_received'] = Order.objects.filter(listing__owner=u).count()
    elif u.role == 'collector':
        out['jobs_today'] = Pickup.objects.filter(
            collector=u, status__in=['scheduled', 'collected']
        ).count()
        out['delivered'] = Pickup.objects.filter(collector=u, status='delivered').count()
    else:
        out['orders_pending'] = Order.objects.filter(buyer=u, status='pending').count()
        out['orders_total'] = Order.objects.filter(buyer=u).count()
    if u.role != 'generator':  # buyers, firms and collectors plan around next month's expected supply
        from apps.core import analytics

        out['outlook'] = analytics.outlook('areas' if u.role == 'collector' else 'materials')
    return JsonResponse(out)


def _convs(u):
    from apps.chat.models import Conversation

    return Conversation.objects.filter(Q(user_a=u) | Q(user_b=u))


@endpoint('GET', staff='any')
def notifications(request):
    rows = request.user.notifications.all()[:60]
    return JsonResponse({'items': [ser.notification(n) for n in rows]})


@endpoint('POST', staff='any')
def notifications_read(request):
    """Mark one notification (body {"id": n}) or, with no id, all of them as read."""
    rows = request.user.notifications.filter(read=False)
    one = str(data(request).get('id', '')).strip()
    if one.isdigit():
        rows = rows.filter(pk=int(one))
    rows.update(read=True)
    return JsonResponse({'ok': True})


@endpoint('GET')
def export(request):
    """A copy of the user's own records (same data as the website's download)."""
    from apps.accounts.privacy import export_data

    return export_data(request)
