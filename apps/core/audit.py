"""audit(request, action, detail) appends to a hash-chained log; verify_chain() detects edits."""

from django.db import transaction
from .models import AuditLog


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
    """Returns (ok, first_bad_id). Recomputes every hash in order."""
    prev = ''
    for a in AuditLog.objects.order_by('id'):
        if a.prev_hash != prev or a.compute() != a.hash:
            return False, a.id
        prev = a.hash
    return True, None


def notify(user, title, body='', url=''):
    """Store a notification and push it to the user's open browser tabs over WebSocket."""
    from .models import Notification

    n = Notification.objects.create(user=user, title=title, body=body, url=url)
    try:
        from asgiref.sync import async_to_sync
        from channels.layers import get_channel_layer

        async_to_sync(get_channel_layer().group_send)(
            f'user_{user.pk}',
            {'type': 'push', 'kind': 'notify', 'title': title, 'body': body, 'url': url},
        )
    except Exception:
        pass
    try:
        from . import sms

        sms.send(user, f'{title}. {body}'.strip())
    except Exception:
        pass
    try:
        from . import push

        push.send_push(user, title, body, url or '/')
        push.send_whatsapp(user, f'{title}. {body}'.strip())
    except Exception:
        pass
    try:
        from apps.api import fcm

        fcm.send(user, title, body, url)
    except Exception:
        pass
    return n
