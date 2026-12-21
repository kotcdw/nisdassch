from rest_framework import serializers

from integrations.models import BankStatementImport, BankStatementLine, Integration, IntegrationSubmission


class IntegrationSerializer(serializers.ModelSerializer):
    status = serializers.CharField(read_only=True)
    api_key_set = serializers.SerializerMethodField()
    client_secret_set = serializers.SerializerMethodField()

    class Meta:
        model = Integration
        fields = '__all__'
        extra_kwargs = {
            'api_key': {'write_only': True, 'required': False},
            'client_secret': {'write_only': True, 'required': False},
        }

    def get_api_key_set(self, obj):
        return bool(obj.api_key)

    def get_client_secret_set(self, obj):
        return bool(obj.client_secret)

    def update(self, instance, validated_data):
        for secret in ('api_key', 'client_secret'):
            if secret in validated_data and not validated_data[secret]:
                validated_data.pop(secret)
        return super().update(instance, validated_data)


class IntegrationSubmissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = IntegrationSubmission
        fields = '__all__'


class BankStatementLineSerializer(serializers.ModelSerializer):
    invoice_number = serializers.CharField(source='matched_invoice.number', read_only=True)

    class Meta:
        model = BankStatementLine
        fields = '__all__'


class BankStatementImportSerializer(serializers.ModelSerializer):
    lines = BankStatementLineSerializer(many=True, read_only=True)
    imported_by_name = serializers.CharField(source='imported_by.full_name', read_only=True)

    class Meta:
        model = BankStatementImport
        fields = '__all__'
