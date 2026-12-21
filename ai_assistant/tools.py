"""
Tools the LLM can call while generating lesson notes.

Each tool is a plain Python function that takes JSON-safe arguments and returns
a JSON-safe dict. SCHEMAS is the registry the LLM sees; HANDLERS routes a tool
call back to the Python implementation.
"""
from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

from django.utils import timezone


# ────────────────────────────────────────────────────────────────────
# Schemas (OpenAI / Anthropic / Gemini all accept this shape)
# ────────────────────────────────────────────────────────────────────

SCHEMAS = [
    {
        'name': 'get_syllabus_strand',
        'description': 'Return the GES sub-strands and content indicators for a subject at a given level.',
        'parameters': {
            'type': 'object',
            'properties': {
                'subject': {'type': 'string', 'description': 'Subject name, e.g. "Mathematics"'},
                'level':   {'type': 'string', 'description': 'One of: KG, Primary, JHS'},
                'strand':  {'type': 'string', 'description': 'Optional strand name to narrow the result'},
            },
            'required': ['subject', 'level'],
        },
    },
    {
        'name': 'recent_lessons',
        'description': 'Return the most recent lesson plans the teacher wrote for the same class and subject.',
        'parameters': {
            'type': 'object',
            'properties': {
                'class_name': {'type': 'string'},
                'subject':    {'type': 'string'},
                'limit':      {'type': 'integer', 'default': 5},
            },
            'required': ['class_name', 'subject'],
        },
    },
    {
        'name': 'class_attendance_signal',
        'description': 'Return a short attendance summary (rate, absence pattern) for the class, so the lesson can adapt. Returns {rate, trend, notes}.',
        'parameters': {
            'type': 'object',
            'properties': {'class_name': {'type': 'string'}},
            'required': ['class_name'],
        },
    },
    {
        'name': 'rpk_from_last_lesson',
        'description': 'Return the last lesson in the strand so this plan can reference it as Relevant Previous Knowledge (RPK). Returns {indicator, phase3, assessment}.',
        'parameters': {
            'type': 'object',
            'properties': {
                'class_name': {'type': 'string'},
                'subject':    {'type': 'string'},
                'strand':     {'type': 'string'},
            },
            'required': ['class_name', 'subject'],
        },
    },
    {
        'name': 'ges_core_competencies_for',
        'description': 'Return the Ghana Education Service Core Competencies codes with their short names (CP, CI, CC, CG, PL, DL).',
        'parameters': {'type': 'object', 'properties': {'level': {'type': 'string'}}, 'required': []},
    },
    {
        'name': 'teacher_preferences',
        'description': 'Return the teacher\'s saved AI preferences — pedagogical style, favourite TLMs, default duration.',
        'parameters': {'type': 'object', 'properties': {}, 'required': []},
    },
]


# ────────────────────────────────────────────────────────────────────
# Handlers
# ────────────────────────────────────────────────────────────────────

def _h_get_syllabus_strand(user, subject, level, strand=None, **_):
    from .knowledge import GES_STRANDS
    s = (subject or '').strip()
    lvl = (level or '').strip().title()
    key = (s, lvl)
    rows = GES_STRANDS.get(key) or GES_STRANDS.get((s, 'JHS')) or []
    if strand:
        needle = strand.lower()
        rows = [r for r in rows if needle in r[0].lower()]
    return {'subject': s, 'level': lvl, 'rows': [{'strand': a, 'sub_strands': b} for a, b in rows]}


def _h_recent_lessons(user, class_name, subject, limit=5, **_):
    from .models import LessonPlan
    qs = LessonPlan.objects.filter(teacher=user, class_name__iexact=class_name, subject__iexact=subject)
    qs = qs.order_by('-date', '-id')[: max(1, min(int(limit or 5), 10))]
    return {
        'class_name': class_name, 'subject': subject,
        'lessons': [{
            'id': l.id, 'date': l.date.isoformat() if l.date else '', 'strand': l.strand,
            'sub_strand': l.sub_strand, 'indicator': l.indicator, 'assessment': (l.assessment or '')[:400],
        } for l in qs],
    }


