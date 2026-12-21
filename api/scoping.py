"""Role-aware data scoping helpers.

Administrators/head/bursar retain school-wide visibility. Teachers are limited to
classes they are class teacher of or teach a lesson in.
"""
from accounts.models import Role


def is_teacher_only(user):
    return bool(
        user and getattr(user, 'is_authenticated', False)
        and getattr(user, 'role', None) == Role.TEACHER
        and not getattr(user, 'is_school_admin', False)
    )


def accessible_class_ids(user):
    """Return a set of class ids for teachers, None for unrestricted staff, empty set otherwise."""
    if not user or not getattr(user, 'is_authenticated', False):
        return set()
    if getattr(user, 'is_school_admin', False) or getattr(user, 'role', None) in {
        Role.SUPER_ADMIN, Role.HEAD, Role.ADMIN, Role.BURSAR,
    }:
        return None
    if getattr(user, 'role', None) == Role.TEACHER:
        from schoolsettings.models import SchoolClass
        from timetable.models import Lesson, SubjectLoad
        ids = set(SchoolClass.objects.filter(class_teacher=user).values_list('id', flat=True))
        ids |= set(Lesson.objects.filter(teacher=user).values_list('school_class_id', flat=True))
        ids |= set(SubjectLoad.objects.filter(teacher=user).values_list('school_class_id', flat=True))
        return ids
    return set()


from django.db.models import Q


def request_campus_id(request):
    """Campus id selected by the client via ?campus= or X-Campus-Id header."""
    if request is None:
        return None
    raw = None
    if hasattr(request, 'query_params'):
        raw = request.query_params.get('campus')
    if not raw and hasattr(request, 'GET'):
        raw = request.GET.get('campus')
    if not raw:
        try:
            raw = request.headers.get('X-Campus-Id')
        except Exception:
            raw = None
    try:
        value = int(str(raw).strip())
        return value if value > 0 else None
    except (TypeError, ValueError):
        return None


def filter_campus_students(qs, request):
    cid = request_campus_id(request)
    if not cid:
        return qs
    return qs.filter(Q(campus_id=cid) | Q(campus__isnull=True, school_class__campus_id=cid))


def filter_campus_classes(qs, request):
    cid = request_campus_id(request)
    return qs.filter(campus_id=cid) if cid else qs


def filter_campus_staff(qs, request):
    cid = request_campus_id(request)
    return qs.filter(Q(campus_id=cid) | Q(campus__isnull=True)) if cid else qs


def scope_classes(queryset, user):
    ids = accessible_class_ids(user)
    return queryset if ids is None else queryset.filter(id__in=ids)


def scope_by_class(queryset, user, field='school_class'):
    ids = accessible_class_ids(user)
    return queryset if ids is None else queryset.filter(**{f'{field}__in': ids})


def scope_students(queryset, user, field='school_class'):
    ids = accessible_class_ids(user)
    return queryset if ids is None else queryset.filter(**{f'{field}__in': ids})


# ───────────── Results: separation of duties (enter → approve → publish) ─────────────
def can_use_class(user, class_id):
    """True if the user may work with this class (teachers: only their own classes)."""
    ids = accessible_class_ids(user)
    return ids is None or (class_id is not None and int(class_id) in ids)


def require_class(user, class_id, what='this class'):
    from rest_framework.exceptions import PermissionDenied
    if not can_use_class(user, class_id):
        raise PermissionDenied(f'You can only work with classes you teach, not {what}.')


def require_unpublished(exam):
    """Scores of approved (published) results are frozen. The head sends them back first."""
    from rest_framework.exceptions import ValidationError
    if exam is not None and exam.status == 'published':
        raise ValidationError({'detail': 'These results are approved and published, so marks cannot be changed. '
                                         'Ask the head to send them back first ("Return" on the approval).'})
