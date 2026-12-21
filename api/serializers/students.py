from rest_framework import serializers
from students.models import Student, Guardian


class GuardianSerializer(serializers.ModelSerializer):
    class Meta:
        model = Guardian
        fields = '__all__'


class StudentListSerializer(serializers.ModelSerializer):
    class_name = serializers.CharField(source='school_class.name', read_only=True)
    program_name = serializers.SerializerMethodField()
    initials = serializers.CharField(read_only=True)
    has_photo = serializers.SerializerMethodField()
    stage_display = serializers.CharField(source='get_stage_display', read_only=True)
    primary_guardian = serializers.SerializerMethodField()
    guardian_phone = serializers.SerializerMethodField()

    class Meta:
        model = Student
        fields = ('id', 'admission_no', 'full_name', 'gender', 'has_photo', 'school_class', 'class_name',
                  'program_name', 'stage', 'stage_display', 'is_active', 'initials', 'admission_date',
                  'primary_guardian', 'guardian_phone')

    def get_has_photo(self, obj):
        return bool(obj.photo)

    def _primary(self, obj):
        gs = list(obj.guardians.all())
        return next((g for g in gs if getattr(g, 'is_primary', False)), gs[0] if gs else None)

    def get_primary_guardian(self, obj):
        g = self._primary(obj); return g.name if g else None

    def get_guardian_phone(self, obj):
        g = self._primary(obj); return g.phone if g else None

    def get_program_name(self, obj):
        return obj.school_class.program.name if obj.school_class and obj.school_class.program else None


class StudentSerializer(serializers.ModelSerializer):
    guardians = GuardianSerializer(many=True, read_only=True)
    class_name = serializers.CharField(source='school_class.name', read_only=True)
    campus_name = serializers.CharField(source='campus.name', read_only=True)
    has_photo = serializers.SerializerMethodField()
    stage_display = serializers.CharField(source='get_stage_display', read_only=True)

    class Meta:
        model = Student
        exclude = ('photo',)   # served by /students/<id>/photo/, which checks permission
        # Left blank on create, the next number (NIS/<year>/NNNN) is given.
        extra_kwargs = {'admission_no': {'required': False, 'allow_blank': True}}

    def validate_admission_no(self, v):
        v = (v or '').strip()
        if not v and self.instance is not None:
            raise serializers.ValidationError('A pupil must keep an admission number.')
        return v

    def get_has_photo(self, obj):
        return bool(obj.photo)

    def validate_ghana_card_no(self, v):
        v = (v or '').strip().upper()
        if v:
            import re
            if not re.fullmatch(r'GHA-\d{9}-\d', v):
                raise serializers.ValidationError('A Ghana Card number looks like GHA-123456789-0.')
        return v
