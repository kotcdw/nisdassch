"""
Lesson-note generation workflow.

build_lesson_plan() runs the multi-step chain with tool use:
  1. Outline  — LLM proposes the shape of the lesson given the GES inputs + tool results.
  2. Expand   — LLM fills every phase with pedagogy that matches the subject's template.
  3. Review   — LLM self-checks the plan against the indicator and the core competencies.
  4. Finalise — The reviewed plan is returned as a structured dict.

Tool calls are resolved in a bounded loop (MAX_TOOL_ROUNDS) so a hung model
cannot drive an infinite chain.
"""
from __future__ import annotations

import json
import re
from typing import Any

from . import llm, tools
from .knowledge import SUBJECT_TEMPLATES, _pick_template


MAX_TOOL_ROUNDS = 4


SYSTEM_PROMPT = """You are SIONAI, an experienced Ghanaian teacher-educator who writes GES-format lesson notes for Naylor International S.D.A School (NISDAS).

Rules:
- Follow the Ghana Education Service (GES) lesson-plan format: RPK, TLMs, Phase 1 (Introduction), Phase 2 (Main / New Learning), Phase 3 (Closure), Assessment.
- Match the pedagogy to the subject: Mathematics uses I Do / We Do / You Do; Science uses Observe → Question → Hypothesis → Investigate → Conclude; English uses communicative pairs + presentation; Social Studies uses Socratic questioning + PEE essay; RME uses narrative + personal application + prayer; Creative Arts uses Explore → Create → Share.
- Reference the content indicator by name in every phase.
- Call tools before writing when you need: the GES strand, the teacher's last lesson on this strand (for the RPK), the class attendance signal, the teacher's saved preferences.
- Write every phase as numbered activities a teacher can read from aloud. Include concrete questions, examples and Ghanaian context (names, places, prices in GHS, local foods, trotro, HomeCell, Osu Castle).
- Core competencies you cite must come from the CP / CI / CC / CG / PL / DL set.
- Output the final plan as JSON matching the schema the user will give you — nothing outside the JSON.
"""


PLAN_SCHEMA_HINT = """{
  "rpk": "Short sentence of what pupils already know and how it connects to today.",
  "tlms": "Concrete teaching/learning materials, one per line.",
  "phase1": "Introduction activities, numbered 1., 2., 3. with time in minutes.",
  "phase2": "Main learning activities, numbered. Include teacher moves and pupil responses.",
  "phase3": "Closure activities: summary, reflection, link to next lesson.",
  "assessment": "How you will know pupils learnt. Include at least one question or task.",
  "remarks": "One short sentence of post-lesson notes the teacher will fill in."
}"""


def _tool_to_openai_msg(tool_call, result):
    return {
        'role': 'tool',
        'tool_call_id': tool_call['id'],
        'name': tool_call['name'],
        'content': json.dumps(result)[:4000],
    }


def _user_inputs_text(inputs: dict) -> str:
    lines = [
        f"Class: {inputs.get('class_name', '')}",
        f"Subject: {inputs.get('subject', '')}",
        f"Strand: {inputs.get('strand', '')}",
        f"Sub-strand: {inputs.get('sub_strand', '')}",
        f"Content indicator: {inputs.get('indicator', '')}",
        f"Week / period: {inputs.get('week', '')} · {inputs.get('period', '')}",
        f"Duration: {inputs.get('duration', '60 min')}",
        f"Core competencies: {', '.join(inputs.get('core_competencies') or [])}",
        f"Teacher's RPK notes: {inputs.get('rpk', '') or '(use tools)'}",
        f"TLMs the teacher listed: {inputs.get('tlms', '') or '(suggest subject-appropriate)'}",
    ]
    return '\n'.join(lines)


