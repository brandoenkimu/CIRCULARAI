"""SMS alerts through Africa's Talking. Silent no-op unless AT_USERNAME and AT_API_KEY are set; sent in a background thread so pages never wait on it."""

import logging, threading
import requests
from django.conf import settings

log = logging.getLogger(__name__)


def configured():
    return bool(settings.SMS['USERNAME'] and settings.SMS['API_KEY'])


def _post(to, text):
    c = settings.SMS
    host = (
        'api.sandbox.africastalking.com' if c['USERNAME'] == 'sandbox' else 'api.africastalking.com'
    )
    data = {'username': c['USERNAME'], 'to': to, 'message': text[:300]}
    if c['SENDER']:
        data['from'] = c['SENDER']
    try:
        r = requests.post(
            f'https://{host}/version1/messaging',
            data=data,
            headers={'apiKey': c['API_KEY'], 'Accept': 'application/json'},
            timeout=15,
        )
        if r.status_code >= 300:
            log.warning('SMS failed %s %s', r.status_code, r.text[:200])
    except requests.RequestException as e:
        log.warning('SMS error: %s', e)


def send(user, text):
    if not configured() or not getattr(user, 'sms_alerts', False) or not user.phone:
        return False
    threading.Thread(
        target=_post, args=('+' + user.phone.lstrip('+'), f'CircularAI: {text}'), daemon=True
    ).start()
    return True
