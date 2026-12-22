"""TOTP 2FA endpoints.

Enrollment:
  POST /auth/totp/setup/            — begin enrollment, return provisioning URI + raw secret
  POST /auth/totp/confirm/          — finish enrollment with a code; return recovery codes
  POST /auth/totp/disable/          — disable TOTP (requires a valid code)
  POST /auth/totp/recovery/regen/   — regenerate recovery codes (requires a valid code)
  GET  /auth/totp/status/           — current state

Login completion (pairs with the pre-auth token from LoginView):
  POST /auth/totp/verify/           — { pre_auth, code } → JWT pair
"""
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

import pyotp

from accounts.totp_models import TotpDevice
from api.serializers.auth import UserSerializer
from nisdas.security import events


PRE_AUTH_SALT = 'nisdas-2fa-preauth'
PRE_AUTH_TTL = 5 * 60  # 5 minutes


def issue_pre_auth(user) -> str:
    return signing.dumps({'uid': user.pk}, salt=PRE_AUTH_SALT)


def consume_pre_auth(token: str):
    try:
        data = signing.loads(token, salt=PRE_AUTH_SALT, max_age=PRE_AUTH_TTL)
    except signing.BadSignature:
        return None
    return data.get('uid')


def _client_ip(request):
    forwarded = (request.META.get('HTTP_X_FORWARDED_FOR') or '').split(',')[0].strip()
    return forwarded or (request.META.get('REMOTE_ADDR') or '').strip() or None


class _TotpVerifyThrottle(SimpleRateThrottle):
    scope = 'totp_verify'
    rate = '10/5m'  # 10 requests per 5 minutes

    # DRF's built-in parse_rate only accepts single-unit periods ('m', 'h', 's', 'd').
    # Override to also accept multi-unit periods like '5m' (5 minutes).
    def parse_rate(self, rate):
        import re
        if rate is None:
            return (None, None)
        num, period = rate.split('/')
        num_requests = int(num)
        m = re.match(r'^(\d*)([smhd])$', period)
        if not m:
            raise ValueError(f'Invalid rate format: {rate!r}')
        count = int(m.group(1) or '1')
        unit = m.group(2)
        duration = count * {'s': 1, 'm': 60, 'h': 3600, 'd': 86400}[unit]
        return (num_requests, duration)

    def get_cache_key(self, request, view):
        return f'throttle:totp:{request.META.get("REMOTE_ADDR", "")}'


class TotpStatusView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        dev = getattr(request.user, 'totp', None)
        return Response({
            'enabled': bool(dev and dev.confirmed),
            'enrolled': bool(dev),
            'last_used_at': dev.last_used_at.isoformat() if dev and dev.last_used_at else None,
            'recovery_codes_left': len([x for x in dev.recovery_codes.split(',') if x]) if dev else 0,
        })


