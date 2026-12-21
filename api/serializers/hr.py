from rest_framework import serializers
from accounts.models import CustomRole, Role, User
from hr.models import Department, StaffProfile, LeaveRequest, PayrollRun, Payslip


class DepartmentSerializer(serializers.ModelSerializer):
    head_name = serializers.CharField(source='head.full_name', read_only=True)

    class Meta:
        model = Department
        fields = '__all__'


class StaffProfileSerializer(serializers.ModelSerializer):
    """A staff member and their sign-in account, created and edited together.

    full_name, email, phone, role and custom_role live on the user account;
    the rest is the HR profile.
    """
    full_name = serializers.CharField(source='user.full_name')
    email = serializers.EmailField(source='user.email')
    phone = serializers.CharField(source='user.phone', required=False, allow_blank=True)
    role = serializers.CharField(source='user.role', required=False)
    custom_role = serializers.PrimaryKeyRelatedField(source='user.custom_role', required=False, allow_null=True,
                                                     queryset=CustomRole.objects.all())
    role_label = serializers.CharField(source='user.role_label', read_only=True)
    user_active = serializers.BooleanField(source='user.is_active', read_only=True)
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    department_name = serializers.CharField(source='department.name', read_only=True)
    campus_name = serializers.CharField(source='campus.name', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    class_teacher_of = serializers.SerializerMethodField()
    subjects = serializers.SerializerMethodField()

    class Meta:
        model = StaffProfile
        fields = '__all__'
        read_only_fields = ('user', 'staff_no')

    def get_class_teacher_of(self, obj):
        return [c.name for c in obj.user.classes_as_teacher.all()]

    def get_subjects(self, obj):
        return [f'{l.subject.name} · {l.school_class.name}'
                for l in obj.user.subject_loads.select_related('subject', 'school_class')]

    def validate(self, data):
        u = data.get('user', {})
        req = self.context.get('request')
        actor = getattr(req, 'user', None)
        role = u.get('role')
        if role is not None:
            if role not in dict(Role.choices) or role in (Role.PARENT, Role.STUDENT):
                raise serializers.ValidationError({'role': 'Pick a staff role.'})
            if role == Role.SUPER_ADMIN and not (actor and actor.is_super_admin):
                raise serializers.ValidationError({'role': 'Only the Super Administrator can make someone a Super Administrator.'})
            if role in (Role.HEAD, Role.ADMIN) and not (actor and actor.is_school_admin):
                raise serializers.ValidationError({'role': 'Only school administrators can give that role.'})
        email = u.get('email')
        if email:
            qs = User.objects.filter(email__iexact=email.strip())
            if self.instance:
                qs = qs.exclude(pk=self.instance.user_id)
            if qs.exists():
                raise serializers.ValidationError({'email': 'Another account already uses this email.'})
        pw = data.get('password')
        if pw:
            from django.contrib.auth.password_validation import validate_password
            from django.core.exceptions import ValidationError as DjVE
            try:
                validate_password(pw)
            except DjVE as e:
                raise serializers.ValidationError({'password': list(e.messages)})
        return data

    @staticmethod
    def _apply_role(user, u):
        custom = u.get('custom_role', 'unset')
        if custom != 'unset':
            user.custom_role = custom
            if custom is not None:
                user.role = custom.base_role
        if u.get('role') and (custom == 'unset' or custom is None):
            user.role = u['role']
        if custom != 'unset' or u.get('role'):
            user.is_staff = user.role in (Role.SUPER_ADMIN, Role.HEAD, Role.ADMIN)
            user.is_superuser = user.role == Role.SUPER_ADMIN

    def create(self, validated):
        u = validated.pop('user', {})
        pw = validated.pop('password', '') or None
        user = User.objects.create_user(email=u['email'].strip().lower(), password=pw,
                                        full_name=u['full_name'].strip(), role=u.get('role') or Role.TEACHER,
                                        phone=(u.get('phone') or '').strip())
        self._apply_role(user, u)
        user.save()
        return StaffProfile.objects.create(user=user, **validated)

    def update(self, instance, validated):
        u = validated.pop('user', {})
        pw = validated.pop('password', '')
        user = instance.user
        for f in ('full_name', 'phone'):
            if f in u:
                setattr(user, f, (u[f] or '').strip())
        if u.get('email'):
            user.email = u['email'].strip().lower()
        self._apply_role(user, u)
        if pw:
            user.set_password(pw)
        user.save()
        return super().update(instance, validated)


class LeaveRequestSerializer(serializers.ModelSerializer):
    staff_name = serializers.CharField(source='staff.user.full_name', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    leave_type_display = serializers.CharField(source='get_leave_type_display', read_only=True)

    class Meta:
        model = LeaveRequest
        fields = '__all__'


class PayrollRunSerializer(serializers.ModelSerializer):
    processed_by_name = serializers.CharField(source='processed_by.full_name', read_only=True)

    class Meta:
        model = PayrollRun
        fields = '__all__'


class PayslipSerializer(serializers.ModelSerializer):
    staff_name = serializers.CharField(source='staff.user.full_name', read_only=True)
    staff_no = serializers.CharField(source='staff.staff_no', read_only=True)
    period = serializers.SerializerMethodField()

    class Meta:
        model = Payslip
        fields = '__all__'

    def get_period(self, obj):
        return f'{obj.run.year}-{obj.run.month:02d}'
