"""
Lesson-note export — Word (.docx) and PDF.

Every export carries the GES/NaCCa header, the facts table, the three phases,
assessment & remarks, and all 8 artefacts (slides, worksheet, homework, rubric,
materials list, local vocabulary, teacher script) on their own pages.

Both renderers share one normaliser — build_lesson_bundle() — so the Word and
PDF files tell the same story and never drift.
"""
from __future__ import annotations
import io
from typing import Any

SCHOOL = "Naylor International S.D.A School"
BRAND = "NISDAS"


# ────────────────────────────────────────────────────────────────── normaliser ──

def build_lesson_bundle(plan) -> dict:
    """Convert a LessonPlan model instance into the structured dict both
    renderers consume. Keeps every tolerance in one place."""
    def _j(field, default):
        v = getattr(plan, field, None)
        return v if v else default

    return {
        "school": SCHOOL,
        "class_name": plan.class_name or "",
        "subject": plan.subject or "",
        "date": plan.date.isoformat() if plan.date else "",
        "week": plan.week or "",
        "period": plan.period or "",
        "duration": plan.duration or "",
        "strand": plan.strand or "",
        "sub_strand": plan.sub_strand or "",
        "indicator": plan.indicator or "",
        "core_competencies": plan.core_competencies or "",
        "teacher": getattr(plan.teacher, "get_full_name", lambda: "")() or getattr(plan.teacher, "username", ""),
        "rpk": plan.rpk or "",
        "tlms": plan.tlms or "",
        "phase1": plan.phase1 or "",
        "phase2": plan.phase2 or "",
        "phase3": plan.phase3 or "",
        "assessment": plan.assessment or "",
        "remarks": plan.remarks or "",
        "slides": _j("slides", []),
        "worksheet": _j("worksheet", {}),
        "homework": _j("homework", {}),
        "rubric": _j("rubric", []),
        "materials_list": _j("materials_list", []),
        "local_vocab": _j("local_vocab", []),
        "teacher_script": _j("teacher_script", {}),
    }


# ───────────────────────────────────────────────────────────────── Word (.docx) ──

