"""Admissions workflow helpers — converting an enrolled enquiry to a student."""
import re

from django.db import transaction
from django.utils import timezone

from enquiries.models import Enquiry
from schoolsettings.models import SchoolClass
from students.models import Guardian, Student


def _match_class(desired_class):
    """Best-effort match of the free-text desired class to a SchoolClass row."""
    name = (desired_class or '').strip()
    if not name:
        return None
    cls = SchoolClass.objects.filter(name__iexact=name).first()
    if cls:
        return cls

    norm = re.sub(r'\s+', ' ', name).lower()
    target = None
    m = re.match(r'^(?:primary|basic|class)\s*([1-6])$', norm)
    if m:
        target = f'Class {m.group(1)}'
    else:
        m = re.match(r'^(?:jhs|junior high)\s*([1-3])$', norm)
        if m:
            target = f'JHS {m.group(1)}'
        else:
            m = re.match(r'^(?:kg|kindergarten)\s*([12])$', norm)
            if m:
                target = f'KG {m.group(1)}'
    if target:
        return SchoolClass.objects.filter(name__iexact=target).first()
    return None


def _next_admission_no():
    """Next sequential admission number in the school's NIS/<year>/0001 format."""
    year = timezone.localdate().year
    prefix = f'NIS/{year}/'
    highest = 0
    for number in Student.objects.filter(admission_no__startswith=prefix).values_list('admission_no', flat=True):
        tail = number[len(prefix):]
        if tail.isdigit():
            highest = max(highest, int(tail))
    seq = highest + 1
    while Student.objects.filter(admission_no=f'{prefix}{seq:04d}').exists():
        seq += 1
    return f'{prefix}{seq:04d}'


def enroll_enquiry(enquiry):
    """Create (once) the Student + primary Guardian for an enrolled enquiry.

    Returns the linked Student. Safe to call repeatedly and from the API or
    Django admin; the Enquiry.student link prevents duplicate student records.
    """
    if enquiry.student_id:
        return enquiry.student

    with transaction.atomic():
        fresh = Enquiry.objects.select_for_update().select_related('student').get(pk=enquiry.pk)
        if fresh.student_id:
            enquiry.student = fresh.student
            return fresh.student

        school_class = _match_class(fresh.desired_class)
        note_lines = [f'Admitted from enquiry ENQ-{fresh.id:05d}.']
        if fresh.desired_class and not school_class:
            note_lines.append(f'Requested class: {fresh.desired_class}.')
        if fresh.notes:
            note_lines.append(f'Enquiry notes: {fresh.notes}')

        student = Student.objects.create(
            admission_no=_next_admission_no(),
            full_name=fresh.student_name.strip(),
            school_class=school_class,
            admission_date=timezone.localdate(),
            stage='enrolled',
            is_active=True,
            notes='\n'.join(note_lines),
        )

        if fresh.parent_name or fresh.phone or fresh.email:
            Guardian.objects.create(
                student=student,
                name=(fresh.parent_name or '').strip() or 'Parent / Guardian',
                relationship=Guardian.Relationship.GUARDIAN,
                phone=(fresh.phone or '').strip(),
                email=(fresh.email or '').strip().lower(),
                is_primary=True,
            )

        fresh.student = student
        fresh.save(update_fields=['student', 'updated_at'])
        enquiry.student = student
        return student
