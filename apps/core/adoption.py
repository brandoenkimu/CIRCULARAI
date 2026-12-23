"""How many members use the app: sign-ups, installs, weekly activity, first scans, and gentle reminders."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Count, Max
from django.db.models.functions import TruncDate
from django.utils import timezone

MEMBER_ROLES = ('generator', 'collector', 'buyer', 'manufacturer')
REMIND_AFTER_DAYS = 2  # a new member is left alone this long
REMIND_EVERY_DAYS = 7  # at most one nudge a week
REMIND_MAX = 3  # and three in total, then we stop


def members():
    return get_user_model().objects.filter(role__in=MEMBER_ROLES, is_active=True, is_demo=False)


def stats():
    from apps.api.models import AppInstall
    from apps.marketplace.models import Listing
    from apps.ml.models import ScanRecord

    now = timezone.now()
    m = members()
    total = m.count()
    week, month = now - timedelta(days=7), now - timedelta(days=30)
    installed_ids = set(AppInstall.objects.filter(user__in=m).values_list('user_id', flat=True))
    by_platform = {
        r['platform']: r['n']
        for r in AppInstall.objects.filter(user__in=m).values('platform').annotate(n=Count('user', distinct=True))
    }
    scanned_ids = set(ScanRecord.objects.filter(user__in=m).values_list('user_id', flat=True))
    listed_ids = set(Listing.objects.filter(owner__in=m).values_list('owner_id', flat=True))
    pct = lambda n: round(100 * n / total) if total else 0
    series = {
        r['d']: r['n']
        for r in m.filter(date_joined__gte=now - timedelta(days=29))
        .annotate(d=TruncDate('date_joined'))
        .values('d')
        .annotate(n=Count('id'))
    }
    days = [(now - timedelta(days=i)).date() for i in range(29, -1, -1)]
    return {
        'members': total,
        'signups_7d': m.filter(date_joined__gte=week).count(),
        'signups_30d': m.filter(date_joined__gte=month).count(),
        'installed': len(installed_ids),
        'installed_pct': pct(len(installed_ids)),
        'android': by_platform.get('android', 0),
        'ios': by_platform.get('ios', 0),
        'web_app': by_platform.get('web', 0),
        'not_installed': total - len(installed_ids),
        'active_7d': m.filter(last_seen__gte=week).count(),
        'active_7d_pct': pct(m.filter(last_seen__gte=week).count()),
        'scanned': len(scanned_ids),
        'scanned_pct': pct(len(scanned_ids)),
        'listed': len(listed_ids),
        'listed_pct': pct(len(listed_ids)),
        'daily': [{'day': d.isoformat(), 'n': series.get(d, 0)} for d in days],
        'funnel': [
            ('Signed up', total),
            ('Installed the app', len(installed_ids)),
            ('Scanned an item', len(scanned_ids)),
            ('Listed an item', len(listed_ids)),
        ],
    }


def install_map(users):
    """{user_id: 'Android 1.0.0'} for the given users, newest install wins. Used on the member list."""
    from apps.api.models import AppInstall

    out = {}
    for a in AppInstall.objects.filter(user__in=users).order_by('last_seen'):
        label = {'android': 'Android', 'ios': 'iPhone', 'web': 'Web app'}.get(a.platform, a.platform)
        out[a.user_id] = f'{label} {a.app_version}'.strip()
    return out


def send_reminders(dry_run=False):
    """Nudge members who signed up but never installed the app, or installed it but never scanned.
    Returns {'install': n, 'scan': n}. In-app and phone push only (no SMS), at most one a week and three in total."""
    from apps.api.models import AppInstall
    from apps.ml.models import ScanRecord
    from .audit import notify
    from .models import AdoptionReminder

    now = timezone.now()
    old_enough = now - timedelta(days=REMIND_AFTER_DAYS)
    again = now - timedelta(days=REMIND_EVERY_DAYS)
    installed = set(AppInstall.objects.values_list('user_id', flat=True))
    scanned = set(ScanRecord.objects.values_list('user_id', flat=True))
    sent = {'install': 0, 'scan': 0}
    for u in members().filter(date_joined__lte=old_enough):
        if u.pk in installed and u.pk in scanned:
            continue
        past = list(AdoptionReminder.objects.filter(user=u).values_list('created', flat=True))
        if len(past) >= REMIND_MAX or any(c >= again for c in past):
            continue
        if u.pk not in installed:
            kind, title, body, url = (
                'install',
                'Get the CircularAI app',
                'Install it on your phone to scan waste in seconds and get alerts.',
                '/#get-app',
            )
        else:
            kind, title, body, url = (
                'scan',
                'Scan your first item',
                'Point your camera at a piece of waste and see what it is worth.',
                '/scan/',
            )
        if not dry_run:
            notify(u, title, body, url, sms=False)
            AdoptionReminder.objects.create(user=u, kind=kind)
        sent[kind] += 1
    return sent


ONLINE_MINUTES = 6  # the app reports about every 4 minutes while it is open


def _vt(v):
    try:
        return tuple(int(x) for x in str(v).strip().split('+')[0].split('.')[:3])
    except ValueError:
        return (0,)


def latest_versions():
    """{'android': '1.2.0', 'ios': ...}: the newest version per platform (App release in admin, else the settings value)."""
    from django.conf import settings

    from apps.api.models import AppRelease

    out = {r.platform: r.version for r in AppRelease.objects.all()}
    for p in ('android', 'ios'):
        out.setdefault(p, settings.APP_VERSION or '')
    return out


def app_users(status='', platform='', outdated=''):
    """Everyone who has opened the app (or the home-screen website), with what they run and when they last used it.
    status: online / today / week / idle.  outdated: 'yes' for people on an old version.
    Returns (summary, rows) where rows are dicts ready for a table or an export."""
    from apps.api.models import AppInstall

    now = timezone.now()
    latest = latest_versions()
    rows = []
    for a in AppInstall.objects.select_related('user').order_by('-last_seen'):
        u = a.user
        if not u.is_active or u.is_demo:
            continue
        age = now - a.last_seen
        st = 'online' if age <= timedelta(minutes=ONLINE_MINUTES) else 'today' if age <= timedelta(days=1) else 'week' if age <= timedelta(days=7) else 'idle'
        newest = latest.get(a.platform, '')
        old = bool(a.platform in ('android', 'ios') and newest and a.app_version and _vt(a.app_version) < _vt(newest))
        rows.append(
            {
                'user': u, 'name': u.name, 'email': u.email, 'role': u.get_role_display(), 'platform': a.platform,
                'label': {'android': 'Android app', 'ios': 'iPhone app', 'web': 'Home-screen website'}.get(a.platform, a.platform),
                'version': a.app_version if a.platform != 'web' else '', 'latest': newest if a.platform != 'web' else '',
                'outdated': old, 'status': st, 'first_seen': a.first_seen, 'last_seen': a.last_seen,
            }
        )
    summary = {
        'installs': len(rows),
        'people': len({r['user'].pk for r in rows}),
        'online': sum(r['status'] == 'online' for r in rows),
        'today': sum(r['status'] in ('online', 'today') for r in rows),
        'week': sum(r['status'] in ('online', 'today', 'week') for r in rows),
        'idle': sum(r['status'] == 'idle' for r in rows),
        'outdated': sum(r['outdated'] for r in rows),
        'current': sum(not r['outdated'] and r['platform'] != 'web' for r in rows),
        'latest': latest,
        'never': members().exclude(pk__in=AppInstall.objects.values('user_id')).count(),
    }
    if status:
        rows = [r for r in rows if r['status'] == status or (status == 'today' and r['status'] == 'online')]
    if platform:
        rows = [r for r in rows if r['platform'] == platform]
    if outdated == 'yes':
        rows = [r for r in rows if r['outdated']]
    return summary, rows
