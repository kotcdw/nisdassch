"""Anonymous endpoints for the public website (no login required)."""
import re
import secrets

from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.utils import timezone
from rest_framework import permissions, serializers, status
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from news.models import Announcement
from enquiries.models import Enquiry
from schoolsettings.models import SchoolProfile, Term


class PublicAnnouncementSerializer(serializers.ModelSerializer):
    category_display = serializers.CharField(source='get_category_display', read_only=True)

    class Meta:
        model = Announcement
        fields = ('id', 'title', 'summary', 'body', 'category', 'category_display', 'is_pinned', 'published_at')


class PublicSiteView(APIView):
    """School name/motto/contact + current term + published announcements."""
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def get(self, request):
        now = timezone.now()
        school = SchoolProfile.objects.first()
        term = Term.objects.filter(is_current=True).select_related('academic_year').first()
        qs = (Announcement.objects.filter(status='published', visibility__in=['all', 'public', 'parents'])
              .filter(published_at__lte=now)
              .exclude(expires_at__lt=now)
              .order_by('-is_pinned', '-published_at')[:6])
        return Response({
            'school': {
                'name': school.name if school else 'Naylor International S.D.A School',
                'short_name': school.short_name if school else 'NISDAS',
                'motto': school.motto if school else '',
                'address': school.address if school else '',
                'phone': school.phone if school else '',
                'email': school.email if school else '',
            },
            'term': {'name': term.get_name_display(), 'year': term.academic_year.name} if term else None,
            'announcements': PublicAnnouncementSerializer(qs, many=True).data,
        })


class ApplyThrottle(AnonRateThrottle):
    scope = 'public_apply'
    rate = '10/hour'


# ────────────────────────────── phone helpers / OTP ──────────────────────────────
OTP_TTL = 10 * 60          # code valid for 10 minutes
OTP_TOKEN_TTL = 45 * 60    # verified-phone token valid for 45 minutes
OTP_MAX_ATTEMPTS = 5


def normalise_gh_phone(raw: str) -> str:
    """'024 123 4567' / '+233 24 123 4567' / '233241234567' → '+233241234567' (or '' if not valid)."""
    d = re.sub(r'\D', '', raw or '')
    if len(d) == 10 and d.startswith('0'):
        d = '233' + d[1:]
    elif len(d) == 9 and not d.startswith('0'):
        d = '233' + d
    if len(d) == 12 and d.startswith('233'):
        return '+' + d
    return ''


class OtpThrottle(AnonRateThrottle):
    scope = 'public_otp'
    rate = '12/hour'


