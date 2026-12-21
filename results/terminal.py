"""Terminal (end-of-term) results in the Ghanaian report-card format.

Two ways of combining marks, chosen in School settings:

  weighted  — every exam written in the term counts by its own exam-type weight
              (e.g. Class Test 20 + Mid-term 30 + End-of-term 50). Weights are
              normalised over the exams that actually have marks, so a missing
              mid-term does not drag the subject down.

  ca_exam   — the classic class-score / exam split (30 / 70 by default).
              The class score comes from the continuous-assessment exams
              (anything not marked summative); the exam score from the
              summative ones. Each is scaled to its share of 100.

Both read the marks already captured against exam papers, so no extra data
entry is needed either way.
"""
from collections import defaultdict
from decimal import Decimal

from attendance.models import Record as AttRecord, Session as AttSession
from exams.models import Exam, Score
from results.models import ReportRemark
from schoolsettings.models import GradeType, SchoolProfile, grades_for_class
from students.models import Student


def _profile():
    return SchoolProfile.objects.first()


def assessment_config():
    p = _profile()
    method = getattr(p, 'assessment_method', 'ca_exam') or 'ca_exam'
    ca = int(getattr(p, 'ca_weight', 30) or 30)
    ca = min(max(ca, 0), 100)
    return {'method': method, 'ca_weight': ca, 'exam_weight': 100 - ca}


def grade_for(pct, grades):
    if pct is None:
        return None
    v = int(round(pct))
    for g in grades:
        if g.min_score <= v <= g.max_score:
            return g
    return None


def _ordinal(n):
    if n is None:
        return ''
    return f'{n}{"th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")}'


def _rank(values):
    """Competition ranking (1,2,2,4) over {key: score}; higher score ranks first."""
    out, prev, rank = {}, None, 0
    for i, (key, val) in enumerate(sorted(values.items(), key=lambda kv: -kv[1]), start=1):
        if prev is None or val < prev:
            rank = i
        out[key] = rank
        prev = val
    return out


def _attendance(student, term):
    if not term:
        return {'present': 0, 'total': 0, 'text': ''}
    qs = AttRecord.objects.filter(student=student, session__date__range=(term.start_date, term.end_date))
    total = qs.count()
    present = qs.filter(status__in=['P', 'L']).count()
    sessions = AttSession.objects.filter(school_class=student.school_class,
                                         date__range=(term.start_date, term.end_date)).count()
    total = max(total, 0)
    return {'present': present, 'total': total or sessions,
            'text': f'{present} of {total or sessions} days' if (total or sessions) else ''}


