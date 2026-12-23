"""Full teaching materials generator.

For a given lesson plan, SIONAI produces six extra artefacts the teacher
needs to walk into class ready:

    slides          — 8-12 bulleted slides for the classroom projector
    worksheet       — 10-15 practice questions with answer key
    homework        — 5-8 follow-up questions for home
    rubric          — assessment mark scheme with level descriptors
    materials_list  — TLMs with local-sourcing hints for Ghana
    local_vocab     — key terms translated to Twi + Ewe + Ga
    teacher_script  — sample sentences per phase, read-aloud ready

Everything grounds on the pgvector brain (phase 2 corpus) and uses the
free LLM rotation. Deterministic fallbacks kick in when no LLM is
available, so the UI always has something to render.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

log = logging.getLogger(__name__)


def _retrieve_context(subject: str, strand: str, sub_strand: str,
                      indicator: str, level: str = '') -> str:
    """Build a one-shot RAG context block for the materials generator."""
    try:
        from knowledge_base.retrieval import search_chunks, build_context
        query = f'{sub_strand or strand} {subject} {indicator}'.strip()
        chunks = search_chunks(query, k=4, audience='teachers_only',
                               level=level, subject=subject)
        return build_context(chunks, max_chars=4000)
    except Exception as e:
        log.debug('materials RAG context lookup failed: %s', e)
        return ''


def _llm_json(prompt: str, system: str, temperature: float = 0.4) -> dict | list:
    """Call the LLM rotation and parse its JSON response — tolerant of code fences."""
    try:
        from ai_assistant import llm_rotation
        result = llm_rotation.chat(
            [{'role': 'system', 'content': system},
             {'role': 'user',   'content': prompt}],
            temperature=temperature,
        )
    except Exception as e:
        log.info('materials LLM unavailable, using deterministic fallback: %s', e)
        return {}
    text = (result.get('content') or '').strip() if isinstance(result, dict) else str(result)
    # Strip markdown fences, leading narration, trailing commentary
    m = re.search(r'```(?:json)?\s*([\s\S]+?)\s*```', text)
    if m:
        text = m.group(1).strip()
    # Isolate the first top-level JSON object or list
    for opener, closer in (('{', '}'), ('[', ']')):
        if opener in text:
            start = text.find(opener)
            end = text.rfind(closer)
            if 0 <= start < end:
                text = text[start:end + 1]
                break
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        log.warning('materials JSON parse failed (%s): %s', e, text[:200])
        return {}


# ─────────────────────────── Deterministic fallbacks ────────────────────

def _fallback_slides(plan: dict) -> list[dict]:
    """A 10-slide skeleton teachers can edit if the LLM is down."""
    sub = plan.get('sub_strand') or plan.get('strand') or 'the topic'
    indicator = plan.get('indicator') or 'the learning objective'
    return [
        {'title': f'{sub}', 'bullets': [indicator], 'notes': 'Welcome learners and state the objective.'},
        {'title': 'Starter', 'bullets': ['Review previous lesson', '3 quick recall questions'],
         'notes': 'Warm up for 5 minutes.'},
        {'title': 'Today\'s objectives', 'bullets': [indicator, 'Why this matters'], 'notes': ''},
        {'title': 'Key terms', 'bullets': ['Term 1', 'Term 2', 'Term 3'],
         'notes': 'Write on the board. Have learners copy.'},
        {'title': 'Main idea', 'bullets': ['Core explanation goes here'], 'notes': 'Teacher explains + examples.'},
        {'title': 'Worked example', 'bullets': ['Step-by-step model'], 'notes': 'I DO — model the thinking.'},
        {'title': 'Guided practice', 'bullets': ['Work one together'], 'notes': 'WE DO — class answers.'},
        {'title': 'Pair work', 'bullets': ['Learners try in pairs'], 'notes': 'YOU DO — circulate and help.'},
        {'title': 'Check for understanding', 'bullets': ['3 questions'], 'notes': 'Formative — thumb up/down.'},
        {'title': 'Summary', 'bullets': ['Recap of key points', 'Homework assigned'], 'notes': 'Preview next lesson.'},
    ]


def _fallback_worksheet(plan: dict) -> dict:
    sub = plan.get('sub_strand') or 'the topic'
    return {
        'title': f'Practice worksheet — {sub}',
        'instructions': 'Answer all questions. Show your working.',
        'total_marks': 20,
        'questions': [
            {'q': f'Define {sub} in your own words.', 'type': 'short', 'marks': 3, 'answer': '(teacher to provide)'},
            {'q': f'Give two examples of {sub}.', 'type': 'short', 'marks': 2, 'answer': '(teacher to provide)'},
            {'q': f'Why is {sub} important?', 'type': 'long', 'marks': 5, 'answer': '(teacher to provide)'},
            {'q': f'Apply {sub} in a real-life situation.', 'type': 'long', 'marks': 5, 'answer': '(teacher to provide)'},
            {'q': f'Compare {sub} with something you already know.', 'type': 'long', 'marks': 5, 'answer': '(teacher to provide)'},
        ],
    }


def _fallback_homework(plan: dict) -> dict:
    sub = plan.get('sub_strand') or 'the topic'
    return {
        'title': f'Homework — {sub}',
        'due_in_days': 2,
        'instructions': 'Complete in your exercise book. Bring tomorrow.',
        'questions': [
            {'q': f'Write 3 sentences about {sub}.', 'answer': '(teacher to provide)'},
            {'q': f'Ask a parent or elder one thing they know about {sub}. Write it down.',
             'answer': '(open — any reasonable answer)'},
            {'q': f'Draw one picture that shows {sub}.', 'answer': '(open)'},
        ],
    }


def _fallback_rubric(plan: dict) -> list[dict]:
    return [
        {'level': 'Highly proficient', 'score_range': '80-100%',
         'descriptor': 'Explains the concept clearly, gives multiple examples, applies to new situations.'},
        {'level': 'Proficient', 'score_range': '65-79%',
         'descriptor': 'Explains the concept correctly with one example, applies with minor help.'},
        {'level': 'Approaching', 'score_range': '50-64%',
         'descriptor': 'Can define key terms but struggles to apply. Needs prompting.'},
        {'level': 'Emerging', 'score_range': 'below 50%',
         'descriptor': 'Attempts an answer but shows basic misconceptions. Needs re-teaching.'},
    ]


def _fallback_materials(plan: dict) -> list[dict]:
    tlms = (plan.get('tlms') or '').strip()
    items = [t.strip() for t in re.split(r'[,\n;]', tlms) if t.strip()]
    if not items:
        items = ['Pictures / charts', 'Real objects', 'Exercise books', 'Chalkboard']
    hints = {
        'chart':  'A3 charts from Kingsway, Melcom or any bookshop. Make your own with manila card.',
        'card':   'Buy manila card from any stationery shop.',
        'book':   'Textbook from the school library.',
        'object': 'Real objects — pick from the school compound or ask learners to bring.',
    }
    out = []
    for i in items[:10]:
        hint = next((v for k, v in hints.items() if k in i.lower()), 'Source locally — most towns have a market or stationery shop.')
        out.append({'item': i, 'purpose': 'Teaching aid', 'sourcing_hint': hint})
    return out


def _fallback_local_vocab(plan: dict) -> list[dict]:
    """Minimum: list the sub-strand and a couple of likely key terms."""
    sub = plan.get('sub_strand') or plan.get('strand') or ''
    return [
        {'term': sub, 'twi': '(teacher to provide)', 'ewe': '(teacher to provide)', 'ga': '(teacher to provide)'},
    ]


def _fallback_teacher_script(plan: dict) -> dict:
    sub = plan.get('sub_strand') or 'this topic'
    indicator = plan.get('indicator') or ''
    return {
        'intro': [
            f'Good morning, class. Today we will learn about {sub}.',
            'Who can remind us what we learned last time?',
            f'By the end of this lesson, you should be able to: {indicator}.',
        ],
        'main': [
            'Let me explain, then we will try together.',
            'Watch carefully — I will show you one example.',
            'Now let us try one together as a class.',
            'In pairs, try the next one. I will come around to help.',
        ],
        'closure': [
            'Let us summarise what we have learned today.',
            'Who can tell me one new thing they learned?',
            'For homework, please answer the questions on page [X]. See you tomorrow.',
        ],
    }


# ─────────────────────────── LLM-powered generators ──────────────────────

def _generate(prompt_name: str, instructions: str, schema_hint: str,
              plan: dict, context: str, snippets: list[str]) -> Any:
    """One LLM call for a specific material type. Returns parsed JSON or None on failure."""
    snippet_text = ', '.join(snippets) if snippets else 'none'
    system = (
        "You are SIONAI, a GES-trained Ghanaian teaching assistant. Produce teaching "
        "materials in valid JSON that matches the schema. Use Ghanaian context — "
        "names like Ama, Kwame; places like Accra, Kumasi; currency in cedis; local "
        "examples where natural. Output JSON only, no narration."
    )
    user = f"""LESSON METADATA
