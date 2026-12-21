"""Turn a header + rows table into a CSV, Excel, PDF or Word download.

Every report in NISDAS builds a plain table first; this module is the one
place that knows how to hand it over in the format the user picked.
"""
import csv
import io
from decimal import Decimal
from xml.sax.saxutils import escape

from django.http import HttpResponse
from django.utils import timezone

FORMATS = ('csv', 'xlsx', 'pdf', 'docx')


def _cell(v):
    if v is None:
        return ''
    if isinstance(v, Decimal):
        return float(v)
    return v


def as_csv(headers, rows):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(headers)
    for r in rows:
        w.writerow(['' if v is None else v for v in r])
    return ('\ufeff' + buf.getvalue()).encode('utf-8')


def as_xlsx(title, headers, rows, totals=None):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = (title or 'Report')[:31].replace('/', '-').replace(':', ' ')
    ws.append([str(h) for h in headers])
    head_fill = PatternFill('solid', fgColor='121F5C')
    for c in ws[1]:
        c.font = Font(bold=True, color='FFFFFF')
        c.fill = head_fill
        c.alignment = Alignment(vertical='center')
    for r in rows:
        ws.append([_cell(v) for v in r])
    if totals:
        ws.append([_cell(v) for v in totals])
        for c in ws[ws.max_row]:
            c.font = Font(bold=True)
    for i, h in enumerate(headers, start=1):
        width = max([len(str(h))] + [len(str(r[i - 1])) for r in rows[:500] if i - 1 < len(r) and r[i - 1] is not None])
        ws.column_dimensions[get_column_letter(i)].width = min(max(10, width + 2), 48)
    ws.freeze_panes = 'A2'
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def as_pdf(title, headers, rows, subtitle='', totals=None, right_cols=None, landscape_mode=None):
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from api.pdf import _styles, _header, _table

    wide = landscape_mode if landscape_mode is not None else len(headers) > 6
    size = landscape(A4) if wide else A4
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=size, leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=12 * mm, bottomMargin=12 * mm, title=title)
    styles = _styles()
    story = []
    stamp = f'Printed {timezone.localtime():%d %b %Y, %H:%M}'
    _header(story, styles, title, f'{subtitle} · {stamp}' if subtitle else stamp)

    def fmt(v):
        if v is None:
            return ''
        if isinstance(v, Decimal):
            return f'{v:,.2f}'
        if isinstance(v, float):
            return f'{v:,.2f}'
        return Paragraph(escape(str(v)), styles['small']) if len(str(v)) > 28 else str(v)

    data = [list(headers)] + [[fmt(v) for v in r] for r in rows]
    if totals:
        data.append([fmt(v) for v in totals])
    if len(data) == 1:
        story.append(Paragraph('Nothing to show.', styles['body']))
    else:
        if right_cols is None:
            right_cols = [i for i, v in enumerate(rows[0]) if isinstance(v, (int, float, Decimal))] if rows else []
        t = _table(data, align_right_cols=right_cols)
        if totals:
            from reportlab.platypus import TableStyle
            t.setStyle(TableStyle([('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold')]))
        story.append(t)
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph(f'{len(rows)} row(s).', styles['small']))
    from api.docx_story import render
    return render(doc, out, story)


def as_docx(title, headers, rows, subtitle='', totals=None, right_cols=None):
    from api.docx_story import word_output
    with word_output():
        return as_pdf(title, headers, rows, subtitle=subtitle, totals=totals, right_cols=right_cols)


def download(fmt, name, title, headers, rows, subtitle='', totals=None, right_cols=None):
    """An HttpResponse with the table in the asked-for format (csv by default)."""
    fmt = fmt if fmt in FORMATS else 'csv'
    stamp = timezone.localdate().isoformat()
    if fmt == 'xlsx':
        body = as_xlsx(title, headers, rows, totals)
        ctype = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    elif fmt == 'pdf':
        body = as_pdf(title, headers, rows, subtitle=subtitle, totals=totals, right_cols=right_cols)
        ctype = 'application/pdf'
    elif fmt == 'docx':
        body = as_docx(title, headers, rows, subtitle=subtitle, totals=totals, right_cols=right_cols)
        ctype = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    else:
        all_rows = list(rows) + ([totals] if totals else [])
        body = as_csv(headers, all_rows)
        ctype = 'text/csv; charset=utf-8'
    resp = HttpResponse(body, content_type=ctype)
    resp['Content-Disposition'] = f'attachment; filename="nisdas-{name}-{stamp}.{fmt}"'
    return resp
