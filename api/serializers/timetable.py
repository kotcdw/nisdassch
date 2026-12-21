from rest_framework import serializers
from timetable.models import Subject, Period, Lesson, SubjectLoad, Substitution


class SubjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = Subject
        fields = '__all__'


class PeriodSerializer(serializers.ModelSerializer):
    class Meta:
        model = Period
        fields = '__all__'
        ordering = ['position']


class LessonSerializer(serializers.ModelSerializer):
    subject_name = serializers.CharField(source='subject.name', read_only=True)
    subject_color = serializers.CharField(source='subject.color', read_only=True)
    teacher_name = serializers.CharField(source='teacher.full_name', read_only=True)
    class_name = serializers.CharField(source='school_class.name', read_only=True)
    day_display = serializers.CharField(source='get_day_display', read_only=True)
    period_name = serializers.CharField(source='period.name', read_only=True)

    class Meta:
        model = Lesson
        fields = '__all__'

    def validate(self, attrs):
        instance = self.instance
        def current(field):
            return attrs.get(field, getattr(instance, field, None))
        day = current('day'); period = current('period')
        school_class = current('school_class'); teacher = current('teacher')
        room = (current('room') or '').strip()
        if not day or not period:
            return attrs
        qs = Lesson.objects.filter(day=day, period=period)
        if instance:
            qs = qs.exclude(pk=instance.pk)
        if school_class and qs.filter(school_class=school_class).exists():
            raise serializers.ValidationError({'period': 'This class already has a lesson in that period.'})
        if teacher and qs.filter(teacher=teacher).exists():
            raise serializers.ValidationError({'teacher': 'This teacher is already teaching another class in that period.'})
        if room and qs.filter(room__iexact=room).exists():
            raise serializers.ValidationError({'room': 'This room is already in use in that period.'})
        return attrs


class SubjectLoadSerializer(serializers.ModelSerializer):
    subject_name = serializers.CharField(source='subject.name', read_only=True)
    subject_color = serializers.CharField(source='subject.color', read_only=True)
    teacher_name = serializers.CharField(source='teacher.full_name', read_only=True, default='')
    class_name = serializers.CharField(source='school_class.name', read_only=True)

    class Meta:
        model = SubjectLoad
        fields = '__all__'

    def validate_periods_per_week(self, v):
        if v < 1 or v > 40:
            raise serializers.ValidationError('Use between 1 and 40 periods a week.')
        return v


class SubstitutionSerializer(serializers.ModelSerializer):
    substitute_name = serializers.CharField(source='substitute.full_name', read_only=True, default='')
    teacher_name = serializers.CharField(source='lesson.teacher.full_name', read_only=True, default='')
    class_name = serializers.CharField(source='lesson.school_class.name', read_only=True)
    subject_name = serializers.CharField(source='lesson.subject.name', read_only=True)
    period_name = serializers.CharField(source='lesson.period.name', read_only=True)
    period_position = serializers.IntegerField(source='lesson.period.position', read_only=True)

    class Meta:
        model = Substitution
        fields = '__all__'
        read_only_fields = ['created_by', 'created_at']

    def validate(self, attrs):
        lesson = attrs.get('lesson', getattr(self.instance, 'lesson', None))
        date = attrs.get('date', getattr(self.instance, 'date', None))
        sub = attrs.get('substitute', getattr(self.instance, 'substitute', None))
        if lesson and date and date.isoweekday() != lesson.day:
            raise serializers.ValidationError({'date': f'That lesson is on {lesson.get_day_display()}, not this date.'})
        if lesson and sub:
            if sub.id == lesson.teacher_id:
                raise serializers.ValidationError({'substitute': 'Choose someone other than the usual teacher.'})
            if Lesson.objects.filter(day=lesson.day, period=lesson.period, teacher=sub).exclude(pk=lesson.pk).exists():
                raise serializers.ValidationError({'substitute': 'This teacher has their own lesson in that period.'})
            busy = Substitution.objects.filter(date=date, substitute=sub, lesson__period=lesson.period)
            if self.instance:
                busy = busy.exclude(pk=self.instance.pk)
            if busy.exists():
                raise serializers.ValidationError({'substitute': 'This teacher is already covering another class in that period.'})
        return attrs
