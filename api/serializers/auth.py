from rest_framework import serializers
from django.contrib.auth import authenticate
from accounts.models import User


class UserSerializer(serializers.ModelSerializer):
    # The modules this account may reach. The sidebar, the router and the
    # profile page all read this, so there is one answer, not three.
    modules = serializers.SerializerMethodField()
    is_super_admin = serializers.BooleanField(read_only=True)
    role_label = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = ('id', 'email', 'full_name', 'role', 'role_label', 'phone', 'avatar',
                  'is_active', 'is_staff', 'is_super_admin', 'modules', 'date_joined',
                  'privacy_accepted_at', 'privacy_accepted_version', 'must_change_password')
        # Roles and activation are changed through the Super Administrator's
        # own endpoint (/users/manage/<id>/), never through this serializer.
        read_only_fields = ('id', 'date_joined', 'is_staff', 'role', 'is_active')

    def get_modules(self, obj):
        return obj.allowed_modules


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)

    def validate(self, data):
        email = User.objects.filter(email__iexact=data['email'].strip()).values_list('email', flat=True).first()
        user = authenticate(username=email, password=data['password']) if email else None
        if not user or not user.is_active:
            raise serializers.ValidationError({'detail': 'Invalid email or password.'})
        data['user'] = user
        return data
