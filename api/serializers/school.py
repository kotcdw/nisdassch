from rest_framework import serializers
from schoolsettings.models import Campus, SchoolProfile, AcademicYear, Term, Program, SchoolClass, GradeType, GradeScale


class CampusSerializer(serializers.ModelSerializer):
    class Meta:
        model = Campus
        fields = '__all__'


class SchoolProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = SchoolProfile
        fields = '__all__'


class AcademicYearSerializer(serializers.ModelSerializer):
    class Meta:
        model = AcademicYear
        fields = '__all__'


class TermSerializer(serializers.ModelSerializer):
    year_name = serializers.CharField(source='academic_year.name', read_only=True)
    academic_year_name = serializers.CharField(source='academic_year.name', read_only=True)
    name_display = serializers.CharField(source='get_name_display', read_only=True)

    class Meta:
        model = Term
        fields = '__all__'


class ProgramSerializer(serializers.ModelSerializer):
    class Meta:
        model = Program
        fields = '__all__'


class SchoolClassSerializer(serializers.ModelSerializer):
    program_name = serializers.CharField(source='program.name', read_only=True)
    campus_name = serializers.CharField(source='campus.name', read_only=True)
    student_count = serializers.IntegerField(source='students.count', read_only=True)
    class_teacher_name = serializers.CharField(source='class_teacher.full_name', read_only=True, default='')
    grade_scale_name = serializers.CharField(source='grade_scale.name', read_only=True, default='')

    class Meta:
        model = SchoolClass
        fields = '__all__'


class GradeTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = GradeType
        fields = '__all__'


class GradeScaleSerializer(serializers.ModelSerializer):
    grade_count = serializers.IntegerField(source='grades.count', read_only=True)
    class_ids = serializers.SerializerMethodField()

    class Meta:
        model = GradeScale
        fields = ('id', 'name', 'description', 'grade_count', 'class_ids', 'created_at')

    def get_class_ids(self, obj):
        return list(obj.classes.values_list('id', flat=True))
