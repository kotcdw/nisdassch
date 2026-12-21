"""Terminal report card in the Ghanaian (GES-style) layout — PDF and Word.

One card per page: school header, pupil block, subject table with class score,
exam score, total, grade, subject position and remark, then the affective
record (conduct, interest, attitude), remarks, promotion and signatures.
"""
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)
from xml.sax.saxutils import escape

from results.terminal import report_card_data
from schoolsettings.models import SchoolProfile
from students.models import Student

NAVY = colors.HexColor('#121f5c')
GREEN = colors.HexColor('#1f7a4d')
LINE = colors.HexColor('#c9d0dd')
MUTED = colors.HexColor('#5b6478')
SOFT = colors.HexColor('#f3f5f9')


def _school():
    return SchoolProfile.objects.first()


def _styles():
    ss = getSampleStyleSheet()
    return {
        'school': ParagraphStyle('school', parent=ss['Title'], fontSize=16, leading=19,
                                 textColor=NAVY, spaceAfter=0, alignment=1),
        'motto': ParagraphStyle('motto', parent=ss['Normal'], fontSize=8, textColor=MUTED, alignment=1),
        'doc': ParagraphStyle('doc', parent=ss['Normal'], fontSize=10.5, textColor=NAVY,
                              alignment=1, spaceBefore=4, spaceAfter=2),
        'body': ParagraphStyle('body', parent=ss['Normal'], fontSize=9, leading=12),
        'small': ParagraphStyle('small', parent=ss['Normal'], fontSize=7.5, textColor=MUTED),
    }


def _fmt(v, suffix=''):
    return '—' if v is None else f'{v:g}{suffix}'


