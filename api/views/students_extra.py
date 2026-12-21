"""Student information extras: photo, class history, year-end rollover,
ID cards and the discipline/behaviour log."""
from io import BytesIO

from django.core.files.base import ContentFile
from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from rest_framework import serializers, viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.audit import log_audit
from api.permissions import IsSchoolAdmin, IsStaffMember, StudentPermission
from api.scoping import accessible_class_ids, scope_students
from schoolsettings.models import AcademicYear, SchoolClass
from students import rollover
from students.idcards import id_cards_pdf
from students.models import ClassHistory, DisciplineRecord, Student

MAX_PHOTO_BYTES = 5 * 1024 * 1024


def _student_for(request, pk):
    """The pupil, if this user may see them (teachers: their own classes)."""
    qs = scope_students(Student.objects.all(), request.user)
    return qs.filter(pk=pk).first()


# ---------------------------------------------------------------- photo
class StudentPhotoView(APIView):
    """GET the passport photo; POST a new one (admins); DELETE it (admins).

    Served through the API rather than /media so the bearer token is
    checked: a pupil's photograph is personal data.
    """
    permission_classes = [StudentPermission]

    def get(self, request, pk):
        s = _student_for(request, pk)
        if not s or not s.photo:
            return Response({'detail': 'No photograph on file.'}, status=404)
        try:
            s.photo.open('rb')
            data = s.photo.read()
            s.photo.close()
        except Exception:
            return Response({'detail': 'The photograph file is missing.'}, status=404)
        resp = HttpResponse(data, content_type='image/jpeg')
        resp['Cache-Control'] = 'private, max-age=300'
        return resp

    def post(self, request, pk):
        s = _student_for(request, pk)
        if not s:
            return Response({'detail': 'Pupil not found.'}, status=404)
        upload = request.FILES.get('photo') or request.FILES.get('file')
        if not upload:
            return Response({'detail': 'Choose a photograph to upload.'}, status=400)
        if upload.size > MAX_PHOTO_BYTES:
            return Response({'detail': 'That photograph is larger than 5 MB.'}, status=400)
        from PIL import Image, ImageOps
        try:
            img = Image.open(upload)
            img.load()
        except Exception:
            return Response({'detail': 'That file is not a photograph (use JPG or PNG).'}, status=400)
        # Upright, passport-ish crop (3:4), at most 480x640, saved as JPEG.
        img = ImageOps.exif_transpose(img).convert('RGB')
        img = ImageOps.fit(img, (480, 640), method=Image.LANCZOS, centering=(0.5, 0.35))
        out = BytesIO()
        img.save(out, 'JPEG', quality=85)
        if s.photo:
            try:
                s.photo.storage.delete(s.photo.name)
            except Exception:
                pass
        safe_no = ''.join(ch if ch.isalnum() else '-' for ch in s.admission_no)
        s.photo.save(f'{safe_no}.jpg', ContentFile(out.getvalue()), save=True)
        log_audit(request.user, 'student.photo', entity='Student', object_id=s.id,
                  summary=f'Updated the photograph of {s.full_name}')
        return Response({'has_photo': True})

    def delete(self, request, pk):
        s = _student_for(request, pk)
        if not s:
            return Response({'detail': 'Pupil not found.'}, status=404)
        if s.photo:
            s.photo.delete(save=True)
        return Response(status=204)


# ---------------------------------------------------------------- history
class ClassHistorySerializer(serializers.ModelSerializer):
    outcome_display = serializers.CharField(source='get_outcome_display', read_only=True)
    recorded_by_name = serializers.CharField(source='recorded_by.full_name', read_only=True, default='')

    class Meta:
        model = ClassHistory
        fields = ('id', 'year_name', 'class_name', 'outcome', 'outcome_display', 'next_class_name',
                  'note', 'recorded_by_name', 'created_at')


