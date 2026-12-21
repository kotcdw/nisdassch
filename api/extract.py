"""Pull tabular data out of whatever the school happens to have.

Spreadsheets and Word documents are read with the standard library:
both .docx and .xlsx are ZIP archives of XML, so no extra package is
needed and the feature works on a plain Django install. PDFs and
photographs do need help — pypdf or pdfplumber for PDF text, and
Tesseract for anything scanned — so each of those is optional and
reported honestly through ``capabilities()`` rather than failing at
the moment someone tries to use it.
"""
import csv
import io
import os
import re
import zipfile
from xml.etree import ElementTree as ET

# ── Optional readers ────────────────────────────────────────────
try:                                    # richer PDF tables
    import pdfplumber
    HAS_PDFPLUMBER = True
except Exception:
    HAS_PDFPLUMBER = False

try:                                    # plain PDF text
    from pypdf import PdfReader
    HAS_PYPDF = True
except Exception:
    HAS_PYPDF = False

try:                                    # OCR for scans and photos
    import pytesseract
    from PIL import Image
    HAS_TESSERACT_PKG = True
except Exception:
    HAS_TESSERACT_PKG = False

# The UB-Mannheim installer does not add Tesseract to PATH, so a correct
# installation still looks missing. Check where it actually lands before
# telling anyone OCR is unavailable.
_TESSERACT_GUESSES = [
    r'C:\Program Files\Tesseract-OCR\tesseract.exe',
    r'C:\Program Files (x86)\Tesseract-OCR\tesseract.exe',
    os.path.expandvars(r'%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe'),
    os.path.expandvars(r'%USERPROFILE%\AppData\Local\Tesseract-OCR\tesseract.exe'),
    '/usr/bin/tesseract', '/usr/local/bin/tesseract', '/opt/homebrew/bin/tesseract',
]

_tesseract_checked = False


def _find_tesseract():
    """Point pytesseract at the program, wherever it was installed."""
    global _tesseract_checked
    if _tesseract_checked or not HAS_TESSERACT_PKG:
        return
    _tesseract_checked = True
    configured = os.environ.get('TESSERACT_CMD', '').strip()
    candidates = ([configured] if configured else []) + _TESSERACT_GUESSES
    try:
        pytesseract.get_tesseract_version()
        return                                  # already on PATH
    except Exception:
        pass
    for path in candidates:
        if path and os.path.isfile(path):
            pytesseract.pytesseract.tesseract_cmd = path
            try:
                pytesseract.get_tesseract_version()
                return
            except Exception:
                continue


def _tesseract_works():
    """pytesseract is installed — but is the Tesseract program there?"""
    if not HAS_TESSERACT_PKG:
        return False
    _find_tesseract()
    try:
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def capabilities():
    """What this server can actually read right now."""
    ocr = _tesseract_works()
    return {
        'csv':   {'ok': True,  'note': 'Built in.'},
        'xlsx':  {'ok': True,  'note': 'Read directly from the file — no extra software needed.'},
        'docx':  {'ok': True,  'note': 'Tables and paragraphs read directly from the file.'},
        'pdf_text': {
            'ok': HAS_PDFPLUMBER or HAS_PYPDF,
            'note': ('Reading tables with pdfplumber.' if HAS_PDFPLUMBER else
                     'Reading text with pypdf.' if HAS_PYPDF else
                     'Install pdfplumber (or pypdf) to read text PDFs.'),
        },
        'ocr': {
            'ok': ocr,
            'note': ('Scans and photographs can be read.' if ocr else
                     'Install pytesseract and the Tesseract program to read scans and photographs.'
                     if HAS_TESSERACT_PKG else
                     'Install pytesseract and the Tesseract program to read scans and photographs.'),
        },
    }


# ── Namespaces ──────────────────────────────────────────────────
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
S = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'


