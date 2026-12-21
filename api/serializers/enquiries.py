from rest_framework import serializers
from enquiries.models import Enquiry, EnquiryDocument, VisitorLog


class EnquiryDocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = EnquiryDocument
        fields = '__all__'


class EnquirySerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    assigned_to_name = serializers.CharField(source='assigned_to.full_name', read_only=True)
    student = serializers.PrimaryKeyRelatedField(read_only=True)
    student_admission_no = serializers.CharField(source='student.admission_no', read_only=True, default=None)
    documents = EnquiryDocumentSerializer(many=True, read_only=True)

    class Meta:
        model = Enquiry
        fields = '__all__'


class VisitorLogSerializer(serializers.ModelSerializer):
    purpose_display = serializers.CharField(source='get_purpose_display', read_only=True)

    class Meta:
        model = VisitorLog
        fields = '__all__'
