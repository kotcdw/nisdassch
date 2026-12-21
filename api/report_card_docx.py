"""Terminal report cards as an editable Word document (.docx).

Mirrors the PDF layout so a school can tweak wording before printing.
python-docx is optional: DOCX_AVAILABLE is False when it is not installed,
and callers return a clear message instead of failing.
"""
from io import BytesIO

try:
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt, RGBColor, Cm
    DOCX_AVAILABLE = True
except ImportError:                                      # pragma: no cover
    DOCX_AVAILABLE = False

from results.terminal import report_card_data
from schoolsettings.models import SchoolProfile
from students.models import Student

NAVY = 'FF121F5C'


def _fmt(v):
    return '—' if v is None else f'{v:g}'


def _shade(cell, hex_fill):
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    el = OxmlElement('w:shd'); el.set(qn('w:fill'), hex_fill)
    cell._tc.get_or_add_tcPr().append(el)


def _p(doc, text, size=9, bold=False, align=None, colour=None, after=0):
    p = doc.add_paragraph()
    if align is not None:
        p.alignment = align
    r = p.add_run(text); r.font.size = Pt(size); r.bold = bold
    if colour:
        r.font.color.rgb = RGBColor.from_string(colour)
    p.paragraph_format.space_after = Pt(after)
    return p


