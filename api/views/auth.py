import re
import secrets

from django.core.cache import cache
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework import status, permissions
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth import authenticate
from api.serializers.auth import UserSerializer
from accounts.models import User
from nisdas.security import lockout, events


def _digits(v):
    return ''.join(ch for ch in (v or '') if ch.isdigit())


def _resolve_identifier(ident):
    """Accepts an email, a phone number or a student admission number.

    Always returns the user's *stored* email so authentication is not
    sensitive to the case the account was created with.
    """
    ident = (ident or '').strip()
    if not ident:
        return None

    if '@' in ident:
        return (User.objects.filter(email__iexact=ident)
                .values_list('email', flat=True).first())

    d = _digits(ident)
    if len(d) >= 9:
        tail = d[-9:]                                   # tolerate +233 / 0 prefixes and spacing
        for u in User.objects.exclude(phone='').only('email', 'phone', 'is_active').order_by('-is_active', 'id'):
            if _digits(u.phone).endswith(tail):
                return u.email

    # Admission number → the student's guardian account
    try:
        from students.models import Student
        st = Student.objects.filter(admission_no__iexact=ident).prefetch_related('guardians').first()
        if st:
            for g in st.guardians.all().order_by('-is_primary'):
                if g.email:
                    email = (User.objects.filter(email__iexact=g.email)
                             .values_list('email', flat=True).first())
                    if email:
                        return email
    except Exception:
        pass
    return None


class LoginThrottle(SimpleRateThrottle):
    """Limit guesses per (client IP + identifier) without locking out a whole
    school network where many users share one public IP."""

    scope = 'login'
    rate = '15/min'

    def get_cache_key(self, request, view):
        ident = (request.data.get('email') or request.data.get('identifier') or '').strip().lower()
        return self.cache_format % {
            'scope': self.scope,
            'ident': f'{self.get_ident(request)}:{ident}',
        }


def _client_ip(request):
    forwarded = (request.META.get('HTTP_X_FORWARDED_FOR') or '').split(',')[0].strip()
    return forwarded or (request.META.get('REMOTE_ADDR') or '').strip() or None