def _h_class_attendance_signal(user, class_name, **_):
    try:
        from attendance.models import Record as AttendanceRecord
        from schoolsettings.models import SchoolClass
        cls = SchoolClass.objects.filter(name__iexact=class_name).first()
        if not cls:
            return {'rate': None, 'trend': 'unknown', 'notes': f'No class named "{class_name}" found.'}
        start = timezone.now().date() - timedelta(days=30)
        recs = AttendanceRecord.objects.filter(session__school_class=cls, session__date__gte=start)
        total = recs.count()
        present = recs.filter(status__in=['P', 'L']).count()
        rate = round(100 * present / total, 1) if total else None
        trend = 'steady'
        if rate is not None:
            trend = 'strong' if rate >= 90 else ('concerning' if rate < 75 else 'steady')
        return {'rate': rate, 'trend': trend, 'notes': f'Last 30 days · {total} records.'}
    except Exception as e:
        return {'rate': None, 'trend': 'unavailable', 'notes': f'Attendance signal unavailable: {e}'}


def _h_rpk_from_last_lesson(user, class_name, subject, strand=None, **_):
    from .models import LessonPlan
    qs = LessonPlan.objects.filter(teacher=user, class_name__iexact=class_name, subject__iexact=subject)
    if strand:
        qs = qs.filter(strand__iexact=strand)
    last = qs.order_by('-date', '-id').first()
    if not last:
        return {'indicator': '', 'phase3': '', 'assessment': '', 'notes': 'No previous lesson found.'}
    return {
        'indicator': last.indicator or '',
        'phase3': (last.phase3 or '')[:800],
        'assessment': (last.assessment or '')[:800],
    }


def _h_ges_core_competencies_for(user, level=None, **_):
    return {'competencies': [
        {'code': 'CP', 'name': 'Critical thinking & problem solving'},
        {'code': 'CI', 'name': 'Creativity & innovation'},
        {'code': 'CC', 'name': 'Communication & collaboration'},
        {'code': 'CG', 'name': 'Cultural identity & global citizenship'},
        {'code': 'PL', 'name': 'Personal development & leadership'},
        {'code': 'DL', 'name': 'Digital literacy'},
    ]}


def _h_teacher_preferences(user, **_):
    from .models import TeacherAIProfile
    try:
        prof, _ = TeacherAIProfile.objects.get_or_create(teacher=user)
    except Exception:
        return {'style': '', 'favourite_tlms': '', 'default_duration': '60 min'}
    return {
        'style': prof.pedagogical_style or '',
        'favourite_tlms': prof.favourite_tlms or '',
        'default_duration': prof.default_duration or '60 min',
        'preferred_variants': prof.preferred_variant_count,
    }


HANDLERS = {
    'get_syllabus_strand': _h_get_syllabus_strand,
    'recent_lessons': _h_recent_lessons,
    'class_attendance_signal': _h_class_attendance_signal,
    'rpk_from_last_lesson': _h_rpk_from_last_lesson,
    'ges_core_competencies_for': _h_ges_core_competencies_for,
    'teacher_preferences': _h_teacher_preferences,
}


def run_tool(name: str, user, raw_args) -> Any:
    handler = HANDLERS.get(name)
    if handler is None:
        return {'error': f'Unknown tool: {name}'}
    try:
        args = raw_args if isinstance(raw_args, dict) else json.loads(raw_args or '{}')
    except (TypeError, ValueError):
        args = {}
    try:
        return handler(user, **args)
    except TypeError as e:
        return {'error': f'Bad arguments for {name}: {e}'}
    except Exception as e:
        return {'error': f'Tool {name} failed: {e}'}