# ── Word (.docx) ────────────────────────────────────────────────
def _docx_text_of(node):
    """All the text inside a w:p or w:tc, tabs and breaks included."""
    out = []
    for el in node.iter():
        if el.tag == W + 't':
            out.append(el.text or '')
        elif el.tag in (W + 'tab',):
            out.append('\t')
        elif el.tag in (W + 'br', W + 'cr'):
            out.append('\n')
    return ''.join(out).strip()


def read_docx(data: bytes):
    """→ {tables: [[[cell, …], …], …], paragraphs: [str, …]}"""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        try:
            xml = z.read('word/document.xml')
        except KeyError:
            raise ValueError('That does not look like a Word document.')
    root = ET.fromstring(xml)
    body = root.find(W + 'body')
    tables, paragraphs = [], []
    if body is None:
        return {'tables': tables, 'paragraphs': paragraphs}

    for child in body:
        if child.tag == W + 'tbl':
            rows = []
            for tr in child.findall(W + 'tr'):
                rows.append([_docx_text_of(tc) for tc in tr.findall(W + 'tc')])
            if rows:
                tables.append(rows)
        elif child.tag == W + 'p':
            text = _docx_text_of(child)
            if text:
                paragraphs.append(text)
    return {'tables': tables, 'paragraphs': paragraphs}


# ── Excel (.xlsx) ───────────────────────────────────────────────
def _col_index(ref):
    """'BC7' → 54 (zero-based column)."""
    letters = ''.join(c for c in ref if c.isalpha())
    n = 0
    for c in letters:
        n = n * 26 + (ord(c.upper()) - 64)
    return n - 1


