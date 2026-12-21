"""Web Push subscription endpoints (VAPID)."""
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from messaging.models import PushSubscription
from messaging.webpush import get_vapid_keys, send_push_to_user, subscribe, unsubscribe


class PushKeyView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        public_key, _private, subject = get_vapid_keys()
        return Response({'public_key': public_key, 'subject': subject, 'configured': bool(public_key)})


class PushSubscribeView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        data = request.data or {}
        subscription = data.get('subscription') if isinstance(data.get('subscription'), dict) else data
        try:
            sub = subscribe(request.user, subscription, request.META.get('HTTP_USER_AGENT', ''))
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=400)
        return Response({'ok': True, 'id': sub.id}, status=201)


class PushUnsubscribeView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        endpoint = (request.data or {}).get('endpoint')
        if not endpoint:
            return Response({'detail': 'endpoint is required.'}, status=400)
        unsubscribe(endpoint)
        return Response({'ok': True})


class PushStatusView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({
            'subscriptions': PushSubscription.objects.filter(user=request.user, is_active=True).count(),
            'total': PushSubscription.objects.filter(user=request.user).count(),
            'vapid_configured': bool(get_vapid_keys()[0]),
        })


class PushTestView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        pub, _priv, _subject = get_vapid_keys()
        sent = send_push_to_user(
            request.user, 'NISDAS test notification',
            'Web Push is working. You will receive absence, fee and results alerts here.',
            url='/portal' if request.user.role in ('parent', 'student') else '/dashboard', kind='test')
        return Response({'ok': True, 'sent': sent, 'vapid_public_key': pub[:20] + '…'})
