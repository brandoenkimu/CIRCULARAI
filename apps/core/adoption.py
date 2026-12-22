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