def read_xlsx(data: bytes):
    """→ {tables: [rows]} — the first worksheet, as a grid of strings."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        shared = []
        if 'xl/sharedStrings.xml' in names:
            sroot = ET.fromstring(z.read('xl/sharedStrings.xml'))
            for si in sroot.findall(S + 'si'):
                shared.append(''.join(t.text or '' for t in si.iter(S + 't')))
        sheets = sorted(n for n in names if n.startswith('xl/worksheets/sheet') and n.endswith('.xml'))
        if not sheets:
            raise ValueError('That workbook has no worksheets.')
        wroot = ET.fromstring(z.read(sheets[0]))

    rows = []
    for row in wroot.iter(S + 'row'):
        cells = {}
        for c in row.findall(S + 'c'):
            ref = c.get('r') or ''
            idx = _col_index(ref) if ref else len(cells)
            kind = c.get('t')
            v = c.find(S + 'v')
            if kind == 's' and v is not None and v.text is not None:
                try:
                    text = shared[int(v.text)]
                except (ValueError, IndexError):
                    text = ''
            elif kind == 'inlineStr':
                isel = c.find(S + 'is')
                text = ''.join(t.text or '' for t in isel.iter(S + 't')) if isel is not None else ''
            else:
                text = (v.text or '') if v is not None else ''
            cells[idx] = text.strip()
        if cells:
            width = max(cells) + 1
            rows.append([cells.get(i, '') for i in range(width)])
    return {'tables': [rows] if rows else [], 'paragraphs': []}


# ── CSV ─────────────────────────────────────────────────────────
def read_csv(data: bytes):
    try:
        text = data.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = data.decode('latin-1', errors='replace')
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=',;\t|')
    except csv.Error:
        dialect = csv.excel
    rows = [[(c or '').strip() for c in r] for r in csv.reader(io.StringIO(text), dialect)]
    rows = [r for r in rows if any(r)]
    return {'tables': [rows] if rows else [], 'paragraphs': []}


# ── PDF ─────────────────────────────────────────────────────────
def read_pdf(data: bytes):
    """Tables when pdfplumber is here, otherwise lines of text."""
    if HAS_PDFPLUMBER:
        tables, paragraphs = [], []
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for page in pdf.pages:
                for t in (page.extract_tables() or []):
                    rows = [[(c or '').strip() for c in row] for row in t]
                    rows = [r for r in rows if any(r)]
                    if rows:
                        tables.append(rows)
                text = page.extract_text() or ''
                paragraphs += [ln.strip() for ln in text.splitlines() if ln.strip()]
                # A table drawn without ruling lines is invisible to
                # extract_tables, so rebuild it from the word positions.
                if not (page.extract_tables() or []):
                    pw = [{'text': w['text'], 'x': w['x0'], 'y': w['top'],
                           'w': w['x1'] - w['x0'], 'h': w['bottom'] - w['top']}
                          for w in (page.extract_words() or [])]
                    if pw:
                        rows, _c, _t = columns_from_words(pw)
                        if rows:
                            tables.append(rows)
        if tables or paragraphs:
            return {'tables': tables, 'paragraphs': paragraphs}
        raise ValueError('EMPTY_PDF')

    if HAS_PYPDF:
        reader = PdfReader(io.BytesIO(data))
        lines = []
        for page in reader.pages:
            lines += [ln.strip() for ln in (page.extract_text() or '').splitlines() if ln.strip()]
        if not lines:
            raise ValueError('EMPTY_PDF')
        return {'tables': [_rows_from_lines(lines)], 'paragraphs': lines}

    raise ValueError('NO_PDF_READER')


# ── Images / scans ──────────────────────────────────────────────
def read_image(data: bytes):
    """OCR a scan or photograph, keeping the columns.

    Plain OCR text collapses the spacing that makes a printed list a
    table, so the words are read with their positions instead and
    grouped into lines, then into columns by where they sit across
    the page. ``confidence`` comes back with them so the preview can
    flag what the reader was unsure of.
    """
    if not _tesseract_works():
        raise ValueError('NO_OCR')
    img = Image.open(io.BytesIO(data))
    if img.mode not in ('L', 'RGB'):
        img = img.convert('RGB')

    words = _ocr_words(img)
    # Enlarging helps only when the writing itself is small. Sizing by
    # the shorter edge enlarges a wide, perfectly sharp list as well,
    # and that makes the reading worse, so judge by the text instead.
    if words:
        heights = sorted(w['h'] for w in words)
        median_h = heights[len(heights) // 2]
        mean_conf = sum(w['conf'] for w in words) / len(words)
    else:
        median_h, mean_conf = 0, 0
    if not words or median_h < 18 or mean_conf < 70:
        scale = min(4.0, max(2.0, 30 / max(1, median_h))) if median_h else 2.0
        bigger = img.resize((int(img.width * scale), int(img.height * scale)))
        retry = _ocr_words(bigger)
        retry_conf = (sum(w['conf'] for w in retry) / len(retry)) if retry else 0
        if len(retry) > len(words) or retry_conf > mean_conf:
            words = retry
    if not words:
        raise ValueError('OCR_EMPTY')
    rows, confs, text_lines = columns_from_words(words)
    return {'tables': [rows], 'paragraphs': text_lines, 'ocr': True, 'confidence': confs}


def _lines_of(words):
    """Group positioned words into lines by their vertical centres."""
    words = sorted(words, key=lambda w: (w['y'], w['x']))
    med_h = sorted(w['h'] for w in words)[len(words) // 2] or 10
    lines, current, last_y = [], [], None
    for w in words:
        centre = w['y'] + w['h'] / 2
        if last_y is None or abs(centre - last_y) <= med_h * 0.6:
            current.append(w)
            last_y = centre if last_y is None else (last_y + centre) / 2
        else:
            lines.append(sorted(current, key=lambda x: x['x']))
            current, last_y = [w], centre
    if current:
        lines.append(sorted(current, key=lambda x: x['x']))
    return lines


def _column_starts(lines, char_w):
    """Where the columns begin, judged across the whole page.

    A column is a vertical alignment, not a wide gap: in a tightly set
    table the gaps are small, but every entry in a column still starts
    at very nearly the same x. So the left edges of all the words are
    clustered, and a cluster counts as a column only if enough separate
    lines put a word there. That is what stops a cramped PDF table from
    collapsing into one ragged column.
    """
    if len(lines) < 3:
        return []
    tol = max(char_w * 1.2, 4.0)
    gap_min = char_w * 1.5

    # A word only proposes a column if it opens its line or has real
    # whitespace before it. Without that, the second word of every
    # name ("Boateng" after "Kwesi") lines up and invents a column.
    starts = []
    for i, line in enumerate(lines):
        for j, w in enumerate(line):
            opens = j == 0 or (w['x'] - (line[j - 1]['x'] + line[j - 1]['w'])) > gap_min
            if opens:
                starts.append((w['x'], i))
    if not starts:
        return []
    starts.sort()

    clusters, current = [], [starts[0]]
    for x, i in starts[1:]:
        if x - current[-1][0] <= tol:
            current.append((x, i))
        else:
            clusters.append(current)
            current = [(x, i)]
    clusters.append(current)

    # Enough different lines must agree before a cluster is a column.
    need = max(2, int(len(lines) * 0.4))
    cols = []
    for c in clusters:
        if len({i for _x, i in c}) >= need:
            cols.append(sum(x for x, _i in c) / len(c))
    cols.sort()

    # Columns closer together than a couple of characters are one column.
    merged = []
    for x in cols:
        if merged and x - merged[-1] < char_w * 2:
            continue
        merged.append(x)
    return merged if len(merged) >= 2 else []


def _ocr_words(img):
    """Every word Tesseract is sure of, with where it sits."""
    d = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
    out = []
    for i in range(len(d['text'])):
        txt = (d['text'][i] or '').strip()
        try:
            conf = float(d['conf'][i])
        except (TypeError, ValueError):
            conf = -1.0
        if txt and conf >= 0:
            out.append({'text': txt, 'x': d['left'][i], 'y': d['top'][i],
                        'w': d['width'][i], 'h': d['height'][i], 'conf': conf})
    return out


def columns_from_words(words):
    """Rebuild a table from positioned words.

    Used for both OCR output and PDF text: each carries a position, and
    a table is only a table because of where things sit on the page.
    Column edges are found across the whole page first; only when the
    page has no consistent alignment does it fall back to splitting on
    wide gaps within each line.
    """
    lines = _lines_of(words)
    char_w = max(1.0, sum(w['w'] / max(1, len(w['text'])) for w in words) / len(words))
    col_x = _column_starts(lines, char_w)

    # Two readings of the same page: aligned columns, and wide gaps.
    # Whichever gives the steadier row shape wins — a page-wide
    # alignment that only half the rows obey is worse than no
    # alignment at all.
    by_cols = _grid_from_columns(lines, col_x, char_w) if col_x else None
    by_gaps = _grid_from_gaps(lines, char_w)
    rows, confs = (by_cols if by_cols and _steadier(by_cols[0], by_gaps[0]) else by_gaps)

    text_lines = [' '.join(w['text'] for w in line) for line in lines]
    return rows, confs, text_lines


def _steadier(a, b):
    """Which grid reads more like a table: more columns, used evenly."""
    def score(rows):
        if not rows:
            return -1.0
        filled = [sum(1 for c in r if c.strip()) for r in rows]
        avg = sum(filled) / len(filled)
        if avg < 2:
            return -1.0
        spread = sum(abs(f - avg) for f in filled) / len(filled)
        return avg - spread          # wide, and the same width each time
    return score(a) >= score(b)


def _grid_from_columns(lines, col_x, char_w):
    rows, confs = [], []
    for line in lines:
        cells = [[] for _ in col_x]
        cell_conf = [[] for _ in col_x]
        for w in line:
            idx = 0
            for k, cx in enumerate(col_x):
                if w['x'] >= cx - char_w:
                    idx = k
                else:
                    break
            cells[idx].append(w['text'])
            cell_conf[idx].append(w.get('conf', 100))
        row = [' '.join(c) for c in cells]
        if any(c.strip() for c in row):
            rows.append(row)
            confs.append([round(min(c)) if c else 100 for c in cell_conf])
    return rows, confs


def _grid_from_gaps(lines, char_w):
    gap = char_w * 2.2
    rows, confs = [], []
    for line in lines:
        cells, cell_conf = [], []
        buf, bconf = [line[0]['text']], [line[0].get('conf', 100)]
        for prev, w in zip(line, line[1:]):
            if w['x'] - (prev['x'] + prev['w']) > gap:
                cells.append(' '.join(buf)); cell_conf.append(min(bconf))
                buf, bconf = [w['text']], [w.get('conf', 100)]
            else:
                buf.append(w['text']); bconf.append(w.get('conf', 100))
        cells.append(' '.join(buf)); cell_conf.append(min(bconf))
        if any(c.strip() for c in cells):
            rows.append(cells); confs.append([round(c) for c in cell_conf])
    return rows, confs


def _rows_from_lines(lines):
    """Split lines of plain text into columns.

    Two or more spaces, a tab, a pipe or a comma all mean "next
    column" — the shapes a printed or typed class list usually takes.
    """
    rows = []
    for ln in lines:
        if '\t' in ln:
            parts = ln.split('\t')
        elif '|' in ln:
            parts = ln.split('|')
        elif re.search(r'\s{2,}', ln):
            parts = re.split(r'\s{2,}', ln)
        elif ln.count(',') >= 1:
            parts = ln.split(',')
        else:
            parts = [ln]
        parts = [p.strip() for p in parts]
        if any(parts):
            rows.append(parts)
    return rows


# ── One way in ──────────────────────────────────────────────────
IMAGE_EXT = {'.png', '.jpg', '.jpeg', '.webp', '.bmp', '.tif', '.tiff', '.heic'}

FRIENDLY = {
    'NO_PDF_READER': 'This server cannot read PDFs yet. Install pdfplumber, or save the '
                     'file as CSV, Word or Excel and upload that instead.',
    'EMPTY_PDF': 'That PDF holds no selectable text — it looks like a scan. '
                 'Upload it as a photograph or image so it can be read by OCR.',
    'NO_OCR': 'This server cannot read scans or photographs yet. Install pytesseract and '
              'the Tesseract program, or type the list into a spreadsheet instead.',
    'OCR_EMPTY': 'Nothing legible was found in that picture. A straight-on, well-lit photo '
                 'of the page usually reads best.',
}


def extract(filename: str, data: bytes):
    """Read any supported file into {tables, paragraphs, kind, ocr?}.

    Raises ValueError with a sentence fit to show the user.
    """
    name = (filename or '').lower()
    ext = name[name.rfind('.'):] if '.' in name else ''
    try:
        if ext == '.csv' or ext == '.tsv' or ext == '.txt':
            out = read_csv(data); kind = 'csv'
        elif ext == '.docx':
            out = read_docx(data); kind = 'docx'
        elif ext in ('.xlsx', '.xlsm'):
            out = read_xlsx(data); kind = 'xlsx'
        elif ext == '.pdf':
            out = read_pdf(data); kind = 'pdf'
        elif ext in IMAGE_EXT:
            out = read_image(data); kind = 'image'
        elif ext == '.doc':
            raise ValueError('The old .doc format cannot be read. Open it in Word and '
                             '"Save As" .docx, then upload that.')
        elif ext == '.xls':
            raise ValueError('The old .xls format cannot be read. Open it in Excel and '
                             '"Save As" .xlsx, then upload that.')
        else:
            raise ValueError(f'{ext or "That file type"} is not supported. Upload a CSV, '
                             'Excel, Word, PDF or a photograph.')
    except ValueError as e:
        raise ValueError(FRIENDLY.get(str(e), str(e)))
    except zipfile.BadZipFile:
        raise ValueError('That file is damaged, or it is not really the format its name says.')
    out['kind'] = kind
    return out