def _subject_guide(subject: str) -> str:
    tmpl = _pick_template(subject or '')
    return (f"Subject-specific pedagogy guide for {subject}:\n"
            f"  INTRODUCTION skeleton: {tmpl['intro']}\n"
            f"  MAIN skeleton: {tmpl['main']}\n"
            f"  CLOSURE skeleton: {tmpl['closure']}\n"
            f"  ASSESSMENT skeleton: {tmpl['assess']}\n"
            f"  Suggested TLMs: {tmpl['tlms_default']}\n"
            "Use these as the shape, not the final words — expand into concrete lesson activities.")


def _run_with_tools(messages, user, *, temperature=None):
    """Run the chat + tool-call loop. Returns the final assistant text."""
    for _round in range(MAX_TOOL_ROUNDS):
        result = llm.chat(messages, tools=tools.SCHEMAS, temperature=temperature)
        calls = result.get('tool_calls') or []
        text = (result.get('content') or '').strip()
        if not calls:
            return text
        # Add the assistant message carrying the tool calls, then each tool reply.
        messages.append({'role': 'assistant', 'content': text, 'tool_calls': [
            {'id': c['id'], 'type': 'function',
             'function': {'name': c['name'], 'arguments': c.get('arguments', '{}')}}
            for c in calls
        ]})
        for c in calls:
            res = tools.run_tool(c['name'], user, c.get('arguments', '{}'))
            messages.append(_tool_to_openai_msg(c, res))
    # If the loop fell through, return whatever last text we had.
    return text


def _extract_json(text: str) -> dict:
    """Pull the first {...} JSON object out of a model response."""
    m = re.search(r'\{[\s\S]*\}', text or '')
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        # Try to repair trailing commas
        cleaned = re.sub(r',(\s*[}\]])', r'\1', m.group(0))
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            return {}


def build_lesson_plan(inputs: dict, user, *, temperature=None) -> dict:
    """Multi-step LLM workflow producing a structured GES lesson plan."""
    if not llm.is_available():
        from .knowledge import generate_lesson_plan
        return generate_lesson_plan(**{k: v for k, v in inputs.items() if k in {
            'class_name', 'subject', 'strand', 'sub_strand', 'indicator', 'week', 'period',
            'duration', 'date', 'teacher_name', 'core_competencies', 'rpk', 'tlms', 'activities',
        }})

    base_system = [{'role': 'system', 'content': SYSTEM_PROMPT},
                   {'role': 'system', 'content': _subject_guide(inputs.get('subject', ''))}]

    # ── Step 1: outline ──────────────────────────────────────────
    outline_msgs = base_system + [
        {'role': 'user',
         'content': (f"Teacher inputs:\n{_user_inputs_text(inputs)}\n\n"
                     "Step 1 of 3: sketch the outline. Use the tools to look up the GES strand, the teacher's "
                     "last lesson on this strand (for the RPK), the attendance signal, and teacher preferences. "
                     "Return a short bullet outline (not JSON yet) covering: RPK, suggested TLMs, "
                     "intro approach, main learning approach, closure approach, assessment task. "
                     "Keep it under 250 words.")},
    ]
    outline = _run_with_tools(list(outline_msgs), user, temperature=temperature)

    # ── Step 2: expand into full plan ────────────────────────────
    expand_msgs = base_system + [
        {'role': 'user', 'content': f"Outline you produced:\n{outline}\n\nNow expand into the full GES lesson plan."},
        {'role': 'assistant', 'content': outline},
        {'role': 'user',
         'content': ("Step 2 of 3: write the full plan as JSON. Use this exact shape, every field a non-empty string:\n"
                     f"{PLAN_SCHEMA_HINT}\n"
                     "Keep each phase to activities a teacher can read aloud. Return ONLY the JSON object.")},
    ]
    full_text = _run_with_tools(list(expand_msgs), user, temperature=temperature)
    plan = _extract_json(full_text)

    # ── Step 3: review and refine ────────────────────────────────
    review_msgs = base_system + [
        {'role': 'user',
         'content': (f"Draft plan:\n{json.dumps(plan, ensure_ascii=False, indent=2)}\n\n"
                     "Step 3 of 3: self-review. Check: (a) the indicator is referenced in every phase, "
                     "(b) the core competencies are cited at least once, (c) the assessment actually tests "
                     "the indicator, (d) TLMs are realistic for a Ghanaian school. Fix anything weak. "
                     "Return the FINAL plan as the same JSON shape. ONLY the JSON object.")},
    ]
    reviewed_text = _run_with_tools(list(review_msgs), user, temperature=temperature)
    final_plan = _extract_json(reviewed_text) or plan

    # Compose the output in the same shape knowledge.generate_lesson_plan produces,
    # so the LessonPlan model / print view / UI keep working unchanged.
    return {
        'school': 'Naylor International S.D.A School',
        'date': inputs.get('date', ''),
        'week': inputs.get('week', ''),
        'period': inputs.get('period', ''),
        'duration': inputs.get('duration', '60 min'),
        'class': inputs.get('class_name', ''),
        'subject': inputs.get('subject', ''),
        'strand': inputs.get('strand', ''),
        'sub_strand': inputs.get('sub_strand', ''),
        'indicator': inputs.get('indicator', ''),
        'core_competencies': inputs.get('core_competencies') or ['CP', 'CC'],
        'teacher': inputs.get('teacher_name', ''),
        'rpk': final_plan.get('rpk') or inputs.get('rpk', ''),
        'tlms': final_plan.get('tlms') or inputs.get('tlms', ''),
        'phase1': final_plan.get('phase1', ''),
        'phase2': final_plan.get('phase2', ''),
        'phase3': final_plan.get('phase3', ''),
        'assessment': final_plan.get('assessment', ''),
        'remarks': final_plan.get('remarks', ''),
        '_source': 'llm',
    }


