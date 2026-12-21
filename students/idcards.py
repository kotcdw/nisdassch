"""Student ID cards: credit-card size (85.6 x 54 mm), ten to an A4 page.

Each card carries the school's name and logo, the pupil's photograph
(or initials when there is none), name, admission number, class, date
of birth, a guardian's phone number, the year it is valid for and a QR
code. The QR code holds the school code and admission number, which is
enough for a gate or library scanner to find the pupil and carries no
private details.
"""
from io import BytesIO

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from schoolsettings.models import SchoolProfile

NAVY = colors.HexColor('#121f5c')
GREEN = colors.HexColor('#1f7a4d')
MUTED = colors.HexColor('#5b6478')
LINE = colors.HexColor('#d9dfea')

CARD_W, CARD_H = 85.6 * mm, 54 * mm
COLS, ROWS = 2, 5


def qr_payload(student, school=None):
    code = (school.short_name if school else 'NISDAS') or 'NISDAS'
    return f'{code}:STU:{student.admission_no}'


def _fit(c, text, font, size, max_w, min_size=5.5):
    """Shrink the font until the text fits, then cut it if it still doesn't."""
    while size > min_size and c.stringWidth(text, font, size) > max_w:
        size -= 0.5
    while text and c.stringWidth(text, font, size) > max_w:
        text = text[:-2] + '…'
    return size, text


def _image(field):
    try:
        if field and field.name:
            field.open('rb')
            data = field.read()
            field.close()
            return ImageReader(BytesIO(data))
    except Exception:
        return None
    return None


def _initials(name):
    parts = (name or '').split()
    if not parts:
        return 'S'
    return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else '')).upper()


def _draw_card(c, x, y, s, school, logo, year_label):
    # frame
    c.setStrokeColor(LINE)
    c.setLineWidth(0.6)
    c.setFillColor(colors.white)
    c.roundRect(x, y, CARD_W, CARD_H, 3 * mm, stroke=1, fill=1)

    # header band
    band = 12 * mm
    c.setFillColor(NAVY)
    p = c.beginPath()
    r = 3 * mm
    p.moveTo(x, y + CARD_H - band)
    p.lineTo(x, y + CARD_H - r)
    p.arcTo(x, y + CARD_H - 2 * r, x + 2 * r, y + CARD_H, startAng=180, extent=-90)
    p.lineTo(x + CARD_W - r, y + CARD_H)
    p.arcTo(x + CARD_W - 2 * r, y + CARD_H - 2 * r, x + CARD_W, y + CARD_H, startAng=90, extent=-90)
    p.lineTo(x + CARD_W, y + CARD_H - band)
    p.close()
    c.drawPath(p, stroke=0, fill=1)
    tx = x + 3 * mm
    if logo:
        c.drawImage(logo, x + 2.5 * mm, y + CARD_H - band + 1.5 * mm, 9 * mm, 9 * mm,
                    preserveAspectRatio=True, mask='auto')
        tx = x + 13 * mm
    name = (school.name if school else 'School') or 'School'
    size, name = _fit(c, name.upper(), 'Helvetica-Bold', 8.5, CARD_W - (tx - x) - 3 * mm)
    c.setFillColor(colors.white)
    c.setFont('Helvetica-Bold', size)
    c.drawString(tx, y + CARD_H - 5.5 * mm, name)
    c.setFont('Helvetica', 6)
    c.drawString(tx, y + CARD_H - 9.3 * mm, 'STUDENT IDENTITY CARD')

    # photo
    px, py, pw, ph = x + 3 * mm, y + 9 * mm, 20 * mm, 25 * mm
    photo = _image(s.photo)
    if photo:
        c.drawImage(photo, px, py, pw, ph, preserveAspectRatio=True, anchor='c', mask='auto')
        c.setStrokeColor(LINE)
        c.rect(px, py, pw, ph, stroke=1, fill=0)
    else:
        c.setFillColor(colors.HexColor('#e8ecf5'))
        c.rect(px, py, pw, ph, stroke=0, fill=1)
        c.setFillColor(NAVY)
        c.setFont('Helvetica-Bold', 16)
        c.drawCentredString(px + pw / 2, py + ph / 2 - 5, _initials(s.full_name))

    # details
    dx = x + 26 * mm
    max_w = CARD_W - 26 * mm - 22 * mm
    size, full = _fit(c, s.full_name, 'Helvetica-Bold', 9, max_w + 18 * mm)
    c.setFillColor(NAVY)
    c.setFont('Helvetica-Bold', size)
    c.drawString(dx, y + CARD_H - band - 5 * mm, full)

    guardian = next((g for g in s.guardians.all() if g.is_primary), None) or next(iter(s.guardians.all()), None)
    rows = [
        ('Adm. No.', s.admission_no),
        ('Class', s.school_class.name if s.school_class else '—'),
        ('Born', s.date_of_birth.strftime('%d %b %Y') if s.date_of_birth else '—'),
        ('Sex', 'Female' if s.gender == 'F' else 'Male'),
        ('Contact', (guardian.phone if guardian and guardian.phone else '—')),
    ]
    ly = y + CARD_H - band - 10 * mm
    for label, value in rows:
        c.setFont('Helvetica', 5.8)
        c.setFillColor(MUTED)
        c.drawString(dx, ly, label.upper())
        vs, val = _fit(c, str(value), 'Helvetica-Bold', 7, max_w - 11 * mm)
        c.setFont('Helvetica-Bold', vs)
        c.setFillColor(colors.black)
        c.drawString(dx + 11 * mm, ly, val)
        ly -= 4 * mm

    # QR
    q = QrCodeWidget(qr_payload(s, school))
    q.barLevel = 'M'
    b = q.getBounds()
    qs = 19 * mm
    d = Drawing(qs, qs, transform=[qs / (b[2] - b[0]), 0, 0, qs / (b[3] - b[1]), 0, 0])
    d.add(q)
    renderPDF.draw(d, c, x + CARD_W - qs - 2 * mm, y + 9.5 * mm)

    # footer band
    c.setFillColor(GREEN)
    c.rect(x + 0.3 * mm, y + 0.3 * mm, CARD_W - 0.6 * mm, 6.5 * mm, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont('Helvetica', 6)
    foot = f'Valid: {year_label}' if year_label else 'Valid while on roll'
    if school and school.phone:
        foot += f'   ·   If found, call {school.phone}'
    _, foot = _fit(c, foot, 'Helvetica', 6, CARD_W - 6 * mm)
    c.drawString(x + 3 * mm, y + 2.6 * mm, foot)


def id_cards_pdf(students, year_label=''):
    """A PDF with one card per pupil, ten to a page, with cut margins."""
    school = SchoolProfile.objects.first()
    logo = _image(school.logo) if school else None
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle('Student ID cards')
    page_w, page_h = A4
    gap_x, gap_y = 8 * mm, 3 * mm
    left = (page_w - (COLS * CARD_W + (COLS - 1) * gap_x)) / 2
    top = page_h - (page_h - (ROWS * CARD_H + (ROWS - 1) * gap_y)) / 2
    per_page = COLS * ROWS
    students = list(students)
    if not students:
        c.setFont('Helvetica', 11)
        c.drawString(20 * mm, page_h - 30 * mm, 'No pupils to print.')
    for i, s in enumerate(students):
        if i and i % per_page == 0:
            c.showPage()
        slot = i % per_page
        col, row = slot % COLS, slot // COLS
        x = left + col * (CARD_W + gap_x)
        y = top - (row + 1) * CARD_H - row * gap_y
        _draw_card(c, x, y, s, school, logo, year_label)
    c.save()
    return buf.getvalue()
