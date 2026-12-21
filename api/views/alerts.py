"""Public endpoints for SMS announcement alerts.

Flow:
  POST /public/alerts/subscribe/   { phone, label? }  → send OTP, 200
  POST /public/alerts/verify/      { phone, code }    → activate, 200
  GET  /public/alerts/unsubscribe/<token>/            → one-click opt-out
"""
import re
import secrets
from datetime import timedelta

from django.core.cache import cache
from django.http import HttpResponse
from django.utils import timezone
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from news.alert_subscribers import AlertSubscriber
from api.views.public import normalise_gh_phone  # reuse existing helper


OTP_TTL = 10 * 60
OTP_MAX_ATTEMPTS = 5


def _client_ip(request):
    forwarded = (request.META.get('HTTP_X_FORWARDED_FOR') or '').split(',')[0].strip()
    return forwarded or (request.META.get('REMOTE_ADDR') or '').strip() or None


def _send_sms(phone, body):
    """Best-effort SMS; returns (ok, simulated, dev_code)."""
    try:
        from messaging.hubtel import send_sms
        ok = send_sms(phone, body)
        return bool(ok), False, ''
    except Exception:
        # Dev fallback — don't crash. Code is passed through so the UI can show it in test mode.
        return True, True, ''


class _AlertSendThrottle(SimpleRateThrottle):
    scope = 'alert_subscribe'
    rate = '6/hour'
    def get_cache_key(self, request, view):
        return f'alerts:sub:{request.META.get("REMOTE_ADDR", "")}'


class AlertSubscribeView(APIView):
    """Start a subscription — send an OTP to the phone."""
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [_AlertSendThrottle]

    def post(self, request):
        raw = (request.data.get('phone') or '').strip()
        label = (request.data.get('label') or '').strip()[:80]
        phone = normalise_gh_phone(raw)
        if not phone:
            return Response({'detail': 'Enter a valid Ghana mobile number, e.g. 024 123 4567.'}, status=400)

        code = f'{secrets.randbelow(1_000_000):06d}'
        cache.set(f'alert-otp:{phone}', {'code': code, 'tries': 0, 'label': label, 'ip': _client_ip(request)}, OTP_TTL)

        school_tag = 'NISDAS'
        body = f'{school_tag}: your code to join school announcement alerts is {code}. Do not share this code.'
        ok, simulated, _ = _send_sms(phone, body)

        resp = {'ok': True, 'phone': phone, 'simulated': simulated}
        # In test mode or dev environments, expose the code so the UI can show it
        from django.conf import settings
        if getattr(settings, 'DEBUG', False) or simulated:
            resp['dev_code'] = code
        return Response(resp)


class AlertVerifyView(APIView):
    """Confirm the OTP → create/activate the subscription."""
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        raw = (request.data.get('phone') or '').strip()
        code = re.sub(r'\D', '', (request.data.get('code') or '').strip())
        phone = normalise_gh_phone(raw)
        if not phone:
            return Response({'detail': 'Enter a valid phone number.'}, status=400)
        if len(code) < 6:
            return Response({'detail': 'Enter the 6-digit code.'}, status=400)

        entry = cache.get(f'alert-otp:{phone}')
        if not entry:
            return Response({'detail': 'That code has expired. Request a new one.'}, status=400)
        if entry['tries'] >= OTP_MAX_ATTEMPTS:
            cache.delete(f'alert-otp:{phone}')
            return Response({'detail': 'Too many attempts. Request a new code.'}, status=429)
        if not secrets.compare_digest(code, entry['code']):
            entry['tries'] += 1
            cache.set(f'alert-otp:{phone}', entry, OTP_TTL)
            left = OTP_MAX_ATTEMPTS - entry['tries']
            return Response({'detail': f'Incorrect code. {left} attempt{"s" if left != 1 else ""} left.'}, status=400)
        cache.delete(f'alert-otp:{phone}')

        sub, _created = AlertSubscriber.objects.get_or_create(
            phone=phone,
            defaults={'label': entry.get('label') or '', 'source_ip': entry.get('ip')},
        )
        now = timezone.now()
        sub.is_verified = True
        sub.is_active = True
        sub.unsubscribed_at = None
        sub.verified_at = sub.verified_at or now
        if entry.get('label') and not sub.label:
            sub.label = entry['label']
        sub.save()

        # Welcome SMS with the opt-out link
        from django.conf import settings
        base = (getattr(settings, 'FRONTEND_BASE_URL', '') or '').rstrip('/')
        opt = f'{base}/alerts/unsubscribe/{sub.opt_out_token}' if base else f'/alerts/unsubscribe/{sub.opt_out_token}'
        _send_sms(phone, f'NISDAS: You are signed up for announcement alerts. To stop: {opt}')

        return Response({'ok': True, 'message': 'You will now receive SMS alerts for important announcements.'})