def render_docx(plan) -> bytes:
    from docx import Document
    from docx.shared import Pt, Cm, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement

    b = build_lesson_bundle(plan)
    doc = Document()

    # Margins
    for section in doc.sections:
        section.left_margin = Cm(1.8)
        section.right_margin = Cm(1.8)
        section.top_margin = Cm(1.5)
        section.bottom_margin = Cm(1.5)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)

    GREEN = RGBColor(0x04, 0x78, 0x57)

    def h(text, size=18, color=None, align=None, bold=True):
        p = doc.add_paragraph()
        if align:
            p.alignment = align
        r = p.add_run(text)
        r.bold = bold
        r.font.size = Pt(size)
        if color:
            r.font.color.rgb = color
        return p

    def section_header(text):
        p = doc.add_paragraph()
        r = p.add_run(text.upper())
        r.bold = True
        r.font.size = Pt(12)
        r.font.color.rgb = GREEN
        return p

    def para(text):
        if not text:
            return
        p = doc.add_paragraph()
        p.add_run(str(text))
        return p

    # ─── Cover / header ───
    h(SCHOOL, size=16, color=GREEN, align=WD_ALIGN_PARAGRAPH.CENTER)
    h(f"Lesson Note — {b['subject']} · {b['class_name']}", size=14, align=WD_ALIGN_PARAGRAPH.CENTER, bold=False)

    # ─── Facts table ───
    tbl = doc.add_table(rows=5, cols=4)
    tbl.style = "Light Grid Accent 1"
    rows = [
        ("Week / Period", f"{b['week']} / {b['period']}", "Duration", b["duration"]),
        ("Date", b["date"], "Teacher", b["teacher"]),
        ("Strand", b["strand"], "Sub-strand", b["sub_strand"]),
        ("Indicator", b["indicator"], "", ""),
        ("Core competencies", b["core_competencies"], "", ""),
    ]
    for i, (k1, v1, k2, v2) in enumerate(rows):
        cells = tbl.rows[i].cells
        cells[0].text = k1
        cells[1].text = v1
        cells[2].text = k2
        cells[3].text = v2
        # Bold the label cells
        for idx in (0, 2):
            for r in cells[idx].paragraphs[0].runs:
                r.bold = True
        if i in (3, 4):
            # Merge value cell across last two columns
            cells[1].merge(cells[3])

    doc.add_paragraph()

    # ─── RPK & TLMs ───
    section_header("Relevant Previous Knowledge")
    para(b["rpk"])
    section_header("Teaching & Learning Materials")
    para(b["tlms"])

    # ─── Phases ───
    for num, key in [(1, "phase1"), (2, "phase2"), (3, "phase3")]:
        section_header(f"Phase {num}")
        para(b[key])

    section_header("Assessment")
    para(b["assessment"])
    section_header("Remarks")
    para(b["remarks"])

    # ─── Artefacts, one per page ───
    def new_page():
        doc.add_page_break()

    # Slides
    if b["slides"]:
        new_page()
        section_header("Projector Slides")
        for i, s in enumerate(b["slides"], 1):
            p = doc.add_paragraph()
            r = p.add_run(f"Slide {i} — {s.get('title', '')}")
            r.bold = True
            for bul in (s.get("bullets") or []):
                doc.add_paragraph(f"• {bul}", style="List Bullet")
            if s.get("notes"):
                p = doc.add_paragraph()
                r = p.add_run(f"Teacher notes: {s['notes']}")
                r.italic = True
            doc.add_paragraph()

    # Worksheet
    ws = b["worksheet"]
    if ws and (ws.get("questions") or []):
        new_page()
        section_header(ws.get("title") or "Practice Worksheet")
        if ws.get("instructions"):
            para(ws["instructions"])
        for i, q in enumerate(ws["questions"], 1):
            marks = q.get("marks")
            qt = f"{i}. {q.get('q', '')}"
            if marks:
                qt += f"  [{marks}]"
            para(qt)
            if q.get("answer"):
                p = doc.add_paragraph()
                r = p.add_run(f"   Answer: {q['answer']}")
                r.italic = True
        if ws.get("total_marks"):
            para(f"Total marks: {ws['total_marks']}")

    # Homework
    hw = b["homework"]
    if hw and (hw.get("questions") or []):
        new_page()
        section_header(hw.get("title") or "Homework")
        if hw.get("instructions"):
            para(hw["instructions"])
        if hw.get("due_in_days"):
            para(f"Due in {hw['due_in_days']} day(s).")
        for i, q in enumerate(hw["questions"], 1):
            para(f"{i}. {q.get('q', '')}")
            if q.get("answer"):
                p = doc.add_paragraph()
                r = p.add_run(f"   Answer: {q['answer']}")
                r.italic = True

    # Rubric
    if b["rubric"]:
        new_page()
        section_header("Mark Rubric")
        tbl = doc.add_table(rows=1, cols=3)
        tbl.style = "Light Grid Accent 1"
        hdr = tbl.rows[0].cells
        for i, label in enumerate(["Level", "Score", "Descriptor"]):
            hdr[i].text = label
            hdr[i].paragraphs[0].runs[0].bold = True
        for r in b["rubric"]:
            row = tbl.add_row().cells
            row[0].text = str(r.get("level", ""))
            row[1].text = str(r.get("score_range", ""))
            row[2].text = str(r.get("descriptor", ""))

    # Materials
    if b["materials_list"]:
        new_page()
        section_header("Materials List")
        for m in b["materials_list"]:
            p = doc.add_paragraph()
            r = p.add_run(f"• {m.get('item', '')}")
            r.bold = True
            if m.get("purpose"):
                p.add_run(f" — {m['purpose']}")
            if m.get("sourcing_hint"):
                p2 = doc.add_paragraph()
                rr = p2.add_run(f"   Sourcing: {m['sourcing_hint']}")
                rr.italic = True

    # Local vocab
    if b["local_vocab"]:
        new_page()
        section_header("Local Vocabulary")
        tbl = doc.add_table(rows=1, cols=4)
        tbl.style = "Light Grid Accent 1"
        hdr = tbl.rows[0].cells
        for i, label in enumerate(["English", "Twi", "Ewe", "Ga"]):
            hdr[i].text = label
            hdr[i].paragraphs[0].runs[0].bold = True
        for v in b["local_vocab"]:
            row = tbl.add_row().cells
            row[0].text = str(v.get("term", ""))
            row[1].text = str(v.get("twi", ""))
            row[2].text = str(v.get("ewe", ""))
            row[3].text = str(v.get("ga", ""))

    # Teacher script
    ts = b["teacher_script"]
    if ts and any((ts.get(k) or []) for k in ("intro", "main", "closure")):
        new_page()
        section_header("Teacher Read-Aloud Script")
        for key, label in [("intro", "Introduction"), ("main", "Main"), ("closure", "Closure")]:
            lines = ts.get(key) or []
            if not lines:
                continue
            p = doc.add_paragraph()
            r = p.add_run(label)
            r.bold = True
            r.font.color.rgb = GREEN
            for line in lines:
                p = doc.add_paragraph()
                rr = p.add_run(f"“{line}”")
                rr.italic = True

    # Footer-ish
    doc.add_paragraph()
    p = doc.add_paragraph()
    r = p.add_run(f"Produced by SIONAI · {BRAND}")
    r.italic = True
    r.font.size = Pt(9)
    r.font.color.rgb = RGBColor(0x6b, 0x72, 0x80)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ─────────────────────────────────────────────────────────────────── PDF (ReportLab) ──

