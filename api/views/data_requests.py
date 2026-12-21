"""Public endpoint: a visitor submits a data-subject request from /privacy.

Captures the request with minimal validation, stamps the source IP, and
returns 200 so the Privacy page can show a thank-you card.
"""
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from accounts.data_request_model import DataSubjectRequest


def _client_ip(request):
    forwarded = (request.META.get('HTTP_X_FORWARDED_FOR') or '').split(',')[0].strip()
    return forwarded or (request.META.get('REMOTE_ADDR') or '').strip() or None


class _DataRequestThrottle(SimpleRateThrottle):
    scope = 'data_request'
    rate = '3/hour'
    def get_cache_key(self, request, view):
        return f'throttle:dsr:{request.META.get("REMOTE_ADDR", "")}'


class DataSubjectRequestView(APIView):
    """POST /api/v1/public/data-request/."""
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [_DataRequestThrottle]

    def post(self, request):
        d = request.data or {}
        kind = (d.get('kind') or 'access').strip()
        full_name = (d.get('full_name') or '').strip()
        email = (d.get('email') or '').strip().lower()
        phone = (d.get('phone') or '').strip()
        if not full_name:
            return Response({'detail': 'We need the name of the person asking.'}, status=400)
        if not email and not phone:
            return Response({'detail': 'We need an email or phone number to reach you.'}, status=400)
        valid_kinds = {'access', 'correction', 'deletion', 'objection', 'withdraw'}
        if kind not in valid_kinds:
            kind = 'access'

        DataSubjectRequest.objects.create(
            kind=kind,
            full_name=full_name[:160],
            relation=(d.get('relation') or '').strip()[:120],
            email=email[:254],
            phone=phone[:24],
            detail=(d.get('detail') or '').strip()[:2000],
            source_ip=_client_ip(request),
        )
        return Response({
            'ok': True,
            'message': 'Thank you. The DPO will reach out within 40 days as the Data Protection Act requires.'
        }, status=200)