def regenerate_phase(plan: dict, phase: str, instruction: str, user) -> str:
    """Regenerate a single phase of an existing lesson plan without redoing the rest."""
    if not llm.is_available():
        # Fall back: re-render that phase from the subject template
        from .knowledge import _pick_template
        tmpl = _pick_template(plan.get('subject', ''))
        key = {'phase1': 'intro', 'phase2': 'main', 'phase3': 'closure', 'assessment': 'assess'}.get(phase, 'intro')
        return (tmpl[key] or '').format(
            rpk=plan.get('rpk', 'the previous lesson'),
            sub_strand=plan.get('sub_strand') or plan.get('strand') or 'this topic',
            indicator=plan.get('indicator') or 'the day\'s objective',
            tlms=plan.get('tlms') or tmpl['tlms_default'],
        )

    label = {
        'phase1': 'Phase 1 — Introduction', 'phase2': 'Phase 2 — Main learning',
        'phase3': 'Phase 3 — Closure', 'assessment': 'Assessment', 'remarks': 'Remarks',
    }.get(phase, phase)

    msgs = [
        {'role': 'system', 'content': SYSTEM_PROMPT},
        {'role': 'user', 'content': (
            f"Here is a lesson plan in progress:\n\n"
            f"Subject: {plan.get('subject', '')}\n"
            f"Class: {plan.get('class', '')}\n"
            f"Strand: {plan.get('strand', '')}\n"
            f"Sub-strand: {plan.get('sub_strand', '')}\n"
            f"Indicator: {plan.get('indicator', '')}\n"
            f"RPK: {plan.get('rpk', '')}\n"
            f"TLMs: {plan.get('tlms', '')}\n\n"
            f"Current {label} says:\n{plan.get(phase, '')}\n\n"
            f"Teacher's instruction: {instruction or 'Rewrite this section to be stronger.'}\n\n"
            f"Return ONLY the new text for {label}, not the whole plan, not a JSON wrapper."
        )},
    ]
    result = llm.chat(msgs, temperature=0.65)
    return (result.get('content') or '').strip()
