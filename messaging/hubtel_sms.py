"""Hubtel SMS integration. Settings required for live sending:
    HUBTEL_SMS_CLIENT_ID
    HUBTEL_SMS_CLIENT_SECRET
    HUBTEL_SMS_FROM      (sender id, e.g. 'NISDAS')
Falls back to simulation mode if any is missing.
"""
import uuid
from django.conf import settings


def is_live():
    return bool(getattr(settings, 'HUBTEL_SMS_CLIENT_ID', None) and
                getattr(settings, 'HUBTEL_SMS_CLIENT_SECRET', None) and
                getattr(settings, 'HUBTEL_SMS_FROM', None))


def send_sms(phone, body):
    """Return dict with keys: ok, provider_id, response."""
    if not is_live():
        return {'ok': True,
                'provider_id': f'SIM-{uuid.uuid4().hex[:10].upper()}',
                'response': f'SIMULATED send to {phone}'}
    import requests
    url = 'https://smsc.hubtel.com/v1/messages/send'
    params = {
        'clientid':     settings.HUBTEL_SMS_CLIENT_ID,
        'clientsecret': settings.HUBTEL_SMS_CLIENT_SECRET,
        'from':         settings.HUBTEL_SMS_FROM,
        'to':           phone,
        'content':      body[:800],
    }
    try:
        r = requests.get(url, params=params, timeout=15)
        data = r.json() if r.content else {}
        return {'ok': r.ok, 'provider_id': data.get('MessageId',''),
                'response': str(data)[:200]}
    except Exception as e:
        return {'ok': False, 'provider_id': '', 'response': str(e)[:200]}