class StudentHistoryView(APIView):
    """A pupil's class history plus their behaviour totals."""
    permission_classes = [StudentPermission]

    def get(self, request, pk):
        s = _student_for(request, pk)
        if not s:
            return Response({'detail': 'Pupil not found.'}, status=404)
        agg = s.discipline.aggregate(
            incidents=Count('id', filter=Q(kind=DisciplineRecord.Kind.INCIDENT)),
            merits=Count('id', filter=Q(kind=DisciplineRecord.Kind.MERIT)),
            points=Sum('points'))
        return Response({
            'history': ClassHistorySerializer(s.class_history.select_related('recorded_by'), many=True).data,
            'current': {'class_name': s.school_class.name if s.school_class else None,
                        'admission_date': s.admission_date},
            'behaviour': {'incidents': agg['incidents'] or 0, 'merits': agg['merits'] or 0,
                          'points': agg['points'] or 0},
        })


# ---------------------------------------------------------------- rollover
class RolloverView(APIView):
    """Year-end promotion of one class.

    GET  ?class=<id>[&year=<id>]  → pupils with a suggested decision
    POST {school_class, to_class?, year?, decisions: {student_id: promote|repeat|graduate|withdraw}, note?}
    """
    permission_classes = [IsSchoolAdmin]

    def _year(self, raw):
        if raw in (None, ''):
            return None
        y = AcademicYear.objects.filter(pk=raw).first()
        if not y:
            raise ValidationError({'detail': 'That academic year was not found.'})
        return y

    def get(self, request):
        if request.query_params.get('summary'):
            return Response(rollover.summary(self._year(request.query_params.get('year'))))
        cls = SchoolClass.objects.filter(pk=request.query_params.get('class') or 0).first()
        if not cls:
            return Response({'detail': 'Choose a class.'}, status=400)
        data = rollover.preview(cls, self._year(request.query_params.get('year')))
        data['classes'] = [{'id': c.id, 'name': c.name} for c in
                           SchoolClass.objects.filter(is_active=True).order_by('program__level', 'order', 'name')]
        return Response(data)

    def post(self, request):
        d = request.data
        cls = SchoolClass.objects.filter(pk=d.get('school_class') or 0).first()
        if not cls:
            return Response({'detail': 'Choose the class to roll over.'}, status=400)
        to = None
        if d.get('to_class'):
            to = SchoolClass.objects.filter(pk=d.get('to_class')).first()
            if not to:
                return Response({'detail': 'The class to move to was not found.'}, status=400)
        decisions = d.get('decisions')
        if not isinstance(decisions, dict):
            return Response({'detail': 'Send the decisions as {pupil id: decision}.'}, status=400)
        try:
            result = rollover.apply(cls, decisions, to_class=to, year=self._year(d.get('year')),
                                    user=request.user, note=str(d.get('note') or ''))
        except rollover.RolloverError as exc:
            return Response({'detail': str(exc)}, status=400)
        c = result['counts']
        log_audit(request.user, 'student.rollover', entity='SchoolClass', object_id=cls.id,
                  summary=(f'Year-end rollover of {cls.name}: {c["promote"]} promoted, {c["repeat"]} repeating, '
                           f'{c["graduate"]} graduated, {c["withdraw"]} withdrawn'),
                  details=result)
        return Response(result)


# ---------------------------------------------------------------- ID cards
class IdCardsView(APIView):
    """GET ?class=<id> | ?student=<id> | ?ids=1,2,3  → printable PDF of ID cards."""
    permission_classes = [IsStaffMember]

    def get(self, request):
        p = request.query_params
        qs = scope_students(Student.objects.select_related('school_class').prefetch_related('guardians'),
                            request.user)
        if p.get('student'):
            qs = qs.filter(pk=p['student'])
        elif p.get('ids'):
            ids = [i for i in str(p['ids']).split(',') if i.strip().isdigit()]
            qs = qs.filter(pk__in=ids)
        elif p.get('class'):
            qs = qs.filter(school_class_id=p['class'], is_active=True)
        else:
            return Response({'detail': 'Choose a class or a pupil.'}, status=400)
        students = list(qs.order_by('full_name')[:400])
        if not students:
            return Response({'detail': 'No pupils found to print.'}, status=404)
        year = AcademicYear.objects.filter(is_current=True).first()
        content = id_cards_pdf(students, year.name if year else '')
        name = 'id-cards'
        if p.get('student') and len(students) == 1:
            name = f'id-card-{students[0].admission_no.replace("/", "-")}'
        elif p.get('class') and students[0].school_class:
            name = f'id-cards-{students[0].school_class.name.replace(" ", "-")}'
        resp = HttpResponse(content, content_type='application/pdf')
        resp['Content-Disposition'] = f'attachment; filename="{name}.pdf"'
        return resp


