from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.audit import log_audit
from api.notifications import queue_email, queue_sms
from api.permissions import IsSchoolAdmin
from api.serializers.enquiries import EnquirySerializer
from enquiries.models import Enquiry


class EnquiryOfferView(APIView):
    permission_classes = [IsSchoolAdmin]

    def post(self, request, pk):
        enq = Enquiry.objects.filter(pk=pk).first()
        if not enq:
            return Response({'detail': 'Enquiry not found.'}, status=404)
        enq.status = 'offered'
        enq.offer_sent_at = timezone.now()
        enq.save(update_fields=['status', 'offer_sent_at', 'updated_at'])
        subject = 'Admission offer — Naylor International S.D.A School'
        body = (f'Dear {enq.parent_name},\n\nWe are pleased to offer a place to {enq.student_name}'
                f'{(" in " + enq.desired_class) if enq.desired_class else ""}.\n'
                f'Reference: ENQ-{enq.id:05d}. Please contact the admissions office to complete enrolment.\n\n'
                'Naylor International S.D.A School')
        if enq.email:
            queue_email(enq.email, subject, body, kind='admission')
        if enq.phone:
            queue_sms(enq.phone, body[:320], recipient_name=enq.parent_name)
        log_audit(request.user, 'enquiry.offer', f'Admission offer sent to {enq.parent_name} for {enq.student_name}',
                  entity='enquiry', object_id=enq.id, details={'email': bool(enq.email), 'sms': bool(enq.phone)})
        return Response({'ok': True, 'enquiry': EnquirySerializer(enq).data})
