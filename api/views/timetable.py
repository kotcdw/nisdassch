"""Timetable generator, clash report, subject loads and substitutions."""

from django.utils.dateparse import parse_date
from rest_framework import status, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.audit import log_audit
from accounts.models import Role, User
from api.permissions import IsSchoolAdmin, IsStaffMember, StaffReadAdminWrite
from api.scoping import request_campus_id, scope_by_class
from api.serializers.timetable import SubjectLoadSerializer, SubstitutionSerializer
from schoolsettings.models import SchoolClass
from timetable.generator import DEFAULT_DAYS, find_clashes, generate
from timetable.models import Lesson, Period, SubjectLoad, Substitution

TEACHING_ROLES = [Role.TEACHER, Role.HEAD]


def _days(raw):
    try:
        days = sorted({int(d) for d in (raw or DEFAULT_DAYS)})
    except (TypeError, ValueError):
        return None
    return days if days and all(1 <= d <= 6 for d in days) else None


class SubjectLoadViewSet(viewsets.ModelViewSet):
    queryset = SubjectLoad.objects.select_related('school_class', 'subject', 'teacher').all()
    serializer_class = SubjectLoadSerializer
    permission_classes = [StaffReadAdminWrite]
    pagination_class = None

    def get_queryset(self):
        qs = scope_by_class(super().get_queryset(), self.request.user)
        p = self.request.query_params
        if p.get('class'):
            qs = qs.filter(school_class_id=p['class'])
        if p.get('teacher'):
            qs = qs.filter(teacher_id=p['teacher'])
        cid = request_campus_id(self.request)
        return qs.filter(school_class__campus_id=cid) if cid else qs


class SubstitutionViewSet(viewsets.ModelViewSet):
    queryset = Substitution.objects.select_related(
        'lesson__school_class', 'lesson__subject', 'lesson__period', 'lesson__teacher', 'substitute').all()
    serializer_class = SubstitutionSerializer
    permission_classes = [StaffReadAdminWrite]
    pagination_class = None

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if p.get('date'):
            qs = qs.filter(date=p['date'])
        if p.get('from'):
            qs = qs.filter(date__gte=p['from'])
        if p.get('to'):
            qs = qs.filter(date__lte=p['to'])
        if p.get('teacher'):
            qs = qs.filter(substitute_id=p['teacher'])
        user = self.request.user
        if getattr(user, 'role', None) == Role.TEACHER and not user.is_school_admin:
            from django.db.models import Q
            qs = qs.filter(Q(substitute=user) | Q(lesson__teacher=user))
        return qs

    def perform_create(self, serializer):
        sub = serializer.save(created_by=self.request.user)
        log_audit(self.request.user, 'create', f'Cover arranged: {sub}', entity='timetable.Substitution', object_id=sub.pk)


class TimetableGenerateView(APIView):
    """POST {classes: [ids] | "all", days: [1..5], replace: bool, apply: bool}.

    Without apply the result is a preview and nothing is saved.
    """
    permission_classes = [IsSchoolAdmin]

    def post(self, request):
        raw = request.data.get('classes') or 'all'
        if raw == 'all':
            qs = SchoolClass.objects.all()
            cid = request_campus_id(request)
            if cid:
                qs = qs.filter(campus_id=cid)
            class_ids = list(qs.values_list('id', flat=True))
        else:
            try:
                class_ids = [int(c) for c in raw]
            except (TypeError, ValueError):
                return Response({'detail': 'classes must be a list of class ids or "all".'}, status=400)
        if not class_ids:
            return Response({'detail': 'Choose at least one class.'}, status=400)
        days = _days(request.data.get('days'))
        if days is None:
            return Response({'detail': 'days must be numbers from 1 (Monday) to 6 (Saturday).'}, status=400)
        if not Period.objects.filter(is_break=False).exists():
            return Response({'detail': 'Add the school\'s periods first.'}, status=400)
        if not SubjectLoad.objects.filter(school_class_id__in=class_ids).exists():
            return Response({'detail': 'Set how many periods each class has of each subject first.'}, status=400)
        replace = str(request.data.get('replace', True)).lower() not in ('false', '0', 'no')
        apply = str(request.data.get('apply', False)).lower() in ('true', '1', 'yes')
        result = generate(class_ids, days=days, replace=replace, apply=apply)
        if apply:
            log_audit(request.user, 'generate', f'Timetable generated for {len(class_ids)} class(es): '
                      f'{len(result["placed"])} lessons placed, {len(result["unplaced"])} not placed',
                      entity='timetable.Lesson', details={'classes': class_ids, 'replace': replace})
        return Response(result)


class TimetableClashView(APIView):
    """Teacher and room double bookings, and loads that cannot fit."""
    permission_classes = [IsStaffMember]

    def get(self, request):
        days = _days(request.query_params.getlist('days') or None)
        return Response(find_clashes(days or DEFAULT_DAYS))


