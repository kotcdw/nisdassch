"""Server-side PDF documents: invoices, receipts and report cards."""
from collections import defaultdict
from decimal import Decimal
from io import BytesIO
from xml.sax.saxutils import escape

from django.db.models import Avg
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak

from attendance.models import Record as AttRecord
from billing.models import Invoice
from exams.models import Exam, Score
from schoolsettings.models import GradeType, SchoolProfile, grades_for_class
from students.models import Student
from api.docx_story import render

NAVY = colors.HexColor('#121f5c')
GREEN = colors.HexColor('#1f7a4d')
LINE = colors.HexColor('#d9dfea')
SOFT = colors.HexColor('#f5f7fb')


def _school():
    return SchoolProfile.objects.first()


def _styles():
    base = getSampleStyleSheet()
    return {
        'title': ParagraphStyle('NisTitle', parent=base['Title'], fontName='Helvetica-Bold', fontSize=18, textColor=NAVY, spaceAfter=2, alignment=0),
        'sub': ParagraphStyle('NisSub', parent=base['Normal'], fontSize=9, textColor=colors.HexColor('#5b6478')),
        'h2': ParagraphStyle('NisH2', parent=base['Heading2'], fontName='Helvetica-Bold', fontSize=11, textColor=NAVY, spaceBefore=8, spaceAfter=4),
        'body': ParagraphStyle('NisBody', parent=base['Normal'], fontSize=9.5, leading=13),
        'small': ParagraphStyle('NisSmall', parent=base['Normal'], fontSize=8, textColor=colors.HexColor('#5b6478')),
    }


def _header(story, styles, title, subtitle=''):
    school = _school()
    name = school.name if school else 'Naylor International S.D.A School'
    meta = []
    if school:
        meta = [part for part in [school.address, school.phone, school.email, school.website] if part]
    story.append(Paragraph(escape(name), styles['title']))
    if meta:
        story.append(Paragraph(escape(' · '.join(meta)), styles['small']))
    if subtitle:
        story.append(Paragraph(escape(subtitle), styles['sub']))
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph(escape(title), styles['h2']))
    story.append(Spacer(1, 2 * mm))


def _table(rows, widths=None, align_right_cols=()):
    t = Table(rows, colWidths=widths, repeatRows=1)
    style = [
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8.8),
        ('BACKGROUND', (0, 0), (-1, 0), SOFT),
        ('TEXTCOLOR', (0, 0), (-1, 0), NAVY),
        ('GRID', (0, 0), (-1, -1), 0.35, LINE),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]
    for col in align_right_cols:
        style.append(('ALIGN', (col, 1), (col, -1), 'RIGHT'))
    t.setStyle(TableStyle(style))
    return t