def render_pdf(plan) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether
    )

    b = build_lesson_bundle(plan)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=2 * cm, rightMargin=2 * cm,
        topMargin=1.8 * cm, bottomMargin=1.8 * cm,
        title=f"Lesson Note — {b['subject']} · {b['class_name']}",
        author=BRAND,
    )

    GREEN = colors.HexColor("#047857")
    MUTED = colors.HexColor("#6b7280")
    GREY = colors.HexColor("#e5e7eb")

    ss = getSampleStyleSheet()
    H1 = ParagraphStyle("H1", parent=ss["Heading1"], fontSize=18, textColor=GREEN,
                        alignment=TA_CENTER, spaceAfter=4)
    H2 = ParagraphStyle("H2", parent=ss["Heading2"], fontSize=12, textColor=GREEN,
                        alignment=TA_LEFT, spaceAfter=4, spaceBefore=12, leading=16)
    SUB = ParagraphStyle("SUB", parent=ss["BodyText"], fontSize=12, alignment=TA_CENTER,
                          spaceAfter=12)
    BODY = ParagraphStyle("BODY", parent=ss["BodyText"], fontSize=11, leading=15, spaceAfter=6)
    ITAL = ParagraphStyle("ITAL", parent=BODY, fontName="Helvetica-Oblique", textColor=MUTED)
    FOOTER = ParagraphStyle("FOOTER", parent=BODY, fontSize=8, textColor=MUTED,
                             alignment=TA_CENTER)

    def P(txt, s=BODY):
        return Paragraph((txt or "").replace("\n", "<br/>"), s)

    flow = []

    # ── Cover / header ──
    flow.append(P(SCHOOL, H1))
    flow.append(P(f"Lesson Note — {b['subject']} · {b['class_name']}", SUB))

    # ── Facts table ──
    facts_rows = [
        ["Week / Period", f"{b['week']} / {b['period']}", "Duration", b["duration"]],
        ["Date", b["date"], "Teacher", b["teacher"]],
        ["Strand", b["strand"], "Sub-strand", b["sub_strand"]],
        ["Indicator", P(b["indicator"], BODY), "", ""],
        ["Core competencies", P(b["core_competencies"], BODY), "", ""],
    ]
    facts = Table(facts_rows, colWidths=[3.5 * cm, 6.5 * cm, 3.5 * cm, 3 * cm])
    facts.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, GREY),
        ("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke),
        ("BACKGROUND", (2, 0), (2, -1), colors.whitesmoke),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("SPAN", (1, 3), (3, 3)),
        ("SPAN", (1, 4), (3, 4)),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    flow.append(facts)

    # ── RPK & TLMs ──
    flow.append(P("Relevant Previous Knowledge", H2))
    flow.append(P(b["rpk"]))
    flow.append(P("Teaching &amp; Learning Materials", H2))
    flow.append(P(b["tlms"]))

    # ── Phases ──
    for num, key in [(1, "phase1"), (2, "phase2"), (3, "phase3")]:
        flow.append(P(f"Phase {num}", H2))
        flow.append(P(b[key]))

    flow.append(P("Assessment", H2))
    flow.append(P(b["assessment"]))
    flow.append(P("Remarks", H2))
    flow.append(P(b["remarks"]))

    # ── Slides ──
    if b["slides"]:
        flow.append(PageBreak())
        flow.append(P("Projector Slides", H2))
        for i, s in enumerate(b["slides"], 1):
            block = [P(f"<b>Slide {i} — {s.get('title', '')}</b>", BODY)]
            for bul in (s.get("bullets") or []):
                block.append(P(f"• {bul}", BODY))
            if s.get("notes"):
                block.append(P(f"Teacher notes: {s['notes']}", ITAL))
            block.append(Spacer(1, 6))
            flow.append(KeepTogether(block))

    # ── Worksheet ──
    ws = b["worksheet"]
    if ws and (ws.get("questions") or []):
        flow.append(PageBreak())
        flow.append(P(ws.get("title") or "Practice Worksheet", H2))
        if ws.get("instructions"):
            flow.append(P(ws["instructions"], ITAL))
        for i, q in enumerate(ws["questions"], 1):
            qt = f"{i}. {q.get('q', '')}"
            if q.get("marks"):
                qt += f" <font color='#9ca3af'>[{q['marks']}]</font>"
            flow.append(P(qt))
            if q.get("answer"):
                flow.append(P(f"&nbsp;&nbsp;&nbsp;Answer: {q['answer']}", ITAL))
        if ws.get("total_marks"):
            flow.append(P(f"<b>Total marks:</b> {ws['total_marks']}"))

    # ── Homework ──
    hw = b["homework"]
    if hw and (hw.get("questions") or []):
        flow.append(PageBreak())
        flow.append(P(hw.get("title") or "Homework", H2))
        if hw.get("instructions"):
            flow.append(P(hw["instructions"], ITAL))
        if hw.get("due_in_days"):
            flow.append(P(f"Due in {hw['due_in_days']} day(s).", ITAL))
        for i, q in enumerate(hw["questions"], 1):
            flow.append(P(f"{i}. {q.get('q', '')}"))
            if q.get("answer"):
                flow.append(P(f"&nbsp;&nbsp;&nbsp;Answer: {q['answer']}", ITAL))

    # ── Rubric ──
    if b["rubric"]:
        flow.append(PageBreak())
        flow.append(P("Mark Rubric", H2))
        data = [["Level", "Score", "Descriptor"]]
        for r in b["rubric"]:
            data.append([
                str(r.get("level", "")),
                str(r.get("score_range", "")),
                P(str(r.get("descriptor", "")), BODY),
            ])
        tbl = Table(data, colWidths=[4 * cm, 3 * cm, 9.5 * cm])
        tbl.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.4, GREY),
            ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 10),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ]))
        flow.append(tbl)

    # ── Materials ──
    if b["materials_list"]:
        flow.append(PageBreak())
        flow.append(P("Materials List", H2))
        for m in b["materials_list"]:
            line = f"<b>• {m.get('item', '')}</b>"
            if m.get("purpose"):
                line += f" — {m['purpose']}"
            flow.append(P(line))
            if m.get("sourcing_hint"):
                flow.append(P(f"&nbsp;&nbsp;&nbsp;Sourcing: {m['sourcing_hint']}", ITAL))

    # ── Local vocab ──
    if b["local_vocab"]:
        flow.append(PageBreak())
        flow.append(P("Local Vocabulary", H2))
        data = [["English", "Twi", "Ewe", "Ga"]]
        for v in b["local_vocab"]:
            data.append([v.get("term", ""), v.get("twi", ""), v.get("ewe", ""), v.get("ga", "")])
        tbl = Table(data, colWidths=[4 * cm, 4 * cm, 4 * cm, 4 * cm])
        tbl.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.4, GREY),
            ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 10),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ]))
        flow.append(tbl)

    # ── Teacher script ──
    ts = b["teacher_script"]
    if ts and any((ts.get(k) or []) for k in ("intro", "main", "closure")):
        flow.append(PageBreak())
        flow.append(P("Teacher Read-Aloud Script", H2))
        for key, label in [("intro", "Introduction"), ("main", "Main"), ("closure", "Closure")]:
            lines = ts.get(key) or []
            if not lines:
                continue
            flow.append(P(f"<b><font color='#047857'>{label}</font></b>", BODY))
            for line in lines:
                flow.append(P(f"“{line}”", ITAL))

    flow.append(Spacer(1, 12))
    flow.append(P(f"Produced by SIONAI · {BRAND}", FOOTER))

    doc.build(flow)
    return buf.getvalue()


# ───────────────────────────────────────────────────── filename helper ──

def filename_for(plan, ext: str) -> str:
    safe = lambda s: "".join(ch for ch in (s or "") if ch.isalnum() or ch in " .-_") or "lesson"
    cls = safe(plan.class_name or "")
    sub = safe(plan.subject or "")
    wk = safe(str(plan.week) if plan.week else "")
    parts = [p for p in [cls, sub, f"Week {wk}" if wk else "", "Lesson Note"] if p]
    return " - ".join(parts) + "." + ext.lstrip(".")