def _card_story(data, styles):
    st, term, row = data['student'], data['term'], data['row']
    cfg, rem, att = data['config'], data['remark'], data['attendance']
    school = _school()
    ca_w, ex_w = cfg['ca_weight'], cfg['exam_weight']
    story = []

    story.append(Paragraph(escape((school.name if school else 'Naylor International S.D.A School').upper()), styles['school']))
    bits = [b for b in [school.address if school else '', school.phone if school else '',
                        school.email if school else ''] if b]
    if bits:
        story.append(Paragraph(escape(' · '.join(bits)), styles['motto']))
    if school and school.motto:
        story.append(Paragraph(escape(f'“{school.motto}”'), styles['motto']))
    story.append(Paragraph('TERMINAL REPORT', styles['doc']))
    story.append(Paragraph(escape(f"{term.get_name_display()} · {term.academic_year.name}"), styles['motto']))
    story.append(Spacer(1, 4 * mm))

    pos = row['position_label'] if row and row.get('position') else '—'
    info = [
        ['Name', st.full_name, 'Admission no.', st.admission_no],
        ['Class', st.school_class.name if st.school_class else '—', 'Position in class', f"{pos} of {data['class_size']}"],
        ['Sex', 'Female' if st.gender == 'F' else 'Male', 'Attendance', att['text'] or '—'],
    ]
    t = Table(info, colWidths=[24 * mm, 60 * mm, 32 * mm, 48 * mm])
    t.setStyle(TableStyle([
        ('FONTSIZE', (0, 0), (-1, -1), 9), ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'), ('FONTNAME', (2, 0), (2, -1), 'Helvetica-Bold'),
        ('TEXTCOLOR', (0, 0), (0, -1), MUTED), ('TEXTCOLOR', (2, 0), (2, -1), MUTED),
        ('LINEBELOW', (0, -1), (-1, -1), 0.6, LINE), ('TOPPADDING', (0, 0), (-1, -1), 2),
    ]))
    story.append(t)
    story.append(Spacer(1, 3 * mm))

    head = ['Subject', f'Class score\n({ca_w}%)', f'Exam score\n({ex_w}%)', 'Total\n(100%)', 'Grade', 'Pos.', 'Remark']
    rows = [head]
    for s in (row['subjects'] if row else []):
        rows.append([s['subject'], _fmt(s['class_score']), _fmt(s['exam_score']), _fmt(s['total']),
                     s['grade'] or '—', s['position_label'] or '—', s['remark'] or '—'])
    if row:
        rows.append(['TOTAL / AVERAGE', '', '', f"{_fmt(row['total'])}  /  {_fmt(row['average'])}",
                     row['grade'] or '—', row['position_label'] or '—', row['overall_remark'] or ''])
    tbl = Table(rows, colWidths=[46 * mm, 22 * mm, 22 * mm, 20 * mm, 15 * mm, 13 * mm, 26 * mm], repeatRows=1)
    tbl.setStyle(TableStyle([
        ('FONTSIZE', (0, 0), (-1, -1), 8), ('FONTSIZE', (0, 0), (-1, 0), 7),
        ('BACKGROUND', (0, 0), (-1, 0), NAVY), ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('ALIGN', (1, 0), (-2, -1), 'CENTER'), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('GRID', (0, 0), (-1, -1), 0.4, LINE),
        ('ROWBACKGROUNDS', (0, 1), (-1, -2), [colors.white, SOFT]),
        ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#eaeefb')),
        ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'), ('TEXTCOLOR', (0, -1), (-1, -1), NAVY),
        ('TOPPADDING', (0, 0), (-1, -1), 3), ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
    ]))
    story.append(tbl)
    story.append(Spacer(1, 4 * mm))

    aff = [['Conduct', (rem.conduct if rem else '') or '—', 'Interest', (rem.interest if rem else '') or '—',
            'Attitude', (rem.attitude if rem else '') or '—']]
    a = Table(aff, colWidths=[20 * mm, 36 * mm, 20 * mm, 36 * mm, 20 * mm, 32 * mm])
    a.setStyle(TableStyle([
        ('FONTSIZE', (0, 0), (-1, -1), 8.5), ('GRID', (0, 0), (-1, -1), 0.4, LINE),
        ('BACKGROUND', (0, 0), (0, 0), SOFT), ('BACKGROUND', (2, 0), (2, 0), SOFT), ('BACKGROUND', (4, 0), (4, 0), SOFT),
        ('FONTNAME', (0, 0), (0, 0), 'Helvetica-Bold'), ('FONTNAME', (2, 0), (2, 0), 'Helvetica-Bold'),
        ('FONTNAME', (4, 0), (4, 0), 'Helvetica-Bold'), ('TEXTCOLOR', (0, 0), (-1, 0), MUTED),
        ('TOPPADDING', (0, 0), (-1, -1), 4), ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(a)
    story.append(Spacer(1, 3 * mm))

    def remark_block(label, text):
        return [Paragraph(f'<b>{label}</b>', styles['small']),
                Paragraph(escape(text or '—'), styles['body'])]
    r = Table([remark_block("Class teacher's remark", rem.class_teacher_remark if rem else ''),
               remark_block("Head teacher's remark", rem.head_teacher_remark if rem else '')],
              colWidths=[164 * mm])
    r.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), 0.4, LINE), ('LEFTPADDING', (0, 0), (-1, -1), 5),
                           ('TOPPADDING', (0, 0), (-1, -1), 4), ('BOTTOMPADDING', (0, 0), (-1, -1), 6)]))
    story.append(r)
    story.append(Spacer(1, 3 * mm))

    promo = (rem.get_promotion_display() if rem else 'Pending')
    nxt = rem.next_term_begins.strftime('%d %B %Y') if (rem and rem.next_term_begins) else '—'
    f = Table([['Promotion', promo, 'Next term begins', nxt]], colWidths=[26 * mm, 56 * mm, 36 * mm, 46 * mm])
    f.setStyle(TableStyle([('FONTSIZE', (0, 0), (-1, -1), 8.5), ('TEXTCOLOR', (0, 0), (0, 0), MUTED),
                           ('TEXTCOLOR', (2, 0), (2, 0), MUTED), ('FONTNAME', (0, 0), (0, 0), 'Helvetica-Bold'),
                           ('FONTNAME', (2, 0), (2, 0), 'Helvetica-Bold'), ('FONTNAME', (1, 0), (1, 0), 'Helvetica-Bold'),
                           ('TEXTCOLOR', (1, 0), (1, 0), GREEN)]))
    story.append(f)
    story.append(Spacer(1, 10 * mm))
    sign = Table([['__________________________', '__________________________'],
                  ['Class teacher', 'Head teacher']], colWidths=[82 * mm, 82 * mm])
    sign.setStyle(TableStyle([('FONTSIZE', (0, 0), (-1, -1), 8), ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                              ('TEXTCOLOR', (0, 1), (-1, 1), MUTED)]))
    story.append(sign)
    return story


def terminal_report_card_pdf(student_ids, term):
    """One or many cards, one per page."""
    styles = _styles()
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                            topMargin=14 * mm, bottomMargin=14 * mm,
                            title='Terminal report', author='NISDAS')
    story = []
    for i, sid in enumerate(student_ids):
        st = Student.objects.select_related('school_class').filter(pk=sid).first()
        if not st:
            continue
        if story:
            story.append(PageBreak())
        story.extend(_card_story(report_card_data(st, term), styles))
    if not story:
        story.append(Paragraph('No report cards to print.', styles['body']))
    doc.build(story)
    return buf.getvalue()
