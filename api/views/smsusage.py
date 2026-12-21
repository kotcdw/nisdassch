"""SMS usage monitor: how many messages went out, how many failed, how many units were used."""
import math
from datetime import timedelta

from django.db.models import Count
from django.db.models.functions import TruncMonth
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from api.permissions import CanSendMessages
from messaging.models import SmsMessage
from schoolsettings.models import SchoolProfile, Term


def units(body):
    """SMS units for one message: 160 characters each (153 when split)."""
    n = len(body or '')
    if n <= 160:
        return 1
    return math.ceil(n / 153)


def _block(qs):
    rows = list(qs.values('status', 'body'))
    out = {'messages': len(rows), 'units': 0, 'sent': 0, 'delivered': 0, 'failed': 0, 'queued': 0}
    for r in rows:
        out['units'] += units(r['body'])
        if r['status'] in out:
            out[r['status']] += 1
    return out


class SmsUsageView(APIView):
    permission_classes = [CanSendMessages]

    def get(self, request):
        today = timezone.localdate()
        term = Term.objects.filter(is_current=True).first()
        base = SmsMessage.objects.all()
        periods = [
            {'key': 'today', 'label': 'Today', **_block(base.filter(created_at__date=today))},
            {'key': 'month', 'label': 'This month', **_block(base.filter(created_at__date__gte=today.replace(day=1)))},
        ]
        if term:
            periods.append({'key': 'term', 'label': f'This term ({term.get_name_display()})',
                            **_block(base.filter(created_at__date__gte=term.start_date, created_at__date__lte=term.end_date))})
        periods.append({'key': 'all', 'label': 'All time', **_block(base)})

        start = (today.replace(day=1) - timedelta(days=150)).replace(day=1)
        monthly = {}
        for m in base.filter(created_at__date__gte=start).values('created_at', 'body', 'status'):
            k = timezone.localtime(m['created_at']).strftime('%Y-%m')
            b = monthly.setdefault(k, {'month': timezone.localtime(m['created_at']).strftime('%b %Y'), 'messages': 0, 'units': 0, 'failed': 0})
            b['messages'] += 1
            b['units'] += units(m['body'])
            b['failed'] += 1 if m['status'] == 'failed' else 0
        by_campaign = [{'campaign': r['campaign__name'] or 'Automatic (receipts, absence alerts, reminders)', 'messages': r['n']}
                       for r in base.values('campaign__name').annotate(n=Count('id')).order_by('-n')[:10]]
        recent_failed = [{'phone': m.phone, 'name': m.recipient_name, 'reason': m.provider_response, 'at': m.created_at}
                         for m in base.filter(status='failed')[:10]]
        school = SchoolProfile.load()
        return Response({
            'sender_id': school.sms_sender_id or school.short_name,
            'provider': school.sms_provider,
            'periods': periods,
            'monthly': [monthly[k] for k in sorted(monthly)],
            'by_campaign': by_campaign,
            'recent_failed': recent_failed,
        })
