"""Year-end rollover: move a class up in one step and keep the history.

``preview`` lists every pupil on roll in a class with a suggested
decision (taken from the promotion decision on their latest report
card in that year, when there is one) and the class they would move
to. ``apply`` carries out the decisions the school confirms, writes a
ClassHistory line for each pupil and never runs twice for the same
pupil, class and year.
"""
from django.db import transaction
from django.utils import timezone

from schoolsettings.models import AcademicYear, SchoolClass
from students.models import AdmissionStage, ClassHistory, Student

DECISIONS = ('promote', 'repeat', 'graduate', 'withdraw')
_OUTCOME = {
    'promote': ClassHistory.Outcome.PROMOTED,
    'repeat': ClassHistory.Outcome.REPEATED,
    'graduate': ClassHistory.Outcome.GRADUATED,
    'withdraw': ClassHistory.Outcome.WITHDRAWN,
}


class RolloverError(ValueError):
    pass


def current_year():
    return AcademicYear.objects.filter(is_current=True).first() or AcademicYear.objects.first()


def next_class(school_class):
    """The class after this one in the school's own order, or None for the top class."""
    ordered = list(SchoolClass.objects.filter(is_active=True)
                   .order_by('program__level', 'order', 'name')
                   .values_list('id', flat=True))
    if school_class.id not in ordered:
        return None
    i = ordered.index(school_class.id)
    if i + 1 >= len(ordered):
        return None
    return SchoolClass.objects.get(pk=ordered[i + 1])


def _report_decisions(school_class, year):
    """student_id -> promotion decision on the latest report card this year."""
    from results.models import ReportRemark
    qs = ReportRemark.objects.filter(exam__school_class=school_class)
    if year:
        qs = qs.filter(exam__term__academic_year=year)
    out = {}
    for r in qs.order_by('exam__term__start_date', 'exam__end_date', 'id'):
        out[r.student_id] = r.promotion   # later rows win
    return out


def _done_ids(school_class, year):
    """Pupils whose year-end decision for this year is already recorded,
    in this class or the one they came from. A pupil promoted into this
    class earlier today must not be promoted a second time, so the
    order in which classes are rolled over doesn't matter."""
    qs = ClassHistory.objects.filter(student__school_class=school_class)
    qs = qs.filter(academic_year=year) if year else qs.filter(school_class=school_class)
    return set(qs.values_list('student_id', flat=True))


def preview(school_class, year=None):
    year = year or current_year()
    to = next_class(school_class)
    decisions = _report_decisions(school_class, year)
    done = _done_ids(school_class, year)
    pupils = []
    for s in Student.objects.filter(school_class=school_class, is_active=True).order_by('full_name'):
        report = decisions.get(s.id, '')
        if report == 'repeat':
            suggest = 'repeat'
        elif to is None:
            suggest = 'graduate'
        else:
            suggest = 'promote'
        pupils.append({
            'id': s.id, 'full_name': s.full_name, 'admission_no': s.admission_no,
            'report_decision': report or 'none', 'suggested': suggest,
            'already_done': s.id in done,
        })
    return {
        'school_class': {'id': school_class.id, 'name': school_class.name},
        'academic_year': {'id': year.id, 'name': year.name} if year else None,
        'next_class': {'id': to.id, 'name': to.name} if to else None,
        'is_top_class': to is None,
        'students': pupils,
    }


def apply(school_class, decisions, *, to_class=None, year=None, user=None, note=''):
    """Carry out ``decisions`` ({student_id: promote|repeat|graduate|withdraw}).

    Returns counts per decision and the pupils skipped because their
    rollover for this class and year was already recorded.
    """
    year = year or current_year()
    clean = {}
    for sid, d in (decisions or {}).items():
        try:
            sid = int(sid)
        except (TypeError, ValueError):
            raise RolloverError('Each decision must name a pupil by id.')
        if d not in DECISIONS:
            raise RolloverError(f'"{d}" is not a decision. Use promote, repeat, graduate or withdraw.')
        clean[sid] = d
    if not clean:
        raise RolloverError('Choose what happens to at least one pupil.')
    if 'promote' in clean.values():
        if to_class is None:
            raise RolloverError('Choose the class the promoted pupils move to.')
        if to_class.id == school_class.id:
            raise RolloverError('Promoted pupils must move to a different class. Mark them "repeat" to keep them here.')

    pupils = {s.id: s for s in Student.objects.filter(school_class=school_class, id__in=clean.keys())}
    missing = set(clean) - set(pupils)
    if missing:
        raise RolloverError(f'{len(missing)} of the chosen pupils are not in {school_class.name}.')

    done = _done_ids(school_class, year)
    counts = {d: 0 for d in DECISIONS}
    skipped = []
    today = timezone.localdate()
    with transaction.atomic():
        for sid, d in clean.items():
            s = pupils[sid]
            if sid in done:
                skipped.append(s.full_name)
                continue
            ClassHistory.objects.create(
                student=s, academic_year=year, school_class=school_class,
                class_name=school_class.name, year_name=year.name if year else '',
                outcome=_OUTCOME[d],
                next_class_name=to_class.name if (d == 'promote' and to_class) else (school_class.name if d == 'repeat' else ''),
                note=note[:240], recorded_by=user if getattr(user, 'is_authenticated', False) else None,
            )
            if d == 'promote':
                s.school_class = to_class
                if to_class.campus_id:
                    s.campus_id = to_class.campus_id
                s.save(update_fields=['school_class', 'campus', 'updated_at'])
            elif d == 'graduate':
                s.stage = AdmissionStage.GRADUATED
                s.is_active = False
                s.leaving_date = today
                s.leaving_reason = s.leaving_reason or 'Completed the final class'
                s.save(update_fields=['stage', 'is_active', 'leaving_date', 'leaving_reason', 'updated_at'])
            elif d == 'withdraw':
                s.stage = AdmissionStage.WITHDRAWN
                s.is_active = False
                s.leaving_date = today
                s.leaving_reason = s.leaving_reason or (note[:160] or 'Withdrawn at year end')
                s.save(update_fields=['stage', 'is_active', 'leaving_date', 'leaving_reason', 'updated_at'])
            counts[d] += 1
    return {'counts': counts, 'skipped': skipped,
            'academic_year': year.name if year else None,
            'to_class': to_class.name if to_class else None}


def summary(year=None):
    """Every active class in school order, with pupils on roll and how many already have
    this year's decision, so the office can see which classes are still to do."""
    from django.db.models import Count, Q
    year = year or current_year()
    classes = (SchoolClass.objects.filter(is_active=True).order_by('program__level', 'order', 'name')
               .annotate(on_roll=Count('students', filter=Q(students__is_active=True))))
    done = {}
    if year:
        for cid in ClassHistory.objects.filter(academic_year=year).values_list('school_class_id', flat=True):
            done[cid] = done.get(cid, 0) + 1
    ordered = list(classes)
    out = []
    for i, c in enumerate(ordered):
        out.append({'id': c.id, 'name': c.name, 'on_roll': c.on_roll, 'done': done.get(c.id, 0),
                    'next_class': ordered[i + 1].name if i + 1 < len(ordered) else None})
    return {'academic_year': {'id': year.id, 'name': year.name} if year else None, 'classes': out}
