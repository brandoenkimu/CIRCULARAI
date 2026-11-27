"""Web-push notifications (VAPID) and WhatsApp messages. Both are optional: without keys they do nothing."""

import json
import logging
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from .models import PushSubscription

log = logging.getLogger(__name__)


def push_configured():
    return bool(settings.VAPID['private'] and settings.VAPID['public'])


def whatsapp_configured():
    return bool(settings.WHATSAPP['token'] and settings.WHATSAPP['phone_id'])


def send_push(user, title, body='', url='/'):
    """Send to every device the user subscribed. Dead subscriptions (404/410) are removed."""
    if not push_configured():
        return 0
    try:
        from pywebpush import WebPushException, webpush
    except ImportError:
        return 0
    payload = json.dumps({'title': title, 'body': body, 'url': url})
    sent = 0
    for sub in user.push_subscriptions.all():
        try:
            webpush(
                subscription_info={
                    'endpoint': sub.endpoint,
                    'keys': {'p256dh': sub.p256dh, 'auth': sub.auth},
                },
                data=payload,
                vapid_private_key=settings.VAPID['private'],
                vapid_claims={'sub': settings.VAPID['subject']},
                timeout=8,
            )
            sent += 1
        except WebPushException as e:
            if getattr(e.response, 'status_code', None) in (404, 410):
                sub.delete()
            else:
                log.warning('Push failed for %s: %s', user.pk, e)
        except Exception as e:  # network trouble must never break the action that caused the alert
            log.warning('Push error for %s: %s', user.pk, e)
    return sent


def send_whatsapp(user, text):
    """WhatsApp Cloud API text message to the user's phone, if they opted in.
    Meta only allows free text inside a 24-hour window after the user last wrote to you;
    outside it you need an approved message template (see docs/RUNBOOK.md)."""
    if not (whatsapp_configured() and getattr(user, 'whatsapp_alerts', False) and user.phone):
        return False
    try:
        import requests

        r = requests.post(
            f"https://graph.facebook.com/v20.0/{settings.WHATSAPP['phone_id']}/messages",
            headers={'Authorization': f"Bearer {settings.WHATSAPP['token']}"},
            json={
                'messaging_product': 'whatsapp',
                'to': user.phone,
                'type': 'text',
                'text': {'body': text[:900]},
            },
            timeout=8,
        )
        return r.ok
    except Exception as e:
        log.warning('WhatsApp error for %s: %s', user.pk, e)
        return False


def public_key(request):
    return JsonResponse({'key': settings.VAPID['public'], 'enabled': push_configured()})


@login_required
@require_POST
def subscribe(request):
    try:
        data = json.loads(request.body)
        endpoint, keys = data['endpoint'], data['keys']
        if not endpoint.startswith('https://'):
            raise ValueError
        PushSubscription.objects.update_or_create(
            endpoint=endpoint,
            defaults={'user': request.user, 'p256dh': keys['p256dh'], 'auth': keys['auth']},
        )
    except (ValueError, KeyError, TypeError):
        return JsonResponse({'error': 'Bad subscription.'}, status=400)
    return JsonResponse({'ok': True})