class LoginView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [LoginThrottle]

    def post(self, request):
        ident = (request.data.get('email') or request.data.get('identifier') or '').strip()
        password = request.data.get('password') or ''
        ip = _client_ip(request)
        if not ident or not password:
            return Response(
                {'detail': 'Email / phone / admission number and password are required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # OWASP A07 — enforce account lockout
        if lockout.is_locked(ident):
            mins = (lockout.seconds_until_unlock(ident) + 59) // 60
            events.log(events.LOGIN_LOCKED, ident=ident, ip=ip, level='warning')
            return Response(
                {'detail': f'Too many failed attempts. Try again in about {mins} minute(s).'},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        email = _resolve_identifier(ident)
        user = authenticate(request, username=email, password=password) if email else None
        if not user or not user.is_active:
            state = lockout.record_failure(ident)
            events.log(events.LOGIN_FAILURE, ident=ident, ip=ip,
                       meta={'count': state['count'], 'remaining': state['remaining']},
                       level='warning')
            detail = 'Invalid sign-in details or password.'
            if state['remaining'] == 1:
                detail += ' One more attempt will lock the account for 30 minutes.'
            return Response({'detail': detail}, status=status.HTTP_401_UNAUTHORIZED)

        # Success — clear counter, record IP, emit event
        lockout.record_success(ident)
        events.log(events.LOGIN_SUCCESS, user_id=user.id, ident=user.email, ip=ip)

        if ip:
            try:
                user.last_login_ip = ip
                user.save(update_fields=['last_login_ip'])
            except Exception:
                pass

        # ── 2FA gate ───────────────────────────────────────────────────
        # Three paths:
        #   1. User already has a confirmed TOTP → verify step (two_factor_required)
        #   2. User is in a role where 2FA is mandatory but hasn't enrolled →
        #      setup step (two_factor_setup_required). They cannot bypass it.
        #   3. Nothing special → issue the JWT.
        from accounts.totp_models import TotpDevice
        from django.conf import settings
        from api.views.totp import issue_pre_auth
        if TotpDevice.objects.filter(user=user, confirmed=True).exists():
            return Response({
                'two_factor_required': True,
                'pre_auth': issue_pre_auth(user),
            })
        required_roles = set(getattr(settings, 'TOTP_REQUIRED_ROLES', []))
        if user.role in required_roles:
            events.log('totp.enrollment_required', user_id=user.id,
                       ident=user.email, ip=ip)
            return Response({
                'two_factor_setup_required': True,
                'pre_auth': issue_pre_auth(user),
                'role': user.role,
                'role_label': user.get_role_display(),
            })

        refresh = RefreshToken.for_user(user)
        return Response({
            'access': str(refresh.access_token),
            'refresh': str(refresh),
            'user': UserSerializer(user).data,
        })


class MeView(APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)


class LogoutView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []   # accept a POST with just the refresh token in the body

    def post(self, request):
        try:
            refresh = request.data.get('refresh')
            if refresh:
                RefreshToken(refresh).blacklist()
        except Exception:
            pass
        return Response({'detail': 'Logged out.'}, status=status.HTTP_200_OK)


# ───────────────────────────── Sign in with an SMS code ─────────────────────────────
OTP_LOGIN_TTL = 10 * 60
OTP_LOGIN_MAX_ATTEMPTS = 5


def _normalise_gh(raw):
    d = _digits(raw)
    if len(d) == 10 and d.startswith('0'):
        d = '233' + d[1:]
    elif len(d) == 9 and not d.startswith('0'):
        d = '233' + d
    return '+' + d if len(d) == 12 and d.startswith('233') else ''


def _user_for_phone(phone):
    """Match a verified phone to a user: the user's own phone first, then a guardian record."""
    tail = _digits(phone)[-9:]
    if not tail:
        return None
    for u in User.objects.exclude(phone='').filter(is_active=True).order_by('id'):
        if _digits(u.phone).endswith(tail):
            return u
    try:
        from students.models import Guardian
        for g in Guardian.objects.exclude(phone='').exclude(email='').order_by('-is_primary', 'id'):
            if _digits(g.phone).endswith(tail):
                u = User.objects.filter(email__iexact=g.email, is_active=True).first()
                if u:
                    return u
    except Exception:
        pass
    return None


class OtpLoginThrottle(SimpleRateThrottle):
    scope = 'otp_login'
    rate = '10/hour'

    def get_cache_key(self, request, view):
        phone = _normalise_gh(str(request.data.get('phone', '')))
        return self.cache_format % {'scope': self.scope, 'ident': f'{self.get_ident(request)}:{phone}'}

    def throttled_message(self, wait):
        mins = max(1, int((wait or 0) // 60) + 1)
        return f'Too many attempts. Please try again in about {mins} minute{"s" if mins != 1 else ""}.'


class OtpLoginSendView(APIView):
    """POST {phone} → sends a sign-in code if the number belongs to a parent or staff account."""
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [OtpLoginThrottle]

    def throttled(self, request, wait):
        from rest_framework.exceptions import Throttled
        raise Throttled(detail=OtpLoginThrottle().throttled_message(wait))

    def post(self, request):
        phone = _normalise_gh(str(request.data.get('phone', '')))
        if not phone:
            return Response({'detail': 'Enter a valid Ghana mobile number, e.g. 024 123 4567.'}, status=400)
        user = _user_for_phone(phone)
        if not user:
            return Response({'detail': 'We could not find an account with that number. Try your email and password, or contact the school office.'}, status=404)
        code = f'{secrets.randbelow(900000) + 100000:06d}'
        cache.set(f'otp-login:{phone}', {'code': code, 'tries': 0, 'uid': user.pk}, OTP_LOGIN_TTL)
        from django.conf import settings
        from messaging.hubtel_sms import send_sms, is_live
        res = send_sms(phone, f'Your NISDAS sign-in code is {code}. It expires in 10 minutes. Do not share it.')
        if not res.get('ok'):
            return Response({'detail': 'We could not send the SMS right now. Please try again shortly.'}, status=502)
        payload = {'ok': True, 'phone': phone, 'expires_in': OTP_LOGIN_TTL, 'simulated': not is_live()}
        if settings.DEBUG and not is_live():
            payload['dev_code'] = code
        return Response(payload)


class OtpLoginVerifyView(APIView):
    """POST {phone, code} → JWT pair + user, exactly like /auth/login/."""
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [OtpLoginThrottle]

    def throttled(self, request, wait):
        from rest_framework.exceptions import Throttled
        raise Throttled(detail=OtpLoginThrottle().throttled_message(wait))

    def post(self, request):
        phone = _normalise_gh(str(request.data.get('phone', '')))
        code = re.sub(r'\D', '', str(request.data.get('code', '')))
        key = f'otp-login:{phone}'
        entry = cache.get(key) if phone else None
        if not entry:
            return Response({'detail': 'That code has expired. Request a new one.'}, status=400)
        if entry['tries'] >= OTP_LOGIN_MAX_ATTEMPTS:
            cache.delete(key)
            return Response({'detail': 'Too many attempts. Request a new code.'}, status=429)
        if not secrets.compare_digest(code, entry['code']):
            entry['tries'] += 1
            cache.set(key, entry, OTP_LOGIN_TTL)
            left = OTP_LOGIN_MAX_ATTEMPTS - entry['tries']
            return Response({'detail': f'Incorrect code. {left} attempt{"s" if left != 1 else ""} left.'}, status=400)
        cache.delete(key)
        user = User.objects.filter(pk=entry['uid'], is_active=True).first()
        if not user:
            return Response({'detail': 'This account is no longer active.'}, status=403)
        ip = _client_ip(request)
        if ip:
            try:
                user.last_login_ip = ip
                user.save(update_fields=['last_login_ip'])
            except Exception:
                pass
        refresh = RefreshToken.for_user(user)
        return Response({'access': str(refresh.access_token), 'refresh': str(refresh), 'user': UserSerializer(user).data})


# ═══════════════════════════════════════════════════════════════
# Password reset — "Forgot password" + "Set a new password"
# ═══════════════════════════════════════════════════════════════
from django.conf import settings as _settings
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode


PWD_RESET_RATE_LIMIT = 5  # requests per hour per IP
PWD_RESET_WINDOW = 3600


class _PasswordResetThrottle(SimpleRateThrottle):
    scope = 'password_reset'
    rate = '5/hour'
    def get_cache_key(self, request, view):
        return f'throttle:pwr:{request.META.get("REMOTE_ADDR", "")}'


class PasswordResetRequestView(APIView):
    """POST /auth/password-reset/ { email } → always returns 200 (don't leak accounts)."""
    permission_classes = [permissions.AllowAny]
    authentication_classes = []   # public endpoint → no session/CSRF
    throttle_classes = [_PasswordResetThrottle]

    def post(self, request):
        email = (request.data.get('email') or '').strip().lower()
        if not email or '@' not in email:
            # Always generic — don't confirm whether the email exists
            return Response({'ok': True, 'message': "If that email is on our records, we've sent reset instructions."})

        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user:
            try:
                token = PasswordResetTokenGenerator().make_token(user)
                uid = urlsafe_base64_encode(force_bytes(user.pk))
                base = getattr(_settings, 'FRONTEND_BASE_URL', '') or request.build_absolute_uri('/').rstrip('/')
                reset_url = f'{base}/reset-password?uid={uid}&token={token}'
                subject = 'Reset your NISDAS password'
                body = (
                    f'Hello {user.full_name or user.email},\n\n'
                    f'Someone asked to reset the password on your NISDAS account.\n'
                    f'If this was you, open the link below within 24 hours:\n\n'
                    f'{reset_url}\n\n'
                    f'If this was not you, ignore this email — your password will not change.\n\n'
                    f'— NISDAS\n'
                )
                send_mail(subject, body, _settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=True)
            except Exception:
                # Never leak the real reason to the caller
                pass
        return Response({'ok': True, 'message': "If that email is on our records, we've sent reset instructions."})


class PasswordResetConfirmView(APIView):
    """POST /auth/password-reset/confirm/ { uid, token, new_password } → sets new password."""
    permission_classes = [permissions.AllowAny]
    authentication_classes = []   # public endpoint → no session/CSRF

    def post(self, request):
        uid = (request.data.get('uid') or '').strip()
        token = (request.data.get('token') or '').strip()
        new_password = request.data.get('new_password') or ''
        if not uid or not token or not new_password:
            return Response({'detail': 'uid, token and new_password are all required.'}, status=400)
        if len(new_password) < 8:
            return Response({'detail': 'Password must be at least 8 characters.'}, status=400)
        try:
            user_id = int(urlsafe_base64_decode(uid).decode())
        except (ValueError, UnicodeDecodeError, Exception):
            return Response({'detail': 'This reset link is invalid.'}, status=400)
        user = User.objects.filter(pk=user_id, is_active=True).first()
        if not user:
            return Response({'detail': 'This reset link is invalid.'}, status=400)
        if not PasswordResetTokenGenerator().check_token(user, token):
            return Response({'detail': 'This reset link has expired or already been used.'}, status=400)
        user.set_password(new_password)
        user.save(update_fields=['password'])
        return Response({'ok': True, 'message': 'Password updated. You can sign in with your new password.'})


# ─────────────────────────────────────────────────────────────────
# Privacy-policy / terms acceptance
# ─────────────────────────────────────────────────────────────────
from django.utils import timezone as _tz
from rest_framework.permissions import IsAuthenticated as _IsAuth


class AcceptPolicyView(APIView):
    """POST /auth/accept-policy/ — record that the signed-in user accepted the
    current privacy notice and terms."""
    permission_classes = [_IsAuth]

    def post(self, request):
        version = str(request.data.get('version') or '2026-12')[:20]
        u = request.user
        u.privacy_accepted_at = _tz.now()
        u.privacy_accepted_version = version
        u.save(update_fields=['privacy_accepted_at', 'privacy_accepted_version'])
        return Response({
            'accepted_at': u.privacy_accepted_at.isoformat(),
            'version': u.privacy_accepted_version,
        })
