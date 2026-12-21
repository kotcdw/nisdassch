from rest_framework import serializers
from exams.models import ExamType, Exam, ExamPaper, Score


class ExamTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExamType
        fields = '__all__'


class ScoreSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source='student.full_name', read_only=True)
    student_admission = serializers.CharField(source='student.admission_no', read_only=True)

    class Meta:
        model = Score
        fields = '__all__'
        # who marked it is taken from the signed-in user, never from the request
        read_only_fields = ('graded_by', 'graded_at')


class ExamPaperSerializer(serializers.ModelSerializer):
    subject_name = serializers.CharField(source='subject.name', read_only=True)
    scores_entered = serializers.SerializerMethodField()
    average = serializers.SerializerMethodField()

    class Meta:
        model = ExamPaper
        fields = '__all__'

    # Both of these are annotated onto the queryset by ExamViewSet, so a
    # list of exams costs one query instead of two per paper. The fallback
    # keeps a single ExamPaper fetched on its own working.
    def get_scores_entered(self, obj):
        n = getattr(obj, '_scores_entered', None)
        if n is not None:
            return n
        return obj.scores.filter(raw_score__isnull=False).count()

    def get_average(self, obj):
        if hasattr(obj, '_average'):
            return round(float(obj._average), 1) if obj._average is not None else None
        from django.db.models import Avg
        avg = obj.scores.filter(raw_score__isnull=False, absent=False).aggregate(a=Avg('raw_score'))['a']
        return round(float(avg), 1) if avg is not None else None


class ExamSerializer(serializers.ModelSerializer):
    exam_type_name = serializers.CharField(source='exam_type.name', read_only=True)
    class_name = serializers.CharField(source='school_class.name', read_only=True)
    term_name = serializers.CharField(source='term.name', read_only=True)
    papers = ExamPaperSerializer(many=True, read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    approval_state = serializers.CharField(read_only=True)
    submitted_by_name = serializers.CharField(source='submitted_by.full_name', read_only=True, default='')
    approved_by_name = serializers.CharField(source='approved_by.full_name', read_only=True, default='')

    class Meta:
        model = Exam
        fields = '__all__'
        read_only_fields = ('submitted_at', 'submitted_by', 'approved_at', 'approved_by', 'approval_note')