class TotpSetupView(APIView):
    """Begin enrollment: create or reset an unconfirmed device, return the URI."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        user = request.user
        dev = TotpDevice.objects.filter(user=user).first()
        if dev and dev.confirmed:
            return Response({'detail': '2FA is already enabled. Disable it first to re-enroll.'}, status=400)
        if not dev:
            dev = TotpDevice(user=user, secret=pyotp.random_base32(), issuer='NISDAS')
        else:
            dev.secret = pyotp.random_base32()
            dev.confirmed = False
        dev.save()
        totp = pyotp.TOTP(dev.secret, issuer=dev.issuer)
        uri = totp.provisioning_uri(name=user.email, issuer_name=dev.issuer)
        return Response({'secret': dev.secret, 'uri': uri, 'issuer': dev.issuer})


class TotpConfirmView(APIView):
    """Finish enrollment: verify first code, mark confirmed, return recovery codes."""
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [_TotpVerifyThrottle]

    def post(self, request):
        code = (request.data.get('code') or '').strip()
        dev = TotpDevice.objects.filter(user=request.user).first()
        if not dev:
            return Response({'detail': 'Start the enrollment first.'}, status=400)
        if dev.confirmed:
            return Response({'detail': '2FA is already enabled.'}, status=400)
        if not pyotp.TOTP(dev.secret).verify(code, valid_window=1):
            return Response({'detail': 'That code did not match. Try again.'}, status=400)
        dev.confirmed = True
        dev.confirmed_at = timezone.now()
        dev.last_used_at = timezone.now()
        plain = dev.generate_recovery_codes()
        dev.save()
        events.log('totp.enabled', user_id=request.user.id,
                   ident=request.user.email, ip=_client_ip(request))
        return Response({'ok': True, 'recovery_codes': plain})


class TotpDisableView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [_TotpVerifyThrottle]

    def post(self, request):
        code = (request.data.get('code') or '').strip()
        dev = TotpDevice.objects.filter(user=request.user, confirmed=True).first()
        if not dev:
            return Response({'detail': '2FA is not enabled.'}, status=400)
        if not (pyotp.TOTP(dev.secret).verify(code, valid_window=1) or dev.consume_recovery_code(code)):
            return Response({'detail': 'That code did not match.'}, status=400)
        dev.delete()
        events.log('totp.disabled', user_id=request.user.id,
                   ident=request.user.email, ip=_client_ip(request), level='warning')
        return Response({'ok': True})


class TotpRegenRecoveryView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [_TotpVerifyThrottle]

    def post(self, request):
        code = (request.data.get('code') or '').strip()
        dev = TotpDevice.objects.filter(user=request.user, confirmed=True).first()
        if not dev:
            return Response({'detail': '2FA is not enabled.'}, status=400)
        if not pyotp.TOTP(dev.secret).verify(code, valid_window=1):
            return Response({'detail': 'That code did not match.'}, status=400)
        plain = dev.generate_recovery_codes()
        dev.save()
        events.log('totp.recovery.regenerated', user_id=request.user.id,
                   ident=request.user.email, ip=_client_ip(request))
        return Response({'recovery_codes': plain})


class TotpLoginVerifyView(APIView):
    """Complete a login that stopped at the 2FA step."""
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [_TotpVerifyThrottle]

    def post(self, request):
        pre = (request.data.get('pre_auth') or '').strip()
        code = (request.data.get('code') or '').strip()
        uid = consume_pre_auth(pre)
        if not uid or not code:
            return Response({'detail': 'This 2FA step has expired. Sign in again.'}, status=400)

        User = get_user_model()
        user = User.objects.filter(pk=uid, is_active=True).first()
        dev = TotpDevice.objects.filter(user=user, confirmed=True).first() if user else None
        if not user or not dev:
            return Response({'detail': 'That did not work. Sign in again.'}, status=400)

        ok = pyotp.TOTP(dev.secret).verify(code, valid_window=1)
        used_recovery = False
        if not ok:
            ok = dev.consume_recovery_code(code)
            used_recovery = ok
            if ok:
                dev.save(update_fields=['recovery_codes'])
        if not ok:
            events.log('totp.verify.failure', user_id=user.id, ident=user.email,
                       ip=_client_ip(request), level='warning')
            return Response({'detail': 'That code did not match.'}, status=400)

        dev.last_used_at = timezone.now()
        dev.save(update_fields=['last_used_at'])
        events.log('totp.verify.success', user_id=user.id, ident=user.email,
                   ip=_client_ip(request),
                   meta={'recovery': used_recovery})

        refresh = RefreshToken.for_user(user)
        return Response({
            'access': str(refresh.access_token),
            'refresh': str(refresh),
            'user': UserSerializer(user).data,
            'used_recovery_code': used_recovery,
            'recovery_codes_left': len([x for x in dev.recovery_codes.split(',') if x]),
        })


class TotpAdminResetView(APIView):
    """Super Administrator resets a user's 2FA (e.g. they lost their phone).

    POST /auth/totp/admin-reset/<user_id>/
    """
    permission_classes = [permissions.IsAdminUser]

    def post(self, request, pk):
        from accounts.models import Role
        if not (getattr(request.user, 'is_super_admin', False) or request.user.is_superuser):
            return Response({'detail': 'Only the Super Administrator can reset 2FA.'}, status=403)
        TotpDevice.objects.filter(user_id=pk).delete()
        events.log('totp.admin_reset', user_id=request.user.id, ident=request.user.email,
                   ip=_client_ip(request), meta={'target_user_id': pk}, level='warning')
        return Response({'ok': True})


# ─────────────────────────────────────────────────────────────────
# Pre-auth 2FA enrollment — used when 2FA is mandatory for the role
# ─────────────────────────────────────────────────────────────────

class TotpPreauthSetupView(APIView):
    """POST /auth/totp/preauth-setup/ { pre_auth } → secret + URI.

    Used when LoginView returns two_factor_setup_required. The pre-auth
    token must be valid; the user is created/reset as unconfirmed.
    """
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [_TotpVerifyThrottle]

    def post(self, request):
        pre = (request.data.get('pre_auth') or '').strip()
        uid = consume_pre_auth(pre)
        if not uid:
            return Response({'detail': 'This step has expired. Sign in again.'}, status=400)
        User = get_user_model()
        user = User.objects.filter(pk=uid, is_active=True).first()
        if not user:
            return Response({'detail': 'Account not found.'}, status=400)
        dev, _ = TotpDevice.objects.get_or_create(
            user=user, defaults={'secret': pyotp.random_base32(), 'issuer': 'NISDAS'}
        )
        if dev.confirmed:
            # Already enrolled from somewhere else — just route them to the verify step.
            return Response({
                'two_factor_required': True,
                'pre_auth': issue_pre_auth(user),
            })
        # Fresh secret every call so a leaked earlier value is useless.
        dev.secret = pyotp.random_base32()
        dev.save()
        totp = pyotp.TOTP(dev.secret, issuer=dev.issuer)
        uri = totp.provisioning_uri(name=user.email, issuer_name=dev.issuer)
        # Re-issue the pre-auth token so the user has time to finish setup
        return Response({
            'secret': dev.secret,
            'uri': uri,
            'issuer': dev.issuer,
            'pre_auth': issue_pre_auth(user),
        })


class TotpPreauthConfirmView(APIView):
    """POST /auth/totp/preauth-confirm/ { pre_auth, code } → JWT + recovery codes."""
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [_TotpVerifyThrottle]

    def post(self, request):
        pre = (request.data.get('pre_auth') or '').strip()
        code = (request.data.get('code') or '').strip()
        uid = consume_pre_auth(pre)
        if not uid or not code:
            return Response({'detail': 'This step has expired. Sign in again.'}, status=400)
        User = get_user_model()
        user = User.objects.filter(pk=uid, is_active=True).first()
        dev = TotpDevice.objects.filter(user=user).first() if user else None
        if not user or not dev:
            return Response({'detail': "We couldn't find your enrollment. Start again."}, status=400)
        if not pyotp.TOTP(dev.secret).verify(code, valid_window=1):
            events.log('totp.enroll.failure', user_id=user.id, ident=user.email,
                       ip=_client_ip(request), level='warning')
            return Response({'detail': 'That code did not match. Try again.'}, status=400)

        dev.confirmed = True
        dev.confirmed_at = timezone.now()
        dev.last_used_at = timezone.now()
        plain = dev.generate_recovery_codes()
        dev.save()
        events.log('totp.enrolled', user_id=user.id, ident=user.email, ip=_client_ip(request),
                   meta={'role': user.role})

        refresh = RefreshToken.for_user(user)
        return Response({
            'access': str(refresh.access_token),
            'refresh': str(refresh),
            'user': UserSerializer(user).data,
            'recovery_codes': plain,
        })