class FreeTeachersView(APIView):
    """GET ?day=1&period=3[&date=2026-12-21] → teachers free in that slot."""
    permission_classes = [IsStaffMember]

    def get(self, request):
        p = request.query_params
        try:
            day, period = int(p.get('day')), int(p.get('period'))
        except (TypeError, ValueError):
            return Response({'detail': 'day and period are required.'}, status=400)
        busy = set(Lesson.objects.filter(day=day, period_id=period).exclude(teacher=None)
                   .values_list('teacher_id', flat=True))
        when = parse_date(p.get('date') or '')
        if when:
            busy |= set(Substitution.objects.filter(date=when, lesson__period_id=period)
                        .exclude(substitute=None).values_list('substitute_id', flat=True))
        teachers = User.objects.filter(role__in=TEACHING_ROLES, is_active=True).exclude(id__in=busy).order_by('full_name')
        weekly = {}
        for tid in Lesson.objects.filter(teacher__in=teachers).values_list('teacher_id', flat=True):
            weekly[tid] = weekly.get(tid, 0) + 1
        out = [{'id': t.id, 'full_name': t.full_name, 'lessons_per_week': weekly.get(t.id, 0)} for t in teachers]
        out.sort(key=lambda r: (r['lessons_per_week'], r['full_name']))
        return Response(out)


class CoverPlanView(APIView):
    """A teacher is away on a date: list their lessons with suggested cover.

    GET ?teacher=<id>&date=YYYY-MM-DD  → plan (nothing saved)
    POST {teacher, date, reason, assign: true} → saves a substitution for
    every lesson that has a free teacher, least-loaded first.
    """
    permission_classes = [IsStaffMember]

    def _plan(self, teacher_id, when):
        day = when.isoweekday()
        lessons = (Lesson.objects.filter(teacher_id=teacher_id, day=day)
                   .select_related('school_class', 'subject', 'period').order_by('period__position'))
        existing = {s.lesson_id: s for s in Substitution.objects.filter(date=when, lesson__in=lessons)}
        load = {}
        for tid in Lesson.objects.exclude(teacher=None).values_list('teacher_id', flat=True):
            load[tid] = load.get(tid, 0) + 1
        taken = set()   # (teacher, period) picked earlier in this plan
        for s in existing.values():
            if s.substitute_id:
                taken.add((s.substitute_id, s.lesson.period_id))
        candidates = list(User.objects.filter(role__in=TEACHING_ROLES, is_active=True)
                          .exclude(id=teacher_id).order_by('full_name'))
        rows = []
        for l in lessons:
            busy = set(Lesson.objects.filter(day=day, period=l.period).exclude(teacher=None)
                       .values_list('teacher_id', flat=True))
            busy |= set(Substitution.objects.filter(date=when, lesson__period=l.period)
                        .exclude(substitute=None).values_list('substitute_id', flat=True))
            free = [c for c in candidates if c.id not in busy and (c.id, l.period_id) not in taken]
            free.sort(key=lambda c: (load.get(c.id, 0), c.full_name))
            current = existing.get(l.id)
            suggestion = None
            if current and current.substitute_id:
                suggestion = current.substitute
            elif free:
                suggestion = free[0]
                taken.add((suggestion.id, l.period_id))
                load[suggestion.id] = load.get(suggestion.id, 0) + 1   # share the cover out
            rows.append({
                'lesson': l.id, 'class_name': l.school_class.name, 'subject_name': l.subject.name,
                'period': l.period_id, 'period_name': l.period.name,
                'start_time': l.period.start_time.strftime('%H:%M'),
                'substitution': current.id if current else None,
                'suggested': {'id': suggestion.id, 'full_name': suggestion.full_name} if suggestion else None,
                'free': [{'id': c.id, 'full_name': c.full_name} for c in free[:8]],
            })
        return rows

    def _args(self, data):
        try:
            teacher_id = int(data.get('teacher'))
        except (TypeError, ValueError):
            return None, None, 'teacher is required.'
        when = parse_date(str(data.get('date') or ''))
        if not when:
            return None, None, 'date is required (YYYY-MM-DD).'
        return teacher_id, when, None

    def get(self, request):
        teacher_id, when, err = self._args(request.query_params)
        if err:
            return Response({'detail': err}, status=400)
        return Response({'date': when.isoformat(), 'day': when.isoweekday(), 'lessons': self._plan(teacher_id, when)})

    def post(self, request):
        if not request.user.is_school_admin:
            return Response({'detail': 'Only school administrators can arrange cover.'}, status=403)
        teacher_id, when, err = self._args(request.data)
        if err:
            return Response({'detail': err}, status=400)
        reason = str(request.data.get('reason') or '')[:120]
        made = 0
        for row in self._plan(teacher_id, when):
            if row['substitution'] or not row['suggested']:
                continue
            Substitution.objects.create(lesson_id=row['lesson'], date=when, substitute_id=row['suggested']['id'],
                                        reason=reason, created_by=request.user)
            made += 1
        if made:
            log_audit(request.user, 'create', f'Cover arranged for {made} lesson(s) on {when}',
                      entity='timetable.Substitution', details={'teacher': teacher_id, 'date': when.isoformat()})
        return Response({'created': made, 'date': when.isoformat(), 'lessons': self._plan(teacher_id, when)},
                        status=status.HTTP_201_CREATED if made else 200)
