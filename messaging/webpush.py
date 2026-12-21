"""Server-side Web Push delivery with VAPID."""
import json

from django.conf import settings
from django.utils import timezone

from messaging.models import PushSubscription, VapidKey

try:
    from py_vapid import Vapid02
    from pywebpush import WebPushException, webpush
except Exception:  # pragma: no cover - optional dependency
    Vapid02 = None
    WebPushException = Exception
    webpush = None


def _generate_keys(subject):
    import base64
    from cryptography.hazmat.primitives import serialization

    vapid = Vapid02()
    vapid.generate_keys()
    private_pem = vapid.private_pem()
    private_pem = private_pem.decode() if isinstance(private_pem, bytes) else str(private_pem)
    public_bytes = vapid.public_key.public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    public_b64 = base64.urlsafe_b64encode(public_bytes).decode().rstrip('=')
    return public_b64, private_pem


def get_vapid_keys():
    """Return (public_key, private_key, subject). Uses env first, then DB, generating once if needed."""
    pub = getattr(settings, 'VAPID_PUBLIC_KEY', '')
    priv = getattr(settings, 'VAPID_PRIVATE_KEY', '')
    subject = getattr(settings, 'VAPID_SUBJECT', 'mailto:admin@nisdas.local')
    if pub and priv:
        return pub, priv, subject
    existing = VapidKey.objects.first()
    if existing:
        return existing.public_key, existing.private_key, existing.subject
    pub, priv = _generate_keys(subject)
    key = VapidKey.objects.create(public_key=pub, private_key=priv, subject=subject)
    return key.public_key, key.private_key, key.subject


def subscribe(user, subscription, user_agent=''):
    endpoint = subscription.get('endpoint')
    keys = subscription.get('keys') or {}
    if not endpoint or not keys.get('p256dh') or not keys.get('auth'):
        raise ValueError('Subscription must include endpoint, keys.p256dh and keys.auth.')
    sub, _ = PushSubscription.objects.update_or_create(
        endpoint=endpoint,
        defaults={
            'user': user, 'p256dh': keys['p256dh'], 'auth': keys['auth'],
            'user_agent': (user_agent or '')[:300], 'is_active': True, 'failure_count': 0,
        },
    )
    return sub


def unsubscribe(endpoint):
    return PushSubscription.objects.filter(endpoint=endpoint).update(is_active=False)


def send_push(subscription, title, body='', url='/portal', data=None, kind='general'):
    pub, priv, subject = get_vapid_keys()
    if webpush is None:
        raise RuntimeError('pywebpush is not installed.')
    payload = json.dumps({
        'title': title, 'body': body, 'url': url, 'kind': kind,
        'data': data or {},
    })
    info = {'endpoint': subscription.endpoint, 'keys': {'p256dh': subscription.p256dh, 'auth': subscription.auth}}
    try:
        vapid_key = Vapid02.from_pem(priv.encode()) if priv.startswith('-----BEGIN') else priv
        webpush(
            subscription_info=info, data=payload,
            vapid_private_key=vapid_key, vapid_claims={'sub': subject},
            timeout=10,
        )
        subscription.last_success_at = timezone.now()
        subscription.failure_count = 0
        subscription.save(update_fields=['last_success_at', 'failure_count'])
        return True
    except WebPushException as exc:
        status_code = getattr(getattr(exc, 'response', None), 'status_code', None)
        if status_code in (404, 410):
            subscription.is_active = False
            subscription.save(update_fields=['is_active'])
        else:
            subscription.failure_count += 1
            if subscription.failure_count >= 5:
                subscription.is_active = False
            subscription.save(update_fields=['failure_count', 'is_active'])
        return False
    except Exception:
        subscription.failure_count += 1
        if subscription.failure_count >= 5:
            subscription.is_active = False
        subscription.save(update_fields=['failure_count', 'is_active'])
        return False


def send_push_to_user(user, title, body='', url='/portal', kind='general', data=None):
    sent = 0
    for sub in PushSubscription.objects.filter(user=user, is_active=True):
        if send_push(sub, title, body, url, data, kind):
            sent += 1
    return sent
