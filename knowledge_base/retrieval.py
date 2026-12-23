"""Vector search + answer composition for SIONAI.

search_chunks(query, k=5) runs the embedding → pgvector k-NN → re-rank-by-source-weight
pipeline. answer_with_rag(question) wraps search_chunks + the LLM rotation to produce
a cited answer.
"""
from __future__ import annotations

import logging
from typing import Any

from django.db import connection

from .embedder import embed_text

log = logging.getLogger(__name__)


# A floor on cosine similarity — anything below this is "noise" and we drop it
# rather than feed the LLM something that isn't actually about the question.
RELEVANCE_FLOOR = 0.25


def search_chunks(query: str, k: int = 5, audience: str = 'everyone',
                  level: str = '', subject: str = '') -> list[dict[str, Any]]:
    """Return top-K relevant chunks for a question, each with its source metadata."""
    query = (query or '').strip()
    if not query:
        return []
    vec = embed_text(query)
    if not vec:
        return []

    # pgvector cosine distance: 1 - (a <-> b). We score by  weight / 100 - distance
    # so a high-weight source beats a slightly-closer low-weight one.
    audience_filter = "s.audience = 'everyone'"
    if audience == 'staff_only':
        audience_filter = "s.audience IN ('everyone', 'staff_only')"
    elif audience == 'teachers_only':
        audience_filter = "s.audience IN ('everyone', 'staff_only', 'teachers_only')"

    extra_where, extra_params = '', []
    if level:
        extra_where += " AND (d.level = '' OR d.level = %s)"
        extra_params.append(level)
    if subject:
        extra_where += " AND (d.subject = '' OR LOWER(d.subject) = LOWER(%s))"
        extra_params.append(subject)

    vec_literal = '[' + ','.join(f'{x:.6f}' for x in vec) + ']'

    sql = f"""
        SELECT c.id, c.text, c.ordinal, c.token_count,
               d.id   AS doc_id, d.title AS doc_title, d.url AS doc_url,
               d.level AS doc_level, d.subject AS doc_subject, d.license,
               s.name AS source_name, s.slug AS source_slug, s.weight,
               1 - (c.embedding <=> %s::vector) AS similarity
        FROM knowledge_base_chunk c
        JOIN knowledge_base_document d ON c.document_id = d.id
        JOIN knowledge_base_source   s ON d.source_id   = s.id
        WHERE s.is_active = TRUE
          AND {audience_filter}
          AND c.embedding IS NOT NULL
          {extra_where}
        ORDER BY c.embedding <=> %s::vector
        LIMIT %s;
    """
    params = [vec_literal, *extra_params, vec_literal, k * 3]
    with connection.cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()
        cols = [col[0] for col in cur.description]

    out = []
    for row in rows:
        r = dict(zip(cols, row))
        sim = float(r['similarity'])
        if sim < RELEVANCE_FLOOR:
            continue
        r['score'] = sim + (r['weight'] / 100.0 - 0.5) * 0.1
        out.append(r)
    out.sort(key=lambda r: -r['score'])
    return out[:k]


def build_context(chunks: list[dict[str, Any]], max_chars: int = 6000) -> str:
    """Compose the retrieved chunks into one LLM-friendly prompt context."""
    lines, total = [], 0
    for i, c in enumerate(chunks, start=1):
        header = f'[{i}] {c["source_name"]} — {c["doc_title"]}'
        body = c['text']
        block = f'{header}\n{body}\n'
        if total + len(block) > max_chars:
            break
        lines.append(block)
        total += len(block)
    return '\n'.join(lines).strip()


def answer_with_rag(question: str, *, audience: str = 'everyone',
                    level: str = '', subject: str = '',
                    temperature: float = 0.4) -> dict[str, Any]:
    """Retrieve relevant chunks, call the LLM rotation and return a cited answer.

    Returns:
        {
            'answer':    str,
            'citations': [{'n': 1, 'source': 'NaCCa', 'title': '…', 'url': '…'}],
            'chunks':    [full chunk dicts for debugging],
            'provider':  'groq' | 'gemini' | …,
            'rag_only':  False,
        }
    """
    chunks = search_chunks(question, k=5, audience=audience, level=level, subject=subject)
    if not chunks:
        # No local knowledge — let the caller decide whether to ask the LLM anyway.
        return {
            'answer': '',
            'citations': [],
            'chunks': [],
            'provider': None,
            'rag_only': False,
            'detail': 'no relevant chunks found in SIONAI brain',
        }

    context = build_context(chunks)
    system = (
        "You are SIONAI, a study bot for students and teachers in Ghana. "
        "Answer the question using ONLY the facts in the CONTEXT below. "
        "If the context does not cover the question, say so plainly. "
        "Cite sources with [1], [2] etc. matching the context numbers. "
        "Use clear, concise sentences suited to a Ghanaian school audience."
    )
    user = f'CONTEXT\n{context}\n\nQUESTION\n{question}'

    try:
        from ai_assistant import llm_rotation
        result = llm_rotation.chat(
            [{'role': 'system', 'content': system},
             {'role': 'user',   'content': user}],
            temperature=temperature,
        )
        answer = (result.get('content') or '').strip() if isinstance(result, dict) else str(result)
        provider = (result.get('_meta') or {}).get('provider') if isinstance(result, dict) else None
    except Exception as e:
        log.warning('sionai RAG LLM call failed: %s', e)
        # Degrade gracefully: return the top chunk directly as an answer.
        answer = f"Based on the sources I have:\n\n{chunks[0]['text'][:800]}…"
        provider = None

    citations = [
        {
            'n':      i + 1,
            'source': c['source_name'],
            'title':  c['doc_title'],
            'url':    c['doc_url'],
            'license': c.get('license', ''),
        }
        for i, c in enumerate(chunks)
    ]
    return {
        'answer': answer,
        'citations': citations,
        'chunks': chunks,
        'provider': provider,
        'rag_only': False,
    }
