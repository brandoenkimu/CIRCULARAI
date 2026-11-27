"""Send phone push notifications through Firebase Cloud Messaging (HTTP v1).

Set FCM_SERVICE_ACCOUNT to the service-account JSON (one line) or to the path of the file.
Without it nothing is sent and nothing breaks. Uses `cryptography` and `requests`, which are already installed.
"""

import base64
import json
import time
from pathlib import Path
import requests
from django.conf import settings
from django.core.cache import cache

SCOPE = 'https://www.googleapis.com/auth/firebase.messaging'
TOKEN_URL = 'https://oauth2.googleapis.com/token'


def _account():
    raw = (settings.FCM_SERVICE_ACCOUNT or '').strip()
    if not raw:
        return None
    try:
        return json.loads(raw if raw.startswith('{') else Path(raw).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def configured():
    return _account() is not None


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode()


def _access_token(acc):
    cached = cache.get('fcm:token')
    if cached:
        return cached
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    now = int(time.time())
    head = _b64(json.dumps({'alg': 'RS256', 'typ': 'JWT'}).encode())
    claims = _b64(
        json.dumps(
            {
                'iss': acc['client_email'],
                'scope': SCOPE,
                'aud': TOKEN_URL,
                'iat': now,
                'exp': now + 3600,
            }
        ).encode()
    )
    key = serialization.load_pem_private_key(acc['private_key'].encode(), password=None)
    sig = key.sign(f'{head}.{claims}'.encode(), padding.PKCS1v15(), hashes.SHA256())
    r = requests.post(
        TOKEN_URL,
        data={
            'grant_type': 'urn:ietf:params:oauth:grant-type:jwt-bearer',
            'assertion': f'{head}.{claims}.{_b64(sig)}',
        },
        timeout=15,
    )
    r.raise_for_status()
    token = r.json()['access_token']
    cache.set('fcm:token', token, 3000)
    return token


def send(user, title, body='', url=''):
    """Push to every phone the user signed in on. Tokens Firebase says are dead are removed."""
    acc = _account()
    if not acc:
        return 0
    from .models import DeviceToken

    tokens = list(DeviceToken.objects.filter(user=user))
    if not tokens:
        return 0
    access = _access_token(acc)
    sent = 0
    for t in tokens:
        r = requests.post(
            f'https://fcm.googleapis.com/v1/projects/{acc["project_id"]}/messages:send',
            headers={'Authorization': f'Bearer {access}'},
            json={
                'message': {
                    'token': t.token,
                    'notification': {'title': title[:100], 'body': body[:200]},
                    'data': {'url': url or ''},
                    'android': {'priority': 'high'},
                }
            },
            timeout=15,
        )
        if r.status_code == 200:
            sent += 1
        elif r.status_code in (400, 404) and (
            'UNREGISTERED' in r.text or 'INVALID_ARGUMENT' in r.text
        ):
            t.delete()
    return sent