# ---------------------------------------------------------------- discipline
class DisciplineSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source='student.full_name', read_only=True)
    admission_no = serializers.CharField(source='student.admission_no', read_only=True)
    class_name = serializers.CharField(source='student.school_class.name', read_only=True, default='')
    kind_display = serializers.CharField(source='get_kind_display', read_only=True)
    category_display = serializers.CharField(source='get_category_display', read_only=True)
    action_display = serializers.CharField(source='get_action_display', read_only=True)
    severity_display = serializers.CharField(source='get_severity_display', read_only=True)
    recorded_by_name = serializers.CharField(source='recorded_by.full_name', read_only=True, default='')

    class Meta:
        model = DisciplineRecord
        fields = ('id', 'student', 'student_name', 'admission_no', 'class_name', 'date', 'kind', 'kind_display',
                  'category', 'category_display', 'severity', 'severity_display', 'description', 'action',
                  'action_display', 'action_note', 'points', 'parent_informed', 'resolved',
                  'recorded_by', 'recorded_by_name', 'created_at')
        read_only_fields = ('recorded_by', 'created_at')

    def validate_description(self, v):
        if len((v or '').strip()) < 3:
            raise serializers.ValidationError('Say briefly what happened.')
        return v.strip()


class DisciplinePermission(BasePermission):
    """Staff read; admins and teachers record; admins or the recorder edit."""
    message = 'You do not have permission to change behaviour records.'

    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return IsStaffMember().has_permission(request, view)
        return bool(u.is_school_admin or getattr(u, 'role', None) == 'teacher')

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        u = request.user
        return bool(u.is_school_admin or obj.recorded_by_id == u.id)


class DisciplineViewSet(viewsets.ModelViewSet):
    serializer_class = DisciplineSerializer
    permission_classes = [DisciplinePermission]

    def get_queryset(self):
        qs = DisciplineRecord.objects.select_related('student__school_class', 'recorded_by')
        qs = scope_students(qs, self.request.user, field='student__school_class')
        p = self.request.query_params
        if p.get('student'):
            qs = qs.filter(student_id=p['student'])
        if p.get('class'):
            qs = qs.filter(student__school_class_id=p['class'])
        if p.get('kind'):
            qs = qs.filter(kind=p['kind'])
        if p.get('date_from'):
            qs = qs.filter(date__gte=p['date_from'])
        if p.get('date_to'):
            qs = qs.filter(date__lte=p['date_to'])
        if p.get('open') == 'true':
            qs = qs.filter(resolved=False, kind=DisciplineRecord.Kind.INCIDENT)
        return qs

    def _check_student(self, student):
        ids = accessible_class_ids(self.request.user)
        if ids is not None and student.school_class_id not in ids:
            raise PermissionDenied('You can only record behaviour for pupils in your classes.')

    def perform_create(self, serializer):
        self._check_student(serializer.validated_data['student'])
        rec = serializer.save(recorded_by=self.request.user)
        log_audit(self.request.user, 'discipline.add', entity='DisciplineRecord', object_id=rec.id,
                  summary=f'{rec.get_kind_display()} for {rec.student.full_name}: {rec.get_category_display()}')

    def perform_update(self, serializer):
        if 'student' in serializer.validated_data:
            self._check_student(serializer.validated_data['student'])
        serializer.save()

    def perform_destroy(self, instance):
        log_audit(self.request.user, 'discipline.delete', entity='DisciplineRecord', object_id=instance.id,
                  summary=f'Deleted a behaviour record for {instance.student.full_name}')
        instance.delete()