def _card(doc, data):
    st, term, row = data['student'], data['term'], data['row']
    cfg, rem, att = data['config'], data['remark'], data['attendance']
    school = SchoolProfile.objects.first()
    ca_w, ex_w = cfg['ca_weight'], cfg['exam_weight']
    C = WD_ALIGN_PARAGRAPH.CENTER

    _p(doc, (school.name if school else 'Naylor International S.D.A School').upper(), 15, True, C, '121F5C')
    bits = [b for b in [school.address if school else '', school.phone if school else '',
                        school.email if school else ''] if b]
    if bits:
        _p(doc, ' · '.join(bits), 7.5, False, C, '5B6478')
    if school and school.motto:
        _p(doc, f'“{school.motto}”', 7.5, False, C, '5B6478')
    _p(doc, 'TERMINAL REPORT', 11, True, C, '121F5C', after=2)
    _p(doc, f'{term.get_name_display()} · {term.academic_year.name}', 8, False, C, '5B6478', after=8)

    pos = row['position_label'] if row and row.get('position') else '—'
    info = doc.add_table(rows=3, cols=4); info.style = 'Table Grid'
    pairs = [('Name', st.full_name, 'Admission no.', st.admission_no),
             ('Class', st.school_class.name if st.school_class else '—', 'Position in class', f"{pos} of {data['class_size']}"),
             ('Sex', 'Female' if st.gender == 'F' else 'Male', 'Attendance', att['text'] or '—')]
    for r_i, (k1, v1, k2, v2) in enumerate(pairs):
        for c_i, val in enumerate((k1, v1, k2, v2)):
            cell = info.rows[r_i].cells[c_i]; cell.text = ''
            run = cell.paragraphs[0].add_run(str(val)); run.font.size = Pt(8.5)
            if c_i % 2 == 0:
                run.bold = True; _shade(cell, 'F3F5F9')
    doc.add_paragraph().paragraph_format.space_after = Pt(4)

    subs = row['subjects'] if row else []
    tbl = doc.add_table(rows=1, cols=7); tbl.style = 'Table Grid'; tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(['Subject', f'Class score ({ca_w}%)', f'Exam score ({ex_w}%)', 'Total (100%)', 'Grade', 'Pos.', 'Remark']):
        c = tbl.rows[0].cells[i]; c.text = ''
        run = c.paragraphs[0].add_run(h); run.bold = True; run.font.size = Pt(7.5)
        run.font.color.rgb = RGBColor.from_string('FFFFFF'); _shade(c, '121F5C')
    for s in subs:
        cells = tbl.add_row().cells
        for i, val in enumerate([s['subject'], _fmt(s['class_score']), _fmt(s['exam_score']), _fmt(s['total']),
                                 s['grade'] or '—', s['position_label'] or '—', s['remark'] or '—']):
            cells[i].text = ''
            run = cells[i].paragraphs[0].add_run(str(val)); run.font.size = Pt(8)
            if i:
                cells[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    if row:
        cells = tbl.add_row().cells
        for i, val in enumerate(['TOTAL / AVERAGE', '', '', f"{_fmt(row['total'])} / {_fmt(row['average'])}",
                                 row['grade'] or '—', row['position_label'] or '—', row['overall_remark'] or '']):
            cells[i].text = ''
            run = cells[i].paragraphs[0].add_run(str(val)); run.bold = True; run.font.size = Pt(8)
            _shade(cells[i], 'EAEEFB')
            if i:
                cells[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph().paragraph_format.space_after = Pt(4)

    aff = doc.add_table(rows=1, cols=6); aff.style = 'Table Grid'
    for i, val in enumerate(['Conduct', (rem.conduct if rem else '') or '—', 'Interest', (rem.interest if rem else '') or '—',
                             'Attitude', (rem.attitude if rem else '') or '—']):
        c = aff.rows[0].cells[i]; c.text = ''
        run = c.paragraphs[0].add_run(str(val)); run.font.size = Pt(8.5)
        if i % 2 == 0:
            run.bold = True; _shade(c, 'F3F5F9')
    doc.add_paragraph().paragraph_format.space_after = Pt(4)

    for label, text in [("Class teacher's remark", rem.class_teacher_remark if rem else ''),
                        ("Head teacher's remark", rem.head_teacher_remark if rem else '')]:
        t = doc.add_table(rows=1, cols=1); t.style = 'Table Grid'
        c = t.rows[0].cells[0]; c.text = ''
        p = c.paragraphs[0]
        r1 = p.add_run(label + '\n'); r1.bold = True; r1.font.size = Pt(7.5); r1.font.color.rgb = RGBColor.from_string('5B6478')
        r2 = p.add_run(text or '—'); r2.font.size = Pt(9)
        doc.add_paragraph().paragraph_format.space_after = Pt(2)

    promo = rem.get_promotion_display() if rem else 'Pending'
    nxt = rem.next_term_begins.strftime('%d %B %Y') if (rem and rem.next_term_begins) else '—'
    _p(doc, f'Promotion: {promo}        Next term begins: {nxt}', 8.5, True, None, '1F7A4D', after=24)
    sign = doc.add_table(rows=2, cols=2)
    for i, val in enumerate(['__________________________', '__________________________']):
        sign.rows[0].cells[i].text = ''
        sign.rows[0].cells[i].paragraphs[0].add_run(val).font.size = Pt(8)
        sign.rows[0].cells[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    for i, val in enumerate(['Class teacher', 'Head teacher']):
        sign.rows[1].cells[i].text = ''
        r = sign.rows[1].cells[i].paragraphs[0].add_run(val); r.font.size = Pt(8); r.font.color.rgb = RGBColor.from_string('5B6478')
        sign.rows[1].cells[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER


def terminal_report_card_docx(student_ids, term):
    if not DOCX_AVAILABLE:
        raise RuntimeError('Word export needs the python-docx package on the server.')
    doc = Document()
    for s in doc.sections:
        s.top_margin = s.bottom_margin = Cm(1.4)
        s.left_margin = s.right_margin = Cm(1.6)
    first = True
    for sid in student_ids:
        st = Student.objects.select_related('school_class').filter(pk=sid).first()
        if not st:
            continue
        if not first:
            doc.add_page_break()
        _card(doc, report_card_data(st, term))
        first = False
    if first:
        _p(doc, 'No report cards to print.')
    buf = BytesIO(); doc.save(buf)
    return buf.getvalue()
