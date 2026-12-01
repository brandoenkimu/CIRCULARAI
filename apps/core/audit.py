"""audit(request, action, detail) appends to a hash-chained log; verify_chain() detects edits."""

from django.core.cache import cache
from django.db import transaction
from .models import AuditLog

CHAIN_CACHE_KEY = 'audit-chain-result'
CHAIN_CACHE_SECONDS = 300
BATCH = 2000


def _ip(request):
    if request is None:
        return None
    return (
        request.META.get('HTTP_X_FORWARDED_FOR', request.META.get('REMOTE_ADDR', ''))
        .split(',')[0]
        .strip()
        or None
    )


@transaction.atomic
def audit(request, action, detail='', user=None):
    u = user or (request.user if request is not None and request.user.is_authenticated else None)
    last = AuditLog.objects.select_for_update().order_by('-id').first()
    a = AuditLog(
        actor=u.email if u else 'guest',
        role=u.role if u else 'guest',
        action=action,
        detail=detail[:300],
        ip=_ip(request),
        prev_hash=last.hash if last else '',
    )
    from django.utils import timezone

    a.created = timezone.now()
    a.hash = a.compute()
    a.save()
    return a


def verify_chain():
    """Returns (ok, first_bad_id). Recomputes every hash in order, in batches so memory stays flat."""
    prev, last_id = '', 0
    while True:
        batch = list(AuditLog.objects.filter(id__gt=last_id).order_by('id')[:BATCH])
        if not batch:
            return True, None
        for a in batch:
            if a.prev_hash != prev or a.compute() != a.hash:
                return False, a.id
            prev = a.hash
        last_id = batch[-1].id


def verify_chain_cached():
    """Same answer as verify_chain(), reused for a few minutes so page loads stay fast."""
    result = cache.get(CHAIN_CACHE_KEY)
    if result is None:
        result = verify_chain()
        cache.set(CHAIN_CACHE_KEY, result, CHAIN_CACHE_SECONDS)
    return result


KINDS = [
    ('/chat/', 'message'),
    ('/product-orders/', 'order'),
    ('/orders/', 'order'),
    ('/marketplace/', 'order'),
    ('/pickups/', 'pickup'),
    ('/wallet/', 'payment'),
    ('/payments/', 'payment'),
    ('/tickets/', 'ticket'),
    ('/console/disputes/', 'dispute'),
    ('/hr/', 'staff'),
    ('/staff/', 'staff'),
    ('/console/', 'admin'),
]


def kind_of(url):
    """What a notification is about, worked out from the page it opens. No link means a system update."""
    for prefix, kind in KINDS:
        if (url or '').startswith(prefix):
            return kind
    return 'system'


def _deliver(user, title, body, url, sms=True):
    """Every channel except the database row: live tab, SMS, web push, WhatsApp and phone push."""
    try:
        from asgiref.sync import async_to_sync
        from channels.layers import get_channel_layer

        async_to_sync(get_channel_layer().group_send)(
            f'user_{user.pk}',
            {'type': 'push', 'kind': 'notify', 'title': title, 'body': body, 'url': url},
        )
    except Exception:
        pass
    if sms:
        try:
            from . import sms as sms_mod

            sms_mod.send(user, f'{title}. {body}'.strip())
        except Exception:
            pass
    try:
        from . import push

        push.send_push(user, title, body, url or '/notifications/')
        push.send_whatsapp(user, f'{title}. {body}'.strip())
    except Exception:
        pass
    try:
        from apps.api import fcm

        fcm.send(user, title, body, url)
    except Exception:
        pass


def notify(user, title, body='', url=''):
    """Store a notification and send it on every channel the user has (tab, SMS, push, WhatsApp, phone)."""
    from .models import Notification

    n = Notification.objects.create(user=user, title=title, body=body, url=url)
    _deliver(user, title, body, url)
    return n


def broadcast(users, title, body='', url='', seconds=20):
    """An admin update to many people. One bulk insert for the in-app list, then push / WhatsApp / phone
    alerts for as long as `seconds` allow (no SMS, to keep costs down). Returns how many were reached."""
    import time
    from .models import Notification

    users = list(users)
    Notification.objects.bulk_create(
        [Notification(user=u, title=title[:120], body=body[:300], url=url[:200]) for u in users]
    )
    stop = time.monotonic() + seconds
    for u in users:
        if time.monotonic() > stop:
            break
        _deliver(u, title, body, url, sms=False)
    return len(users)