class FriendlyThrottleMixin:
    def throttled(self, request, wait):
        from rest_framework.exceptions import Throttled
        mins = max(1, int((wait or 0) // 60) + 1)
        raise Throttled(detail=f'Too many requests. Please try again in about {mins} minute{"s" if mins != 1 else ""}.')


class PublicOtpSendView(FriendlyThrottleMixin, APIView):
    """POST {phone} → sends a 6-digit code by SMS (Hubtel; simulated when no credentials)."""
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [OtpThrottle]

    def post(self, request):
        phone = normalise_gh_phone(str(request.data.get('phone', '')))
        if not phone:
            return Response({'detail': 'Enter a valid Ghana mobile number, e.g. 024 123 4567.'}, status=400)
        code = f'{secrets.randbelow(900000) + 100000:06d}'
        cache.set(f'otp:{phone}', {'code': code, 'tries': 0}, OTP_TTL)
        from messaging.hubtel_sms import send_sms, is_live
        res = send_sms(phone, f'Your NISDAS verification code is {code}. It expires in 10 minutes.')
        if not res.get('ok'):
            return Response({'detail': 'We could not send the SMS right now. Please try again shortly.'}, status=502)
        payload = {'ok': True, 'phone': phone, 'expires_in': OTP_TTL, 'simulated': not is_live()}
        if settings.DEBUG and not is_live():
            payload['dev_code'] = code   # local development only — never returned in production
        return Response(payload)


class PublicOtpVerifyView(FriendlyThrottleMixin, APIView):
    """POST {phone, code} → {ok, token}. The token proves the phone was verified; pass it to /public/apply/."""
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [OtpThrottle]

    def post(self, request):
        phone = normalise_gh_phone(str(request.data.get('phone', '')))
        code = re.sub(r'\D', '', str(request.data.get('code', '')))
        entry = cache.get(f'otp:{phone}') if phone else None
        if not entry:
            return Response({'detail': 'That code has expired. Request a new one.'}, status=400)
        if entry['tries'] >= OTP_MAX_ATTEMPTS:
            cache.delete(f'otp:{phone}')
            return Response({'detail': 'Too many attempts. Request a new code.'}, status=429)
        if not secrets.compare_digest(code, entry['code']):
            entry['tries'] += 1
            cache.set(f'otp:{phone}', entry, OTP_TTL)
            left = OTP_MAX_ATTEMPTS - entry['tries']
            return Response({'detail': f'Incorrect code. {left} attempt{"s" if left != 1 else ""} left.'}, status=400)
        cache.delete(f'otp:{phone}')
        token = signing.dumps({'phone': phone}, salt='nisdas.phone-verified')
        return Response({'ok': True, 'phone': phone, 'token': token})


def phone_token_valid(token: str, phone: str) -> bool:
    try:
        data = signing.loads(token, salt='nisdas.phone-verified', max_age=OTP_TOKEN_TTL)
        return data.get('phone') == phone
    except (signing.BadSignature, signing.SignatureExpired):
        return False


class ApplySerializer(serializers.ModelSerializer):
    # Extra details captured on the website; folded into `notes` (no schema change needed).
    date_of_birth = serializers.CharField(required=False, allow_blank=True)
    sex = serializers.ChoiceField(choices=['', 'Male', 'Female'], required=False, allow_blank=True)
    previous_school = serializers.CharField(required=False, allow_blank=True, max_length=140)
    relationship = serializers.CharField(required=False, allow_blank=True, max_length=40)
    phone_token = serializers.CharField(required=False, allow_blank=True)
    wants_alerts = serializers.BooleanField(required=False, default=False)
    # Cognito-style expanded fields (all optional for backwards compatibility)
    student_email      = serializers.CharField(required=False, allow_blank=True, max_length=254)
    student_phone      = serializers.CharField(required=False, allow_blank=True, max_length=20)
    current_class      = serializers.CharField(required=False, allow_blank=True, max_length=40)
    address_line1      = serializers.CharField(required=False, allow_blank=True, max_length=160)
    address_line2      = serializers.CharField(required=False, allow_blank=True, max_length=160)
    town_city          = serializers.CharField(required=False, allow_blank=True, max_length=80)
    region             = serializers.CharField(required=False, allow_blank=True, max_length=40)
    ghana_post         = serializers.CharField(required=False, allow_blank=True, max_length=20)
    parent_address_line1 = serializers.CharField(required=False, allow_blank=True, max_length=160)
    parent_town_city     = serializers.CharField(required=False, allow_blank=True, max_length=80)
    parent_region        = serializers.CharField(required=False, allow_blank=True, max_length=40)
    parent2_name       = serializers.CharField(required=False, allow_blank=True, max_length=140)
    parent2_relationship = serializers.CharField(required=False, allow_blank=True, max_length=40)
    parent2_phone      = serializers.CharField(required=False, allow_blank=True, max_length=20)
    parent2_email      = serializers.CharField(required=False, allow_blank=True, max_length=254)

    class Meta:
        model = Enquiry
        fields = ('student_name', 'parent_name', 'phone', 'email', 'desired_class', 'notes',
                  'date_of_birth', 'sex', 'previous_school', 'relationship', 'phone_token', 'wants_alerts', 'student_email', 'student_phone', 'current_class', 'address_line1', 'address_line2', 'town_city', 'region', 'ghana_post', 'parent_address_line1', 'parent_town_city', 'parent_region', 'parent2_name', 'parent2_relationship', 'parent2_phone', 'parent2_email')
        extra_kwargs = {'email': {'required': False, 'allow_blank': True},
                        'desired_class': {'required': False, 'allow_blank': True},
                        'notes': {'required': False, 'allow_blank': True}}

    def validate_student_name(self, value):
        value = ' '.join(value.split())
        if len(value) < 2:
            raise serializers.ValidationError("Please enter the student's full name.")
        return value

    def validate_parent_name(self, value):
        value = ' '.join(value.split())
        if len(value) < 2:
            raise serializers.ValidationError("Please enter the parent or guardian's name.")
        return value

    def validate_phone(self, value):
        norm = normalise_gh_phone(value)
        if norm:
            return norm
        digits = ''.join(ch for ch in value if ch.isdigit())
        if not 9 <= len(digits) <= 15:
            raise serializers.ValidationError('Enter a valid phone number (9–15 digits).')
        return value.strip()

    def validate_email(self, value):
        return value.strip().lower()

    def validate_desired_class(self, value):
        return value.strip()

    def validate_notes(self, value):
        return value.strip()


class PublicApplyView(FriendlyThrottleMixin, APIView):
    """Admission application from the website → creates an Enquiry (status=new, source=website)."""
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [ApplyThrottle]

    def post(self, request):
        s = ApplySerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = dict(s.validated_data)
        # phone_token is used only for verification; everything else we pop
        # may have a destination column on the Enquiry model now (added in the
        # Cognito expansion), so promote them before create().
        dob_val = d.pop('date_of_birth', '') or None
        if isinstance(dob_val, str) and not dob_val.strip():
            dob_val = None
        sex_val = d.pop('sex', '')
        prev_val = d.pop('previous_school', '')
        rel_val = d.pop('relationship', '')
        extras = {
            'date_of_birth': dob_val,
            'sex': sex_val,
            'previous_school': prev_val,
            'relationship': rel_val,
            'phone_token': d.pop('phone_token', ''),
        }
        wants_alerts = bool(d.pop('wants_alerts', False))
        verified = bool(extras['phone_token']) and phone_token_valid(extras['phone_token'], d['phone'])
        lines = []

        lines.append('Phone verified by SMS: ' + ('yes' if verified else 'no'))
        if d.get('notes'):
            lines.append('')
            lines.append(d['notes'])
        d['notes'] = '\n'.join(lines)
        enq = Enquiry.objects.create(
            source='website', status='new',
            date_of_birth=extras.get('date_of_birth'),
            sex=extras.get('sex', '')[:10],
            previous_school=(extras.get('previous_school') or '')[:140],
            parent_relationship=(extras.get('relationship') or '')[:40],
            **d,
        )

        # Opt-in SMS alerts — only when the phone was verified by OTP in this flow
        if wants_alerts and verified:
            try:
                from news.alert_subscribers import AlertSubscriber
                sub, _ = AlertSubscriber.objects.get_or_create(
                    phone=d['phone'],
                    defaults={'label': d.get('parent_name', '')[:80], 'source_ip': (request.META.get('HTTP_X_FORWARDED_FOR') or request.META.get('REMOTE_ADDR') or '').split(',')[0].strip() or None},
                )
                sub.is_verified = True
                sub.is_active = True
                sub.unsubscribed_at = None
                sub.verified_at = sub.verified_at or timezone.now()
                sub.save()
            except Exception:
                pass

        return Response({'ok': True, 'reference': f'ENQ-{enq.id:05d}', 'phone_verified': verified},
                        status=status.HTTP_201_CREATED)


STATUS_STEPS = ['new', 'contacted', 'assessment', 'offered', 'enrolled']
STATUS_LABELS = {
    'new': ('Application received', 'We have your application and will be in touch.'),
    'contacted': ('We have been in touch', 'The admissions office has contacted you.'),
    'assessment': ('Assessment scheduled', 'A short screening or visit has been arranged.'),
    'offered': ('Offer made', 'A place has been offered. Please respond to complete enrolment.'),
    'enrolled': ('Enrolled', 'Welcome to NISDAS! Enrolment is complete.'),
    'declined': ('Not successful', 'We were unable to offer a place this time.'),
    'closed': ('Closed', 'This application has been closed.'),
}


class StatusThrottle(AnonRateThrottle):
    scope = 'public_status'
    rate = '30/hour'


class PublicStatusView(FriendlyThrottleMixin, APIView):
    """GET ?ref=ENQ-00012&phone=024… → application status timeline (reference + phone must match)."""
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [StatusThrottle]

    def get(self, request):
        ref = str(request.query_params.get('ref', '')).strip().upper()
        phone = normalise_gh_phone(str(request.query_params.get('phone', '')))
        m = re.fullmatch(r'(?:ENQ-?)?0*(\d+)', ref)
        if not m or not phone:
            return Response({'detail': 'Enter your reference (e.g. ENQ-00012) and the phone number you applied with.'}, status=400)
        enq = Enquiry.objects.filter(pk=int(m.group(1))).first()
        if not enq or normalise_gh_phone(enq.phone) != phone:
            return Response({'detail': 'We could not find an application with that reference and phone number.'}, status=404)
        label, desc = STATUS_LABELS.get(enq.status, (enq.get_status_display(), ''))
        idx = STATUS_STEPS.index(enq.status) if enq.status in STATUS_STEPS else None
        timeline = [{'key': k, 'label': STATUS_LABELS[k][0], 'done': idx is not None and i <= idx,
                     'current': idx == i} for i, k in enumerate(STATUS_STEPS)]
        first, _, last = enq.student_name.partition(' ')
        masked = first + (f' {last[0]}.' if last else '')
        return Response({
            'reference': f'ENQ-{enq.id:05d}',
            'student': masked,
            'desired_class': enq.desired_class,
            'submitted_at': enq.created_at,
            'updated_at': enq.updated_at,
            'status': enq.status, 'status_label': label, 'status_description': desc,
            'terminal': enq.status in ('declined', 'closed'),
            'timeline': timeline,
        })



# ─────────────────────────────────────────────────────────────────
# Public notice board — list + detail
# ─────────────────────────────────────────────────────────────────

class PublicAnnouncementListSerializer(serializers.ModelSerializer):
    """Compact row used by the list endpoint."""
    category_display = serializers.CharField(source='get_category_display', read_only=True)
    category_colour  = serializers.CharField(read_only=True)
    author_name      = serializers.SerializerMethodField()

    class Meta:
        model = Announcement
        fields = ('id', 'title', 'slug', 'summary', 'category', 'category_display',
                  'category_colour', 'is_pinned', 'published_at', 'author_name')

    def get_author_name(self, obj):
        a = obj.author
        return (getattr(a, 'full_name', '') or getattr(a, 'email', '') or '').strip() or None


class PublicAnnouncementDetailSerializer(serializers.ModelSerializer):
    category_display = serializers.CharField(source='get_category_display', read_only=True)
    category_colour  = serializers.CharField(read_only=True)
    cover_image      = serializers.SerializerMethodField()
    author_name      = serializers.SerializerMethodField()

    class Meta:
        model = Announcement
        fields = ('id', 'title', 'slug', 'summary', 'body', 'category', 'category_display',
                  'category_colour', 'is_pinned', 'published_at', 'cover_image', 'author_name')

    def get_cover_image(self, obj):
        if obj.cover_image:
            request = self.context.get('request')
            url = obj.cover_image.url
            return request.build_absolute_uri(url) if request else url
        return None

    def get_author_name(self, obj):
        a = obj.author
        return (getattr(a, 'full_name', '') or getattr(a, 'email', '') or '').strip() or None


def _public_queryset():
    """Published announcements visible to anonymous visitors."""
    now = timezone.now()
    return (Announcement.objects
            .filter(status='published', visibility__in=['all', 'public'])
            .filter(published_at__lte=now)
            .exclude(expires_at__lt=now))


class PublicAnnouncementListView(APIView):
    """GET /api/v1/public/announcements/ — notice board, paginated.

    Query params:
      q         — case-insensitive text search in title + summary + body
      category  — filter by one category key (general, academic, event, …)
      page      — 1-based page number (default 1)
      page_size — up to 50 per page (default 12)
    """
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def get(self, request):
        qs = _public_queryset()

        q = (request.query_params.get('q') or '').strip()
        if q:
            from django.db.models import Q
            qs = qs.filter(Q(title__icontains=q) | Q(summary__icontains=q) | Q(body__icontains=q))

        cat = (request.query_params.get('category') or '').strip()
        if cat:
            qs = qs.filter(category=cat)

        try:
            page = max(1, int(request.query_params.get('page') or 1))
            page_size = min(50, max(1, int(request.query_params.get('page_size') or 12)))
        except (TypeError, ValueError):
            page, page_size = 1, 12

        total = qs.count()
        start = (page - 1) * page_size
        rows = list(qs[start:start + page_size])

        # Collect counts per category for the filter chips on the frontend
        from django.db.models import Count
        cats = list(_public_queryset()
                    .values('category').annotate(n=Count('id')).order_by('-n'))
        # Pretty-label each
        from news.models import CATEGORY_CHOICES, CATEGORY_COLOURS
        label_map = dict(CATEGORY_CHOICES)
        categories = [{
            'key': c['category'], 'label': label_map.get(c['category'], c['category'].title()),
            'colour': CATEGORY_COLOURS.get(c['category'], '#64748b'),
            'count': c['n'],
        } for c in cats]

        return Response({
            'results': PublicAnnouncementListSerializer(rows, many=True).data,
            'total': total,
            'page': page,
            'page_size': page_size,
            'has_next': start + page_size < total,
            'categories': categories,
        })


class PublicAnnouncementDetailView(APIView):
    """GET /api/v1/public/announcements/<pk>/ — a single announcement."""
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def get(self, request, pk):
        obj = _public_queryset().filter(pk=pk).first()
        if not obj:
            return Response({'detail': 'Announcement not found.'}, status=404)
        return Response(PublicAnnouncementDetailSerializer(obj, context={'request': request}).data)



# ─────────────────────────────────────────────────────────────────
# RSS feed for public announcements
# ─────────────────────────────────────────────────────────────────

from django.http import HttpResponse
from django.utils.feedgenerator import Rss201rev2Feed
from django.urls import reverse
from rest_framework.views import APIView


class PublicAnnouncementRSSView(APIView):
    """GET /api/v1/public/announcements.rss — RSS 2.0 feed of the last 30 announcements."""
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def get(self, request):
        now = timezone.now()
        qs = (Announcement.objects
              .filter(status='published', visibility__in=['all', 'public'])
              .filter(published_at__lte=now)
              .exclude(expires_at__lt=now)
              .order_by('-is_pinned', '-published_at')[:30])

        school = SchoolProfile.objects.first()
        school_name = school.name if school else 'NISDAS'
        base = request.build_absolute_uri('/').rstrip('/')

        feed = Rss201rev2Feed(
            title=f'{school_name} · Announcements',
            link=f'{base}/announcements',
            description=f'Latest school announcements from {school_name}.',
            language='en',
        )
        for a in qs:
            feed.add_item(
                title=a.title,
                link=f'{base}/announcements/{a.pk}',
                description=a.summary or a.body[:300],
                pubdate=a.published_at,
                unique_id=f'{base}/announcements/{a.pk}',
                categories=[a.get_category_display()],
            )
        return HttpResponse(feed.writeString('utf-8'), content_type='application/rss+xml; charset=utf-8')