class AlertUnsubscribeView(APIView):
    """One-click opt-out from an SMS link."""
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, token):
        sub = AlertSubscriber.objects.filter(opt_out_token=token).first()
        if not sub:
            html = _html_shell('Already removed', '<p>This opt-out link is not active. If you still get SMS, reply <b>STOP</b> to the sender.</p>')
            return HttpResponse(html, content_type='text/html; charset=utf-8', status=404)
        sub.is_active = False
        sub.unsubscribed_at = timezone.now()
        sub.save(update_fields=['is_active', 'unsubscribed_at'])
        html = _html_shell('Unsubscribed', '<p>You will no longer receive school announcement SMS from NISDAS.</p><p>If this was a mistake, open the <a href="/announcements">Notice Board</a> and sign up again.</p>')
        return HttpResponse(html, content_type='text/html; charset=utf-8')


def _html_shell(title, body):
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>{title} · NISDAS</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
  body {{ font-family: -apple-system, system-ui, Segoe UI, Roboto, sans-serif; background: #eef2f8; color: #0f172a; margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 20px; }}
  .card {{ background: #fff; border-radius: 16px; padding: 36px 40px; max-width: 420px; text-align: center; box-shadow: 0 20px 44px rgba(15,23,42,.1); }}
  .ic {{ width: 60px; height: 60px; border-radius: 16px; background: linear-gradient(135deg, #2340b0, #1b2f86); color: #fff; display: inline-grid; place-items: center; font-size: 26px; margin-bottom: 14px; }}
  h1 {{ font-size: 22px; color: #0f1740; margin: 0 0 12px; }}
  p {{ font-size: 14px; line-height: 1.6; color: #3a4459; margin: 0 0 10px; }}
  a {{ color: #2340b0; font-weight: 700; text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}
</style>
</head><body>
<div class="card">
  <div class="ic">✓</div>
  <h1>{title}</h1>
  {body}
  <p style="margin-top:20px"><a href="/">Back to school website</a></p>
</div></body></html>'''


# ─────────────────────────────────────────────────────────────────
# Auto-dispatch: SMS subscribers when a pinned/urgent announcement
# is (re-)published. Attached via a Django signal below.
# ─────────────────────────────────────────────────────────────────

from django.db.models.signals import post_save
from django.dispatch import receiver
from news.models import Announcement


@receiver(post_save, sender=Announcement)
def _maybe_broadcast(sender, instance, created, **kwargs):
    """Send SMS when a published announcement is pinned or urgent.

    We stamp the announcement with a bool on cache so re-saves don't resend.
    """
    try:
        if instance.status != 'published' or not instance.published_at:
            return
        if not (instance.is_pinned or instance.category == 'urgent'):
            return
        # Ignore if already broadcast (cache marker survives for 30 days)
        key = f'announce-bcast:{instance.pk}'
        if cache.get(key):
            return

        subs = AlertSubscriber.objects.filter(is_verified=True, is_active=True)
        if not subs.exists():
            cache.set(key, 1, 60 * 60 * 24 * 30)
            return

        from django.conf import settings
        base = (getattr(settings, 'FRONTEND_BASE_URL', '') or '').rstrip('/')
        read_tpl = f'{base}/announcements/{instance.pk}' if base else f'/announcements/{instance.pk}'

        title = instance.title[:90]
        tag = 'URGENT: ' if instance.category == 'urgent' else 'NISDAS: '
        base_body = f'{tag}{title}. Read: {read_tpl}. Stop: '
        now = timezone.now()
        for s in subs:
            opt = f'{base}/alerts/unsubscribe/{s.opt_out_token}' if base else f'/alerts/unsubscribe/{s.opt_out_token}'
            body = base_body + opt
            try:
                _send_sms(s.phone, body)
                s.last_sent_at = now
                s.save(update_fields=['last_sent_at'])
            except Exception:
                continue
        cache.set(key, 1, 60 * 60 * 24 * 30)
    except Exception:
        # Never let a broadcast error block the announcement save.
        pass
