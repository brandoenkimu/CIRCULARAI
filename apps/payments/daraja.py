"""Minimal Safaricom Daraja client: OAuth token, STK Push (Lipa na M-Pesa Online), STK Query.
Docs: https://developer.safaricom.co.ke/APIs/MpesaExpressSimulate
Sandbox base: https://sandbox.safaricom.co.ke   Production: https://api.safaricom.co.ke
"""

import base64, time
import requests
from django.conf import settings

BASES = {'sandbox': 'https://sandbox.safaricom.co.ke', 'production': 'https://api.safaricom.co.ke'}


class DarajaError(Exception):
    pass


def _cfg():
    return settings.MPESA


def _base():
    return BASES.get(_cfg()['ENV'], BASES['sandbox'])


_token = {'v': None, 'exp': 0}


def configured():
    c = _cfg()
    return all(
        [c['CONSUMER_KEY'], c['CONSUMER_SECRET'], c['SHORTCODE'], c['PASSKEY'], c['CALLBACK_BASE']]
    )


def access_token():
    """OAuth2 client-credentials token, cached until ~60 s before expiry."""
    if _token['v'] and time.time() < _token['exp']:
        return _token['v']
    c = _cfg()
    try:
        r = requests.get(
            f'{_base()}/oauth/v1/generate?grant_type=client_credentials',
            auth=(c['CONSUMER_KEY'], c['CONSUMER_SECRET']),
            timeout=15,
        )
        r.raise_for_status()
        j = r.json()
    except (requests.RequestException, ValueError) as e:
        raise DarajaError(f'Could not get M-Pesa token: {e}')
    _token.update(v=j['access_token'], exp=time.time() + int(j.get('expires_in', 3599)) - 60)
    return _token['v']


def _password(ts):
    c = _cfg()
    return base64.b64encode(f"{c['SHORTCODE']}{c['PASSKEY']}{ts}".encode()).decode()


def stk_push(phone, amount, account_ref, description='CircularAI order'):
    """Ask Daraja to prompt the customer's phone for their M-Pesa PIN. Returns Daraja's JSON response."""
    c = _cfg()
    ts = time.strftime('%Y%m%d%H%M%S')
    body = {
        'BusinessShortCode': c['SHORTCODE'],
        'Password': _password(ts),
        'Timestamp': ts,
        'TransactionType': 'CustomerPayBillOnline',
        'Amount': int(amount),
        'PartyA': phone,
        'PartyB': c['SHORTCODE'],
        'PhoneNumber': phone,
        'CallBackURL': f"{c['CALLBACK_BASE']}/payments/mpesa/callback/{c['CALLBACK_SECRET']}/",
        'AccountReference': account_ref[:12],
        'TransactionDesc': description[:13],
    }
    try:
        r = requests.post(
            f'{_base()}/mpesa/stkpush/v1/processrequest',
            json=body,
            headers={'Authorization': f'Bearer {access_token()}'},
            timeout=20,
        )
        j = r.json()
    except (requests.RequestException, ValueError) as e:
        raise DarajaError(f'M-Pesa request failed: {e}')
    if j.get('ResponseCode') != '0':
        raise DarajaError(
            j.get('errorMessage') or j.get('ResponseDescription') or 'M-Pesa rejected the request'
        )
    return j


def stk_query(checkout_request_id):
    """Ask Daraja for the outcome (used when the callback never arrives)."""
    c = _cfg()
    ts = time.strftime('%Y%m%d%H%M%S')
    body = {
        'BusinessShortCode': c['SHORTCODE'],
        'Password': _password(ts),
        'Timestamp': ts,
        'CheckoutRequestID': checkout_request_id,
    }
    try:
        r = requests.post(
            f'{_base()}/mpesa/stkpushquery/v1/query',
            json=body,
            headers={'Authorization': f'Bearer {access_token()}'},
            timeout=20,
        )
        return r.json()
    except (requests.RequestException, ValueError) as e:
        raise DarajaError(f'M-Pesa query failed: {e}')


def b2c_configured():
    c = _cfg()
    return bool(
        c['CONSUMER_KEY']
        and c['CONSUMER_SECRET']
        and c.get('INITIATOR')
        and (c.get('SECURITY_CREDENTIAL') or (c.get('INITIATOR_PASSWORD') and c.get('CERT_PATH')))
        and c['CALLBACK_BASE']
    )


def security_credential():
    """Initiator password encrypted with Safaricom's public certificate (RSA, PKCS1 v1.5), base64. Or a precomputed MPESA_SECURITY_CREDENTIAL."""
    c = _cfg()
    if c.get('SECURITY_CREDENTIAL'):
        return c['SECURITY_CREDENTIAL']
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives.asymmetric import padding

        with open(c['CERT_PATH'], 'rb') as f:
            data = f.read()
        try:
            cert = x509.load_pem_x509_certificate(data)
        except ValueError:
            cert = x509.load_der_x509_certificate(data)
        return base64.b64encode(
            cert.public_key().encrypt(c['INITIATOR_PASSWORD'].encode(), padding.PKCS1v15())
        ).decode()
    except (ImportError, OSError, ValueError) as e:
        raise DarajaError(
            f'Could not build the security credential ({e}). Install `cryptography` and check MPESA_CERT_PATH.'
        )


def b2c(phone, amount, remarks='CircularAI payout'):
    """Business-to-customer transfer (BusinessPayment). Result arrives asynchronously on /payments/mpesa/b2c/result/<secret>/."""
    c = _cfg()
    base = f"{c['CALLBACK_BASE']}/payments/mpesa/b2c"
    body = {
        'InitiatorName': c['INITIATOR'],
        'SecurityCredential': security_credential(),
        'CommandID': 'BusinessPayment',
        'Amount': int(amount),
        'PartyA': c.get('B2C_SHORTCODE') or c['SHORTCODE'],
        'PartyB': phone,
        'Remarks': remarks[:100],
        'QueueTimeOutURL': f"{base}/timeout/{c['CALLBACK_SECRET']}/",
        'ResultURL': f"{base}/result/{c['CALLBACK_SECRET']}/",
        'Occasion': 'Payout',
    }
    try:
        r = requests.post(
            f'{_base()}/mpesa/b2c/v3/paymentrequest',
            json=body,
            headers={'Authorization': f'Bearer {access_token()}'},
            timeout=20,
        )
        j = r.json()
    except (requests.RequestException, ValueError) as e:
        raise DarajaError(f'M-Pesa payout request failed: {e}')
    if j.get('ResponseCode') != '0':
        raise DarajaError(
            j.get('errorMessage') or j.get('ResponseDescription') or 'M-Pesa rejected the payout'
        )
    return j
