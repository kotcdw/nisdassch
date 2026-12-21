from rest_framework import serializers
from results.models import ReportRemark, CommentTemplate


class ReportRemarkSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source='student.full_name', read_only=True)
    exam_name = serializers.CharField(source='exam.name', read_only=True)

    class Meta:
        model = ReportRemark
        fields = '__all__'


class CommentTemplateSerializer(serializers.ModelSerializer):
    category_display = serializers.CharField(source='get_category_display', read_only=True)

    class Meta:
        model = CommentTemplate
        fields = ('id', 'category', 'category_display', 'text', 'is_active', 'created_at')
