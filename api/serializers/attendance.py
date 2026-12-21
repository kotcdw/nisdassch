from rest_framework import serializers
from attendance.models import Session, Record


class AttendanceRecordSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source='student.full_name', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = Record
        fields = '__all__'


class AttendanceSessionSerializer(serializers.ModelSerializer):
    class_name = serializers.CharField(source='school_class.name', read_only=True)
    term_name = serializers.CharField(source='term.name', read_only=True)
    taken_by_name = serializers.CharField(source='taken_by.full_name', read_only=True)
    records = AttendanceRecordSerializer(many=True, read_only=True)

    class Meta:
        model = Session
        fields = '__all__'
