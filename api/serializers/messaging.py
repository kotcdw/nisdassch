from rest_framework import serializers
from messaging.models import EmailLog, Notification, SmsTemplate, SmsCampaign, SmsMessage


class SmsTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = SmsTemplate
        fields = '__all__'


class SmsMessageSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model = SmsMessage
        fields = '__all__'


class NotificationSerializer(serializers.ModelSerializer):
    kind_display = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = '__all__'

    def get_kind_display(self, obj):
        return obj.kind.replace('_', ' ').capitalize()


class EmailLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmailLog
        fields = '__all__'


class SmsCampaignSerializer(serializers.ModelSerializer):
    template_name = serializers.CharField(source='template.name', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    scope_display = serializers.CharField(source='get_scope_display', read_only=True)

    class Meta:
        model = SmsCampaign
        fields = '__all__'