def invoice_pdf(invoice, kind='invoice'):
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm)
    styles = _styles()
    story = []
    title = 'Payment receipt' if kind == 'receipt' else 'Fee invoice'
    _header(story, styles, title, f"{invoice.number} · {invoice.term}" if invoice.term else invoice.number)

    info = [
        ['Student', invoice.student.full_name, 'Admission no.', invoice.student.admission_no],
        ['Class', invoice.student.school_class.name if invoice.student.school_class else '—',
         'Status', invoice.get_status_display()],
        ['Issue date', invoice.issue_date.isoformat() if invoice.issue_date else '—',
         'Due date', invoice.due_date.isoformat() if invoice.due_date else '—'],
    ]
    t = Table(info, colWidths=[28 * mm, 60 * mm, 28 * mm, 48 * mm])
    t.setStyle(TableStyle([
        ('FONTSIZE', (0, 0), (-1, -1), 9), ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (2, 0), (2, -1), 'Helvetica-Bold'), ('TEXTCOLOR', (0, 0), (0, -1), NAVY),
        ('TEXTCOLOR', (2, 0), (2, -1), NAVY), ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(t)
    story.append(Spacer(1, 4 * mm))

    items = [['Description', 'Qty', 'Unit (GHS)', 'Total (GHS)']]
    for line in invoice.lines.all():
        items.append([line.description, str(line.quantity), f'{line.amount:,.2f}', f'{line.amount * line.quantity:,.2f}'])
    story.append(_table(items, [92 * mm, 16 * mm, 28 * mm, 28 * mm], align_right_cols=(1, 2, 3)))
    story.append(Spacer(1, 3 * mm))

    totals = [
        ['Subtotal', f'GHS {invoice.total_amount:,.2f}'],
        ['Discount / waiver', f'- GHS {invoice.discount_amount:,.2f}'],
        ['Amount paid', f'GHS {invoice.amount_paid:,.2f}'],
        ['Balance due', f'GHS {invoice.balance:,.2f}'],
    ]
    tt = Table(totals, colWidths=[42 * mm, 36 * mm], hAlign='RIGHT')
    tt.setStyle(TableStyle([
        ('FONTSIZE', (0, 0), (-1, -1), 9), ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
        ('LINEABOVE', (0, 3), (-1, 3), 0.8, NAVY), ('FONTNAME', (0, 3), (-1, 3), 'Helvetica-Bold'),
        ('TOPPADDING', (0, 0), (-1, -1), 3), ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
    ]))
    story.append(tt)

    if kind == 'receipt' and invoice.payments.exists():
        story.append(Spacer(1, 4 * mm))
        story.append(Paragraph('Payments', styles['h2']))
        rows = [['Date', 'Method', 'Reference', 'Amount (GHS)']]
        for p in invoice.payments.select_related('received_by').all():
            rows.append([p.paid_at.strftime('%d %b %Y %H:%M') if p.paid_at else '—', p.get_method_display(),
                         p.reference or '—', f'{p.amount:,.2f}'])
        story.append(_table(rows, [48 * mm, 34 * mm, 46 * mm, 30 * mm], align_right_cols=(3,)))

    if invoice.student.guardians.exists():
        g = invoice.student.guardians.first()
        story.append(Spacer(1, 6 * mm))
        story.append(Paragraph(f'Parent / guardian: {escape(g.name)}' + (f' · {escape(g.phone)}' if g.phone else ''), styles['small']))
    story.append(Spacer(1, 10 * mm))
    story.append(Paragraph('This document was generated by NISDAS. Please keep it for your records.', styles['small']))
    return render(doc, buffer, story)


def grade_for(pct, grades):
    if pct is None:
        return None
    for g in grades:
        if g.min_score <= pct <= g.max_score:
            return g
    return None


def exam_results(exam):
    """Return ranked results for every active student in the exam's class."""
    grades = grades_for_class(exam.school_class)
    papers = list(exam.papers.select_related('subject').all())
    students = list(Student.objects.filter(school_class=exam.school_class, is_active=True).order_by('full_name'))
    scores = list(Score.objects.filter(paper__exam=exam).select_related('paper'))
    by_key = {(s.paper_id, s.student_id): s for s in scores}
    rows = []
    for student in students:
        subjects = []
        for paper in papers:
            sc = by_key.get((paper.id, student.id))
            pct = None
            if sc and not sc.absent and sc.raw_score is not None and paper.total_marks:
                pct = round(float(sc.raw_score) * 100 / float(paper.total_marks))
            g = grade_for(pct, grades)
            subjects.append({
                'subject': paper.subject.name, 'raw': sc.raw_score if sc else None,
                'total': paper.total_marks, 'pct': pct, 'absent': bool(sc and sc.absent),
                'grade': g.name if g else '', 'remark': (g.remark if g else (sc.remarks if sc else '')),
                'pass': pct is not None and pct >= (float(paper.pass_mark) * 100 / float(paper.total_marks or 100)),
            })
        done = [s for s in subjects if s['pct'] is not None]
        avg = round(sum(s['pct'] for s in done) / len(done)) if done else None
        rows.append({'student': student, 'subjects': subjects, 'average': avg,
                     'taken': len(done), 'passed': sum(1 for s in done if s['pass'])})
    rows.sort(key=lambda r: (r['average'] is None, -(r['average'] or 0)))
    for i, r in enumerate(rows, start=1):
        r['position'] = i if r['average'] is not None else None
    return rows


def _report_card_story(row, exam, styles):
    student = row['student']
    school = _school()
    story = []
    story.append(Paragraph(escape(school.name if school else 'Naylor International S.D.A School'), styles['title']))
    story.append(Paragraph(escape(f"Terminal report · {exam.name} · {exam.term if exam.term else ''}"), styles['sub']))
    story.append(Spacer(1, 3 * mm))
    info = [
        ['Student', student.full_name, 'Admission no.', student.admission_no],
        ['Class', exam.school_class.name, 'Position', f"{row['position'] or '—'} of {sum(1 for r in row.get('all_rows', []) if r['average'] is not None) or '—'}"],
    ]
    if student.school_class == exam.school_class:
        pass
    t = Table(info, colWidths=[28 * mm, 62 * mm, 30 * mm, 44 * mm])
    t.setStyle(TableStyle([
        ('FONTSIZE', (0, 0), (-1, -1), 9), ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (2, 0), (2, -1), 'Helvetica-Bold'), ('TEXTCOLOR', (0, 0), (0, -1), NAVY),
        ('TEXTCOLOR', (2, 0), (2, -1), NAVY), ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    story.append(t)
    story.append(Spacer(1, 3 * mm))
    rows = [['Subject', 'Score', '%', 'Grade', 'Remark']]
    for s in row['subjects']:
        score = 'ABS' if s['absent'] else (f"{s['raw']}/{s['total']}" if s['raw'] is not None else '—')
        rows.append([s['subject'], score, f"{s['pct']}%" if s['pct'] is not None else '—', s['grade'] or '—', s['remark'] or '—'])
    avg_grade = grade_for(row['average'], grades_for_class(exam.school_class))
    rows.append(['Average', '', f"{row['average']}%" if row['average'] is not None else '—',
                 (avg_grade.name if avg_grade else ''), f"{row['passed']} of {row['taken']} passed"])
    tbl = _table(rows, [58 * mm, 24 * mm, 18 * mm, 20 * mm, 44 * mm], align_right_cols=(2,))
    tbl.setStyle(TableStyle([('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold')]))
    story.append(tbl)
    story.append(Spacer(1, 8 * mm))
    sign = Table([['______________________', '______________________'], ['Class teacher', 'Head teacher']],
                 colWidths=[82 * mm, 82 * mm])
    sign.setStyle(TableStyle([('FONTSIZE', (0, 0), (-1, -1), 8.5), ('TEXTCOLOR', (0, 1), (-1, 1), colors.HexColor('#5b6478'))]))
    story.append(sign)
    return story


def report_card_pdf(student_id, exam_id):
    exam = Exam.objects.select_related('school_class', 'term').get(pk=exam_id)
    rows = exam_results(exam)
    row = next((r for r in rows if r['student'].id == int(student_id)), None)
    if not row:
        raise ValueError('Student not found in this exam class.')
    row['all_rows'] = rows
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm)
    return render(doc, buffer, _report_card_story(row, exam, _styles()))


def bulk_report_cards_pdf(exam_id):
    exam = Exam.objects.select_related('school_class', 'term').get(pk=exam_id)
    rows = exam_results(exam)
    for r in rows:
        r['all_rows'] = rows
    styles = _styles()
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm)
    story = []
    for i, row in enumerate(rows):
        if i:
            story.append(PageBreak())
        story.extend(_report_card_story(row, exam, styles))
    if not story:
        story.append(Paragraph('No students in this class.', styles['body']))
    return render(doc, buffer, story), rows


def payslips_pdf(slips):
    """One A4 page per payslip: earnings, deductions, employer SSNIT and the tier split."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm)
    styles = _styles()
    story = []
    for i, slip in enumerate(slips):
        if i:
            story.append(PageBreak())
        run, sp = slip.run, slip.staff
        period = f'{["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"][run.month - 1]} {run.year}'
        _header(story, styles, 'Payslip', period)
        info = [
            ['Name', sp.user.full_name, 'Staff no.', sp.staff_no or '—'],
            ['Job title', sp.job_title or '—', 'Department', sp.department.name if sp.department else '—'],
            ['SSNIT no.', sp.ssnit_number or '—', 'TIN', sp.tin_number or '—'],
            ['Bank', sp.bank_name or '—', 'Account', sp.bank_account or '—'],
        ]
        t = Table(info, colWidths=[24 * mm, 64 * mm, 24 * mm, 52 * mm])
        t.setStyle(TableStyle([
            ('FONTSIZE', (0, 0), (-1, -1), 9), ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTNAME', (2, 0), (2, -1), 'Helvetica-Bold'), ('TEXTCOLOR', (0, 0), (0, -1), NAVY),
            ('TEXTCOLOR', (2, 0), (2, -1), NAVY), ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ]))
        story.append(t)
        story.append(Spacer(1, 4 * mm))

        rows = [['Item', 'Amount (GHS)'],
                ['Basic salary', f'{slip.gross:,.2f}'],
                ['Less: SSNIT employee contribution (5.5%)', f'- {slip.ssnit:,.2f}'],
                ['Taxable income', f'{(slip.gross - slip.ssnit):,.2f}'],
                ['Less: PAYE income tax', f'- {slip.paye:,.2f}'],
                ['Net pay', f'{slip.net:,.2f}']]
        pay = _table(rows, [118 * mm, 46 * mm], align_right_cols=(1,))
        pay.setStyle(TableStyle([('FONTNAME', (0, 5), (-1, 5), 'Helvetica-Bold'), ('BACKGROUND', (0, 5), (-1, 5), SOFT),
                                 ('TEXTCOLOR', (0, 5), (-1, 5), GREEN)]))
        story.append(pay)
        story.append(Spacer(1, 4 * mm))
        story.append(Paragraph('Employer pension contributions (not deducted from your pay)', styles['h2']))
        rows = [['Item', 'Amount (GHS)'],
                ['Employer SSNIT contribution (13%)', f'{slip.employer_ssnit:,.2f}'],
                ['Total contribution (18.5%)', f'{(slip.ssnit + slip.employer_ssnit):,.2f}'],
                ['  of which Tier 1, paid to SSNIT (13.5%)', f'{slip.tier1:,.2f}'],
                ['  of which Tier 2, paid to pension trustee (5%)', f'{slip.tier2:,.2f}']]
        story.append(_table(rows, [118 * mm, 46 * mm], align_right_cols=(1,)))
        story.append(Spacer(1, 10 * mm))
        story.append(Paragraph('This payslip was generated by NISDAS. Please report any error to the Accounts Office.', styles['small']))
    return render(doc, buffer, story)


def payment_receipt_pdf(payment):
    """One official receipt for one payment, with its receipt number."""
    inv = payment.invoice
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=(148 * mm, 210 * mm), leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=12 * mm, bottomMargin=12 * mm)
    styles = _styles()
    story = []
    _header(story, styles, f'Official receipt {payment.receipt_no}', f'{inv.number} · {inv.term}' if inv.term else inv.number)
    from django.utils import timezone as _tz
    paid = _tz.localtime(payment.paid_at) if payment.paid_at else None
    rows = [
        ['Receipt no.', payment.receipt_no or '—'],
        ['Date', paid.strftime('%d %b %Y %H:%M') if paid else '—'],
        ['Received from', f'Parent / guardian of {inv.student.full_name}'],
        ['Student', f'{inv.student.full_name} ({inv.student.admission_no})'],
        ['Class', inv.student.school_class.name if inv.student.school_class_id else '—'],
        ['Being payment for', f'School fees · {inv.term}' if inv.term else 'School fees'],
        ['Method', payment.get_method_display() + (f' · {payment.reference}' if payment.reference else '')],
        ['Amount', f'GHS {payment.amount:,.2f}'],
    ]
    refunded = payment.refunded
    if refunded:
        rows.append(['Refunded', f'GHS {refunded:,.2f}'])
    rows += [['Bill total', f'GHS {inv.total_amount - inv.discount_amount:,.2f}'],
             ['Paid to date', f'GHS {inv.amount_paid:,.2f}'],
             ['Balance', f'GHS {inv.balance:,.2f}']]
    t = Table([[Paragraph(f'<b>{escape(a)}</b>', styles['body']), Paragraph(escape(str(b)), styles['body'])] for a, b in rows],
              colWidths=[38 * mm, 86 * mm])
    t.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.35, LINE), ('BACKGROUND', (0, 0), (0, -1), SOFT),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'), ('TOPPADDING', (0, 0), (-1, -1), 4), ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('BACKGROUND', (0, 7), (-1, 7), colors.HexColor('#e8f5ee')),
    ]))
    story.append(t)
    story.append(Spacer(1, 6 * mm))
    who = payment.received_by.full_name if payment.received_by_id else 'NISDAS'
    story.append(Paragraph(f'Received by: {escape(who)}', styles['body']))
    story.append(Spacer(1, 12 * mm))
    story.append(Paragraph('Signature / stamp: ____________________________', styles['body']))
    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph('This receipt was generated by NISDAS. Please keep it for your records.', styles['small']))
    return render(doc, buffer, story)
