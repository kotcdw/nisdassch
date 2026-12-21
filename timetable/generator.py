"""Timetable generator and clash checks.

The generator reads each class's SubjectLoad rows ("JHS 1A has 5 periods of
Maths a week with Mr Owusu") and places that many lessons into the weekly
grid. A placement is only allowed when the class, the teacher and the room
are all free in that slot, and the class has not hit the subject's
per-day limit. Lessons are spread across the week: a slot on a day that
already has this subject, or a busy day for the class, scores worse.

When no free slot is left for a lesson, one repair step is tried: a lesson
the generator itself placed for the same class is moved to another free
slot, which frees the slot for the stuck lesson. Anything that still
cannot be placed is reported back with the reason, rather than forced in.

Nothing is written unless ``apply=True``.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from django.db import transaction

from .models import Lesson, Period, SubjectLoad

DEFAULT_DAYS = [1, 2, 3, 4, 5]


@dataclass
class Unit:
    class_id: int
    subject_id: int
    teacher_id: int | None
    room: str
    max_per_day: int
    generated: bool = True


@dataclass
class Grid:
    days: list
    periods: list                                   # Period rows, teaching only
    class_busy: dict = field(default_factory=dict)  # (class, day, period) -> Unit
    teacher_busy: set = field(default_factory=set)  # (teacher, day, period)
    room_busy: set = field(default_factory=set)     # (room, day, period)
    subj_day: Counter = field(default_factory=Counter)   # (class, subject, day)
    class_day: Counter = field(default_factory=Counter)  # (class, day)

    def free(self, u, day, period):
        if (u.class_id, day, period) in self.class_busy:
            return False
        if u.teacher_id and (u.teacher_id, day, period) in self.teacher_busy:
            return False
        if u.room and (u.room.lower(), day, period) in self.room_busy:
            return False
        return self.subj_day[(u.class_id, u.subject_id, day)] < max(1, u.max_per_day)

    def put(self, u, day, period):
        self.class_busy[(u.class_id, day, period)] = u
        if u.teacher_id:
            self.teacher_busy.add((u.teacher_id, day, period))
        if u.room:
            self.room_busy.add((u.room.lower(), day, period))
        self.subj_day[(u.class_id, u.subject_id, day)] += 1
        self.class_day[(u.class_id, day)] += 1

    def take(self, u, day, period):
        del self.class_busy[(u.class_id, day, period)]
        if u.teacher_id:
            self.teacher_busy.discard((u.teacher_id, day, period))
        if u.room:
            self.room_busy.discard((u.room.lower(), day, period))
        self.subj_day[(u.class_id, u.subject_id, day)] -= 1
        self.class_day[(u.class_id, day)] -= 1

    def best_slot(self, u, skip=None):
        best, best_score = None, None
        for di, day in enumerate(self.days):
            for pi, p in enumerate(self.periods):
                if skip == (day, p.id) or not self.free(u, day, p.id):
                    continue
                # Spread the subject over the week, then even out the class's
                # days, then rotate the preferred period by day, class and
                # subject, so a subject does not sit in the same period
                # every day and free periods do not all land together.
                score = (self.subj_day[(u.class_id, u.subject_id, day)],
                         self.class_day[(u.class_id, day)],
                         (pi + 2 * di + u.class_id + u.subject_id) % len(self.periods),
                         di)
                if best_score is None or score < best_score:
                    best, best_score = (day, p.id), score
        return best


def generate(class_ids, days=None, replace=True, apply=False):
    """Build (and optionally save) lessons for the given classes.

    replace=True clears those classes' current lessons first; otherwise the
    lessons already in the grid stay and count towards each class's loads.
    Returns a dict with ``placed`` and ``unplaced`` lists and a summary.
    """
    days = list(days or DEFAULT_DAYS)
    periods = list(Period.objects.filter(is_break=False).order_by('position', 'start_time'))
    class_ids = [int(c) for c in class_ids]
    grid = Grid(days=days, periods=periods)

    # Everything that stays in the grid blocks its slot.
    keep = Lesson.objects.all()
    if replace:
        keep = keep.exclude(school_class_id__in=class_ids)
    already = Counter()
    for l in keep.only('school_class_id', 'subject_id', 'teacher_id', 'room', 'day', 'period_id'):
        if l.day not in days:
            continue
        u = Unit(l.school_class_id, l.subject_id, l.teacher_id, l.room or '', 99, generated=False)
        grid.class_busy[(u.class_id, l.day, l.period_id)] = u
        if u.teacher_id:
            grid.teacher_busy.add((u.teacher_id, l.day, l.period_id))
        if u.room:
            grid.room_busy.add((u.room.lower(), l.day, l.period_id))
        grid.subj_day[(u.class_id, u.subject_id, l.day)] += 1
        grid.class_day[(u.class_id, l.day)] += 1
        if u.class_id in class_ids:
            already[(u.class_id, u.subject_id)] += 1

    loads = list(SubjectLoad.objects.filter(school_class_id__in=class_ids)
                 .select_related('school_class', 'subject', 'teacher'))
    teacher_total = Counter(l.teacher_id for l in loads if l.teacher_id for _ in range(l.periods_per_week))

    units = []
    for load in loads:
        need = max(0, load.periods_per_week - already[(load.school_class_id, load.subject_id)])
        units += [Unit(load.school_class_id, load.subject_id, load.teacher_id,
                       (load.room or '').strip(), load.max_per_day) for _ in range(need)]
    # Hardest first: busy teachers, then subjects with many periods.
    per_subject = Counter((u.class_id, u.subject_id) for u in units)
    units.sort(key=lambda u: (-teacher_total.get(u.teacher_id, 0), -per_subject[(u.class_id, u.subject_id)],
                              u.class_id, u.subject_id))

    placed = {}           # id(unit) -> (day, period)
    unplaced = []
    for u in units:
        slot = grid.best_slot(u)
        if slot is None:
            slot = _repair(grid, u, placed)
        if slot is None:
            unplaced.append(u)
            continue
        grid.put(u, *slot)
        placed[id(u)] = (u, slot)

    names = _names(loads)
    result = {
        'placed': [_row(u, slot, names) for u, slot in placed.values()],
        'unplaced': [{**_row(u, None, names), 'reason': _reason(grid, u)} for u in unplaced],
        'classes': len(class_ids),
        'slots_per_class': len(days) * len(periods),
        'applied': False,
    }

    if apply:
        with transaction.atomic():
            if replace:
                Lesson.objects.filter(school_class_id__in=class_ids).delete()
            Lesson.objects.bulk_create([
                Lesson(school_class_id=u.class_id, subject_id=u.subject_id, teacher_id=u.teacher_id,
                       room=u.room, day=slot[0], period_id=slot[1])
                for u, slot in placed.values()
            ])
        result['applied'] = True
    return result


def _repair(grid, u, placed):
    """Move one generated lesson of the same class out of the way."""
    for day in grid.days:
        for p in grid.periods:
            other = grid.class_busy.get((u.class_id, day, p.id))
            if other is None or not other.generated or id(other) not in placed:
                continue
            grid.take(other, day, p.id)
            if grid.free(u, day, p.id):
                new_slot = grid.best_slot(other, skip=(day, p.id))
                if new_slot:
                    grid.put(other, *new_slot)
                    placed[id(other)] = (other, new_slot)
                    return (day, p.id)
            grid.put(other, day, p.id)
    return None


def _reason(grid, u):
    class_free = [(d, p.id) for d in grid.days for p in grid.periods if (u.class_id, d, p.id) not in grid.class_busy]
    if not class_free:
        return 'The class has no free periods left in the week.'
    if u.teacher_id and all((u.teacher_id, d, p) in grid.teacher_busy for d, p in class_free):
        return 'The teacher is busy in every period this class has free.'
    if u.room and all((u.room.lower(), d, p) in grid.room_busy for d, p in class_free):
        return 'The room is in use in every period this class has free.'
    return 'The per-day limit for this subject leaves no free period.'


def _names(loads):
    out = {'class': {}, 'subject': {}, 'teacher': {}}
    for l in loads:
        out['class'][l.school_class_id] = l.school_class.name
        out['subject'][l.subject_id] = l.subject.name
        if l.teacher_id:
            out['teacher'][l.teacher_id] = l.teacher.full_name
    return out


def _row(u, slot, names):
    return {
        'school_class': u.class_id, 'class_name': names['class'].get(u.class_id, ''),
        'subject': u.subject_id, 'subject_name': names['subject'].get(u.subject_id, ''),
        'teacher': u.teacher_id, 'teacher_name': names['teacher'].get(u.teacher_id, ''),
        'room': u.room,
        'day': slot[0] if slot else None, 'period': slot[1] if slot else None,
    }


def find_clashes(days=None):
    """Double bookings and impossible loads already in the data."""
    days = list(days or DEFAULT_DAYS)
    teaching = Period.objects.filter(is_break=False).count()
    slots = teaching * len(days)
    lessons = Lesson.objects.select_related('school_class', 'teacher', 'period', 'subject')
    by_teacher, by_room = defaultdict(list), defaultdict(list)
    for l in lessons:
        if l.teacher_id:
            by_teacher[(l.teacher_id, l.day, l.period_id)].append(l)
        if l.room:
            by_room[(l.room.strip().lower(), l.day, l.period_id)].append(l)

    def describe(ls):
        return [{'id': l.id, 'class_name': l.school_class.name, 'subject_name': l.subject.name} for l in ls]

    clashes = []
    for (tid, day, pid), ls in by_teacher.items():
        if len(ls) > 1:
            clashes.append({'kind': 'teacher', 'who': ls[0].teacher.full_name, 'day': day,
                            'period': pid, 'period_name': ls[0].period.name, 'lessons': describe(ls)})
    for (room, day, pid), ls in by_room.items():
        if len(ls) > 1:
            clashes.append({'kind': 'room', 'who': ls[0].room, 'day': day,
                            'period': pid, 'period_name': ls[0].period.name, 'lessons': describe(ls)})

    overloads = []
    loads = SubjectLoad.objects.select_related('school_class', 'teacher')
    per_class, per_teacher, names = Counter(), Counter(), {}
    for l in loads:
        per_class[l.school_class_id] += l.periods_per_week
        names[('c', l.school_class_id)] = l.school_class.name
        if l.teacher_id:
            per_teacher[l.teacher_id] += l.periods_per_week
            names[('t', l.teacher_id)] = l.teacher.full_name
    for cid, n in per_class.items():
        if n > slots:
            overloads.append({'kind': 'class', 'who': names[('c', cid)], 'periods': n, 'slots': slots})
    for tid, n in per_teacher.items():
        if n > slots:
            overloads.append({'kind': 'teacher', 'who': names[('t', tid)], 'periods': n, 'slots': slots})
    return {'clashes': clashes, 'overloads': overloads, 'slots_per_week': slots}