Level     : {plan.get('class') or plan.get('class_name')}
Subject   : {plan.get('subject')}
Strand    : {plan.get('strand')}
Sub-strand: {plan.get('sub_strand')}
Indicator : {plan.get('indicator')}
Duration  : {plan.get('duration')}
Snippets  : {snippet_text}

CONTEXT (from curriculum + open textbooks, cite with [1], [2] where helpful)
{context or '(no additional context available)'}

TASK
{instructions}

SCHEMA
{schema_hint}

Return JSON only.
"""
    return _llm_json(user, system)


def generate_slides(plan: dict, context: str, snippets: list[str]) -> list[dict]:
    schema = ('[{"title": "...", "bullets": ["...", "..."], '
              '"notes": "What the teacher says / does"}, ...]  (8-12 slides)')
    instructions = (
        'Produce 8-12 teaching slides for the classroom projector. Each slide has a short title, '
        '2-4 bullet points, and brief teacher notes. The first slide introduces the objective. '
        'The last slide summarises and previews homework.'
    )
    data = _generate('slides', instructions, schema, plan, context, snippets)
    if isinstance(data, list) and data:
        out = []
        for s in data:
            if not isinstance(s, dict):
                continue
            out.append({
                'title':   str(s.get('title', ''))[:120],
                'bullets': [str(b)[:200] for b in (s.get('bullets') or [])][:6],
                'notes':   str(s.get('notes', ''))[:400],
            })
        if out:
            return out
    return _fallback_slides(plan)


def generate_worksheet(plan: dict, context: str, snippets: list[str]) -> dict:
    schema = ('{"title": "...", "instructions": "...", "total_marks": N, '
              '"questions": [{"q": "...", "type": "short|long|mcq", '
              '"marks": N, "answer": "..."}]}  (10-15 questions)')
    instructions = (
        'Produce a student worksheet with 10-15 practice questions. Mix short-answer, '
        'long-answer and 2-3 multiple-choice. Include an answer key for every question. '
        'Mark values should total between 20 and 30.'
    )
    data = _generate('worksheet', instructions, schema, plan, context, snippets)
    if isinstance(data, dict) and (data.get('questions') or []):
        return data
    return _fallback_worksheet(plan)


def generate_homework(plan: dict, context: str, snippets: list[str]) -> dict:
    schema = ('{"title": "...", "due_in_days": N, "instructions": "...", '
              '"questions": [{"q": "...", "answer": "..."}]}  (5-8 questions)')
    instructions = (
        'Produce a homework assignment with 5-8 follow-up questions. Should reinforce the lesson '
        'without introducing new concepts. At least one question should connect the topic to '
        'daily Ghanaian life. Include an answer key.'
    )
    data = _generate('homework', instructions, schema, plan, context, snippets)
    if isinstance(data, dict) and (data.get('questions') or []):
        return data
    return _fallback_homework(plan)


def generate_rubric(plan: dict, context: str, snippets: list[str]) -> list[dict]:
    schema = '[{"level": "...", "score_range": "...", "descriptor": "..."}, ...]  (4 levels)'
    instructions = (
        'Produce a 4-level assessment rubric: Highly proficient, Proficient, Approaching, Emerging. '
        'Each level has a percentage band and a one-sentence descriptor of what a learner at that '
        'level can do. Descriptors should be specific to this indicator.'
    )
    data = _generate('rubric', instructions, schema, plan, context, snippets)
    if isinstance(data, list) and len(data) >= 3:
        return data
    return _fallback_rubric(plan)


def generate_materials(plan: dict, context: str, snippets: list[str]) -> list[dict]:
    schema = ('[{"item": "...", "purpose": "...", '
              '"sourcing_hint": "Where to find it in Ghana (market, school compound, free)"}, ...]')
    instructions = (
        'Produce a materials list of 5-10 teaching and learning materials (TLMs). For each item, '
        'give its teaching purpose and a practical sourcing hint for a Ghanaian school — e.g. '
        '"free, from the school compound", "GHS 2 at Makola market", "cut from manila card".'
    )
    data = _generate('materials', instructions, schema, plan, context, snippets)
    if isinstance(data, list) and data:
        return data
    return _fallback_materials(plan)


def generate_local_vocab(plan: dict, context: str, snippets: list[str]) -> list[dict]:
    schema = '[{"term": "English term", "twi": "...", "ewe": "...", "ga": "..."}, ...]'
    instructions = (
        'Produce 5-8 key English vocabulary words from this lesson translated to Twi, Ewe and Ga. '
        'For technical terms with no established local translation, provide the closest cultural '
        'equivalent or note "use English term".'
    )
    data = _generate('local_vocab', instructions, schema, plan, context, snippets, )
    if isinstance(data, list) and data:
        return data
    return _fallback_local_vocab(plan)


def generate_teacher_script(plan: dict, context: str, snippets: list[str]) -> dict:
    schema = ('{"intro": ["sentence 1", "sentence 2", ...], '
              '"main": [...], "closure": [...]}  (3-4 sentences per phase)')
    instructions = (
        'Produce 3-4 sample sentences per lesson phase (intro, main, closure) that a teacher '
        'can read aloud verbatim. Use clear, warm, encouraging English suitable for a Ghanaian '
        'classroom. Include one question per phase to engage learners.'
    )
    data = _generate('script', instructions, schema, plan, context, snippets)
    if isinstance(data, dict) and any(data.get(k) for k in ('intro', 'main', 'closure')):
        return data
    return _fallback_teacher_script(plan)


# ─────────────────────────── Orchestrator ────────────────────────────────

def generate_all(plan: dict, snippets: list[str] | None = None) -> dict[str, Any]:
    """Generate every material type for one lesson plan. Returns a dict of fields."""
    snippets = snippets or []
    context = _retrieve_context(
        subject=plan.get('subject', ''),
        strand=plan.get('strand', ''),
        sub_strand=plan.get('sub_strand', ''),
        indicator=plan.get('indicator', ''),
        level=plan.get('level', '') or plan.get('class_name', ''),
    )
    return {
        'slides':         generate_slides(plan, context, snippets),
        'worksheet':      generate_worksheet(plan, context, snippets),
        'homework':       generate_homework(plan, context, snippets),
        'rubric':         generate_rubric(plan, context, snippets),
        'materials_list': generate_materials(plan, context, snippets),
        'local_vocab':    generate_local_vocab(plan, context, snippets),
        'teacher_script': generate_teacher_script(plan, context, snippets),
    }


GENERATOR_BY_KIND = {
    'slides':         generate_slides,
    'worksheet':      generate_worksheet,
    'homework':       generate_homework,
    'rubric':         generate_rubric,
    'materials_list': generate_materials,
    'local_vocab':    generate_local_vocab,
    'teacher_script': generate_teacher_script,
}


def regenerate_one(kind: str, plan: dict, snippets: list[str] | None = None) -> Any:
    """Re-run one material generator for an existing plan."""
    snippets = snippets or []
    context = _retrieve_context(
        subject=plan.get('subject', ''),
        strand=plan.get('strand', ''),
        sub_strand=plan.get('sub_strand', ''),
        indicator=plan.get('indicator', ''),
        level=plan.get('level', '') or plan.get('class_name', ''),
    )
    fn = GENERATOR_BY_KIND.get(kind)
    if not fn:
        raise ValueError(f'Unknown material kind: {kind}')
    return fn(plan, context, snippets)
