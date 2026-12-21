"""Word (.docx) copies of the PDF documents.

Every PDF in NISDAS (invoices, receipts, report cards, payslips and the table
reports in api/filexport.py) is built as a ReportLab "story": a list of
paragraphs, spacers, tables and page breaks. Instead of writing every document
twice, `render(doc, buffer, story)` is called where a builder used to call
`doc.build(story)`. Normally it still makes the PDF; inside `word_output()` it
turns the same story into a Word file, so both formats always show the same
content.
"""
import contextlib
import html
import re
from contextvars import ContextVar
from io import BytesIO

_FORMAT = ContextVar('nisdas_doc_format', default='pdf')

DOCX_TYPE = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'


@contextlib.contextmanager
def word_output():
    """Builders called inside this block return .docx bytes instead of PDF bytes."""
    token = _FORMAT.set('docx')
    try:
        yield
    finally:
        _FORMAT.reset(token)


def wants_word(request):
    """True when the request asks for Word: ?file=docx or ?fmt=docx (DRF keeps ?format= for itself)."""
    p = request.query_params if hasattr(request, 'query_params') else request.GET
    return 'docx' in (p.get('file'), p.get('fmt'))


def render(doc, buffer, story):
    """Finish a document: PDF bytes, or Word bytes inside word_output()."""
    if _FORMAT.get() == 'docx':
        landscape = doc.pagesize[0] > doc.pagesize[1]
        return story_to_docx(story, landscape=landscape)
    doc.build(story)
    return buffer.getvalue()


_TAG = re.compile(r'<[^>]+>')


def _text(v):
    """Plain text of a cell or paragraph (ReportLab markup and entities removed)."""
    if v is None:
        return ''
    t = getattr(v, 'text', None)
    if t is None:
        if isinstance(v, (list, tuple)):
            return ' '.join(_text(x) for x in v)
        return str(v)
    t = re.sub(r'<br\s*/?>', '\n', t)
    return html.unescape(_TAG.sub('', t))


def _is_bold(v):
    t = getattr(v, 'text', '') or ''
    return t.strip().startswith('<b>')


def story_to_docx(story, landscape=False):
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_BREAK
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt, RGBColor
    from reportlab.platypus import PageBreak, Paragraph, Spacer, Table

    navy = RGBColor(0x12, 0x1F, 0x5C)
    grey = RGBColor(0x5B, 0x64, 0x78)
    d = Document()
    sec = d.sections[0]
    if landscape:
        sec.orientation = WD_ORIENT.LANDSCAPE
        sec.page_width, sec.page_height = Mm(297), Mm(210)
    else:
        sec.page_width, sec.page_height = Mm(210), Mm(297)
    for side in ('left_margin', 'right_margin', 'top_margin', 'bottom_margin'):
        setattr(sec, side, Mm(15))
    base = d.styles['Normal']
    base.font.name = 'Calibri'
    base.font.size = Pt(10)

    def shade(cell, hex_fill):
        tc_pr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement('w:shd')
        shd.set(qn('w:val'), 'clear'); shd.set(qn('w:color'), 'auto'); shd.set(qn('w:fill'), hex_fill)
        tc_pr.append(shd)

    def numeric(s):
        return bool(re.fullmatch(r'[-−]?\s*(GHS\s*)?[\d,]+(\.\d+)?%?', s.strip())) if s.strip() else False

    pending_break = False
    for f in story:
        if isinstance(f, PageBreak):
            pending_break = True
            continue
        if isinstance(f, Spacer):
            continue
        if pending_break:
            d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
            pending_break = False
        if isinstance(f, Paragraph):
            name = getattr(f.style, 'name', '')
            p = d.add_paragraph()
            run = p.add_run(_text(f))
            if name == 'NisTitle':
                run.bold = True; run.font.size = Pt(17); run.font.color.rgb = navy
            elif name == 'NisH2':
                run.bold = True; run.font.size = Pt(12); run.font.color.rgb = navy
                p.paragraph_format.space_before = Pt(8)
            elif name in ('NisSub', 'NisSmall'):
                run.font.size = Pt(8.5 if name == 'NisSmall' else 9.5); run.font.color.rgb = grey
            if _is_bold(f):
                run.bold = True
            p.paragraph_format.space_after = Pt(3)
        elif isinstance(f, Table):
            rows = getattr(f, '_cellvalues', [])
            if not rows:
                continue
            cols = max(len(r) for r in rows)
            header = getattr(f, 'repeatRows', 0) and len(rows) > 1
            t = d.add_table(rows=len(rows), cols=cols)
            t.style = 'Table Grid'
            t.alignment = WD_TABLE_ALIGNMENT.CENTER
            for i, r in enumerate(rows):
                for j in range(cols):
                    v = r[j] if j < len(r) else ''
                    s = _text(v)
                    cell = t.cell(i, j)
                    cell.text = ''
                    para = cell.paragraphs[0]
                    run = para.add_run(s)
                    run.font.size = Pt(9)
                    is_head = header and i == 0
                    # label columns of "label | value" detail tables
                    is_label = not header and ((cols == 4 and j in (0, 2)) or (cols == 2 and j == 0 and len(rows) > 1))
                    if is_head or is_label or _is_bold(v):
                        run.bold = True
                        run.font.color.rgb = navy
                    if is_head:
                        shade(cell, 'F5F7FB')
                    if i > 0 and numeric(s):
                        para.alignment = 2  # right
            d.add_paragraph().paragraph_format.space_after = Pt(2)
    out = BytesIO()
    d.save(out)
    return out.getvalue()


def document_response(request, build, filename, inline=False):
    """Call `build()` and answer with a PDF, or a Word file when the request asks for one.

    `filename` is given without an extension.
    """
    from django.http import HttpResponse
    if wants_word(request):
        with word_output():
            content = build()
        ctype, ext = DOCX_TYPE, 'docx'
    else:
        content, ctype, ext = build(), 'application/pdf', 'pdf'
    resp = HttpResponse(content, content_type=ctype)
    how = 'inline' if inline and ext == 'pdf' else 'attachment'
    resp['Content-Disposition'] = f'{how}; filename="{filename}.{ext}"'
    return resp
