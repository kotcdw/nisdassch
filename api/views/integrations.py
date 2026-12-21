"""External integration endpoints — configuration, preview, submission and bank reconciliation."""
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.audit import log_audit
from api.permissions import CanSeeFees, IsSchoolAdmin
from api.serializers.integrations import (
    BankStatementImportSerializer, IntegrationSerializer, IntegrationSubmissionSerializer,
)
from integrations.models import BankStatementImport, Integration, IntegrationSubmission
from integrations.services import (
    build_payload, ensure_integrations, import_bank_statement, submit, test_connection,
)


def _get_integration(key):
    ensure_integrations()
    return Integration.objects.filter(key=key).first()


class IntegrationListView(APIView):
    permission_classes = [IsSchoolAdmin]

    def get(self, request):
        ensure_integrations()
        return Response({'results': IntegrationSerializer(Integration.objects.all(), many=True).data})


class IntegrationDetailView(APIView):
    permission_classes = [IsSchoolAdmin]

    def get(self, request, pk):
        obj = Integration.objects.filter(pk=pk).first()
        if not obj:
            return Response({'detail': 'Integration not found.'}, status=404)
        return Response(IntegrationSerializer(obj).data)

    def patch(self, request, pk):
        obj = Integration.objects.filter(pk=pk).first()
        if not obj:
            return Response({'detail': 'Integration not found.'}, status=404)
        ser = IntegrationSerializer(obj, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        log_audit(request.user, 'integration.updated', f'Integration {obj.name} updated',
                  entity='integration', object_id=obj.id)
        return Response(ser.data)


class IntegrationTestView(APIView):
    permission_classes = [IsSchoolAdmin]

    def post(self, request, pk):
        obj = Integration.objects.filter(pk=pk).first()
        if not obj:
            return Response({'detail': 'Integration not found.'}, status=404)
        result = test_connection(obj)
        return Response(result)


class IntegrationPreviewView(APIView):
    permission_classes = [IsSchoolAdmin]

    def get(self, request, pk):
        obj = Integration.objects.filter(pk=pk).first()
        if not obj:
            return Response({'detail': 'Integration not found.'}, status=404)
        payload, ref = build_payload(obj.key, request, request.query_params)
        return Response({'reference': ref, 'payload': payload})


class IntegrationSubmitView(APIView):
    permission_classes = [IsSchoolAdmin]

    def post(self, request, pk):
        obj = Integration.objects.filter(pk=pk).first()
        if not obj:
            return Response({'detail': 'Integration not found.'}, status=404)
        payload, ref = build_payload(obj.key, request, request.data)
        sub = submit(obj, payload, ref, user=request.user)
        log_audit(request.user, 'integration.submitted',
                  f'{obj.name} submission {sub.reference} → {sub.get_status_display()}',
                  entity='integration', object_id=obj.id, details={'submission': sub.id, 'status': sub.status})
        return Response(IntegrationSubmissionSerializer(sub).data, status=201)


class IntegrationSubmissionListView(APIView):
    permission_classes = [IsSchoolAdmin]

    def get(self, request, pk=None):
        qs = IntegrationSubmission.objects.select_related('integration').all()[:100]
        if pk:
            qs = IntegrationSubmission.objects.filter(integration_id=pk)[:100]
        return Response({'results': IntegrationSubmissionSerializer(qs, many=True).data})


class BankStatementImportView(APIView):
    permission_classes = [CanSeeFees]

    def get(self, request):
        imports = BankStatementImport.objects.select_related('imported_by').prefetch_related('lines').all()[:30]
        return Response({'results': BankStatementImportSerializer(imports, many=True).data})

    def post(self, request):
        upload = request.FILES.get('file')
        bank_name = (request.data.get('bank_name') or 'Bank').strip()
        if not upload:
            return Response({'detail': 'Upload a CSV bank statement.'}, status=400)
        try:
            content = upload.read().decode('utf-8-sig')
        except UnicodeDecodeError:
            content = upload.read().decode('latin-1', errors='replace')
        imp = import_bank_statement(bank_name, upload.name, content, user=request.user)
        log_audit(request.user, 'bank.statement.imported',
                  f'Bank statement imported: {imp.rows_total} rows, {imp.rows_matched} matched',
                  entity='bank_statement', object_id=imp.id,
                  details={'matched': imp.rows_matched, 'unmatched': imp.rows_unmatched})
        return Response(BankStatementImportSerializer(imp).data, status=201)
