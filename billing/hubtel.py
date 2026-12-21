"""Hubtel MoMo Receive Money integration.

In production, set:
    HUBTEL_CLIENT_ID
    HUBTEL_CLIENT_SECRET
    HUBTEL_MERCHANT_NUMBER
    HUBTEL_CALLBACK_URL
in environment or settings.py.

With no credentials configured, this module runs in SIMULATE mode:
transactions return a pending status and a fake Hubtel ref immediately —
good for building the UI without a live account.
"""
import json
import uuid
from decimal import Decimal
from django.conf import settings


def is_live():
    return bool(getattr(settings, 'HUBTEL_CLIENT_ID', None) and
                getattr(settings, 'HUBTEL_CLIENT_SECRET', None) and
                getattr(settings, 'HUBTEL_MERCHANT_NUMBER', None))


PROVIDER_CHANNELS = {
    'mtn':        'mtn-gh',
    'vodafone':   'vodafone-gh',
    'airteltigo': 'tigo-gh',
}


def request_momo(*, invoice, phone, amount, provider, description=None):
    """Kick off a MoMo collection. Returns a dict with keys:
        ok, status, hubtel_ref, response_code, response_message, raw
    """
    txn_id = f'NISDAS-{uuid.uuid4().hex[:10].upper()}'
    if invoice is not None:
        description = description or f'Fees for {invoice.student.full_name} ({invoice.number})'
    else:
        description = description or f'Collection of GHS {amount}'

    if not is_live():
        # ---- simulate ---------------------------------------------------
        return {
            'ok': True,
            'status': 'pending',
            'transaction_id': txn_id,
            'hubtel_ref': f'SIM-{uuid.uuid4().hex[:8].upper()}',
            'response_code': '0000',
            'response_message': 'SIMULATED: USSD prompt would be sent to the phone.',
            'raw': {'simulated': True, 'provider': provider, 'phone': phone,
                    'amount': str(amount), 'description': description},
        }

    # ---- live Hubtel Receive Money API (POST /v1/merchantaccount/merchants/{merchant}/receive/mobilemoney)
    import requests
    from requests.auth import HTTPBasicAuth
    url = f'https://api.hubtel.com/v1/merchantaccount/merchants/{settings.HUBTEL_MERCHANT_NUMBER}/receive/mobilemoney'
    channel = PROVIDER_CHANNELS.get(provider, 'mtn-gh')
    payload = {
        'CustomerName': invoice.student.full_name if invoice is not None else 'Parent / Guardian',
        'CustomerMsisdn': phone,
        'Channel': channel,
        'Amount': float(amount),
        'PrimaryCallbackUrl': getattr(settings, 'HUBTEL_CALLBACK_URL', ''),
        'Description': description,
        'ClientReference': txn_id,
    }
    try:
        r = requests.post(url, json=payload,
                          auth=HTTPBasicAuth(settings.HUBTEL_CLIENT_ID, settings.HUBTEL_CLIENT_SECRET),
                          timeout=30)
        data = r.json() if r.content else {}
        return {
            'ok': r.ok,
            'status': 'pending' if r.ok else 'failed',
            'transaction_id': txn_id,
            'hubtel_ref': data.get('Data', {}).get('TransactionId', ''),
            'response_code': data.get('ResponseCode', str(r.status_code)),
            'response_message': data.get('Message', 'OK' if r.ok else 'Request failed'),
            'raw': data,
        }
    except Exception as e:
        return {'ok': False, 'status': 'failed', 'transaction_id': txn_id,
                'hubtel_ref': '', 'response_code': 'EXC',
                'response_message': str(e)[:200], 'raw': {'error': str(e)}}