def terminal_results(school_class, term):
    """Full terminal broadsheet for one class in one term.

    Returns {config, subjects, students:[{student, subjects:[...], total, average,
    position, grade}], class_size, exams}
    """
    cfg = assessment_config()
    grades = grades_for_class(school_class)
    exams = list(Exam.objects.filter(school_class=school_class, term=term,
                                     status__in=['marking', 'published'])
                 .select_related('exam_type').prefetch_related('papers__subject'))
    students = list(Student.objects.filter(school_class=school_class, is_active=True).order_by('full_name'))
    if not exams or not students:
        return {'config': cfg, 'subjects': [], 'students': [], 'class_size': len(students),
                'exams': [{'id': e.id, 'name': e.name} for e in exams]}

    paper_ids = [p.id for e in exams for p in e.papers.all()]
    scores = Score.objects.filter(paper_id__in=paper_ids, student__in=students).select_related('paper')
    # (student, subject) -> list of (percentage, exam, paper)
    bucket = defaultdict(list)
    subjects = {}
    for e in exams:
        for p in e.papers.all():
            subjects[p.subject_id] = p.subject
    by_paper = defaultdict(list)
    for sc in scores:
        by_paper[sc.paper_id].append(sc)
    for e in exams:
        for p in e.papers.all():
            for sc in by_paper.get(p.id, []):
                if sc.absent or sc.raw_score is None or not p.total_marks:
                    pct = None
                else:
                    pct = float(Decimal(sc.raw_score) / p.total_marks * 100)
                bucket[(sc.student_id, p.subject_id)].append({'pct': pct, 'exam': e, 'paper': p, 'absent': sc.absent})

    subject_list = sorted(subjects.values(), key=lambda s: s.name)

    def combine(entries):
        """-> (class_score, exam_score, total) scaled to the configured split, or Nones."""
        marked = [x for x in entries if x['pct'] is not None]
        if not marked:
            return None, None, None
        if cfg['method'] == 'weighted':
            wsum = sum(x['exam'].exam_type.weight_pct or 0 for x in marked)
            if wsum <= 0:
                total = sum(x['pct'] for x in marked) / len(marked)
            else:
                total = sum(x['pct'] * (x['exam'].exam_type.weight_pct or 0) for x in marked) / wsum
            ca_part = [x for x in marked if not x['exam'].exam_type.is_summative]
            ex_part = [x for x in marked if x['exam'].exam_type.is_summative]
            cs = sum(x['pct'] for x in ca_part) / len(ca_part) * cfg['ca_weight'] / 100 if ca_part else None
            es = sum(x['pct'] for x in ex_part) / len(ex_part) * cfg['exam_weight'] / 100 if ex_part else None
            return cs, es, total
        # ca_exam
        ca_part = [x for x in marked if not x['exam'].exam_type.is_summative]
        ex_part = [x for x in marked if x['exam'].exam_type.is_summative]
        if not ca_part and ex_part:          # only an exam written — scale it to 100
            es_raw = sum(x['pct'] for x in ex_part) / len(ex_part)
            return None, es_raw * cfg['exam_weight'] / 100, es_raw
        if ca_part and not ex_part:          # only class work so far
            cs_raw = sum(x['pct'] for x in ca_part) / len(ca_part)
            return cs_raw * cfg['ca_weight'] / 100, None, cs_raw
        cs_raw = sum(x['pct'] for x in ca_part) / len(ca_part)
        es_raw = sum(x['pct'] for x in ex_part) / len(ex_part)
        cs = cs_raw * cfg['ca_weight'] / 100
        es = es_raw * cfg['exam_weight'] / 100
        return cs, es, cs + es

    # per-subject totals for subject positions
    per_subject_totals = defaultdict(dict)
    rows = {}
    for st in students:
        subj_rows = []
        for sub in subject_list:
            cs, es, total = combine(bucket.get((st.id, sub.id), []))
            if total is not None:
                per_subject_totals[sub.id][st.id] = total
            subj_rows.append({'subject_id': sub.id, 'subject': sub.name,
                              'class_score': None if cs is None else round(cs, 1),
                              'exam_score': None if es is None else round(es, 1),
                              'total': None if total is None else round(total, 1)})
        rows[st.id] = subj_rows

    subject_ranks = {sid: _rank(v) for sid, v in per_subject_totals.items()}

    out_students, overall = [], {}
    for st in students:
        subj_rows = rows[st.id]
        done = [r for r in subj_rows if r['total'] is not None]
        for r in subj_rows:
            g = grade_for(r['total'], grades)
            r['grade'] = g.name if g else None
            r['remark'] = g.remark if g else ''
            r['position'] = subject_ranks.get(r['subject_id'], {}).get(st.id)
            r['position_label'] = _ordinal(r['position'])
        agg = sum(r['total'] for r in done) if done else None
        avg = agg / len(done) if done else None
        if avg is not None:
            overall[st.id] = avg
        out_students.append({'student_id': st.id, 'name': st.full_name, 'admission_no': st.admission_no,
                             'gender': st.gender, 'subjects': subj_rows,
                             'subjects_taken': len(done),
                             'total': None if agg is None else round(agg, 1),
                             'average': None if avg is None else round(avg, 1)})
    ranks = _rank(overall)
    for s in out_students:
        g = grade_for(s['average'], grades)
        s['grade'] = g.name if g else None
        s['overall_remark'] = g.remark if g else ''
        s['position'] = ranks.get(s['student_id'])
        s['position_label'] = _ordinal(s['position'])
    out_students.sort(key=lambda s: (s['position'] is None, s['position'] or 0, s['name']))

    return {'config': cfg,
            'subjects': [{'id': s.id, 'name': s.name} for s in subject_list],
            'students': out_students, 'class_size': len(students),
            'exams': [{'id': e.id, 'name': e.name, 'type': e.exam_type.name,
                       'weight': e.exam_type.weight_pct, 'summative': e.exam_type.is_summative} for e in exams]}


def report_card_data(student, term):
    """Everything one GES-style report card needs."""
    data = terminal_results(student.school_class, term)
    row = next((s for s in data['students'] if s['student_id'] == student.id), None)
    remark = (ReportRemark.objects
              .filter(student=student, exam__term=term, exam__school_class=student.school_class)
              .order_by('-updated_at').first())
    return {'config': data['config'], 'row': row, 'class_size': data['class_size'],
            'attendance': _attendance(student, term), 'remark': remark,
            'exams': data['exams'], 'student': student, 'term': term}
