"""Ingest arbitrary text into the pgvector brain.

Usage from code:

    from knowledge_base.ingest import upsert_document
    upsert_document(
        source_slug='nacca',
        title='JHS Mathematics Curriculum',
        url='https://nacca.gov.gh/.../maths.pdf',
        level='JHS', subject='Mathematics', language='en',
        text='…full extracted text…',
        license='Public domain (gov)',
    )

Idempotent — the content hash is checked before re-embedding.
"""
from __future__ import annotations

import hashlib
import logging
from typing import Any

from django.db import connection, transaction
from django.utils import timezone

from .embedder import chunk_text, embed_texts
from .models import Chunk, Document, Source

log = logging.getLogger(__name__)


def _hash(text: str) -> str:
    return hashlib.sha256((text or '').encode('utf-8')).hexdigest()


def get_or_create_source(slug: str, name: str, **extra) -> Source:
    src, _ = Source.objects.get_or_create(
        slug=slug, defaults={'name': name, **extra},
    )
    return src


@transaction.atomic
def upsert_document(*, source_slug: str, title: str, url: str, text: str,
                    level: str = '', subject: str = '', language: str = 'en',
                    license: str = '', source_name: str = '') -> dict[str, Any]:
    """Create or refresh a Document + its chunks. Re-embeds only on content change."""
    src = Source.objects.filter(slug=source_slug).first()
    if not src:
        src = get_or_create_source(source_slug, source_name or source_slug.title())

    content_hash = _hash(text)

    doc, created = Document.objects.get_or_create(
        source=src, url=url,
        defaults={
            'title': title, 'level': level, 'subject': subject,
            'language': language, 'license': license,
            'content_hash': content_hash,
        },
    )

    if not created and doc.content_hash == content_hash:
        log.debug('kb: document unchanged — skipping re-embed: %s', title[:60])
        return {'status': 'unchanged', 'document_id': doc.id, 'chunks': doc.chunks.count()}

    if not created:
        # Content changed — wipe old chunks and re-embed.
        doc.title = title or doc.title
        doc.level = level or doc.level
        doc.subject = subject or doc.subject
        doc.language = language or doc.language
        doc.license = license or doc.license
        doc.content_hash = content_hash
        doc.save()
        doc.chunks.all().delete()

    pieces = list(chunk_text(text))
    if not pieces:
        return {'status': 'empty', 'document_id': doc.id, 'chunks': 0}

    vectors = embed_texts(pieces)

    # Bulk-insert chunks via raw SQL so we can write the pgvector literal cleanly.
    with connection.cursor() as cur:
        for i, (piece, vec) in enumerate(zip(pieces, vectors)):
            vec_literal = '[' + ','.join(f'{x:.6f}' for x in vec) + ']'
            cur.execute(
                "INSERT INTO knowledge_base_chunk "
                "(document_id, ordinal, text, token_count, embedding) "
                "VALUES (%s, %s, %s, %s, %s::vector);",
                [doc.id, i, piece, max(1, len(piece.split())), vec_literal],
            )

    src.last_synced_at = timezone.now()
    src.save(update_fields=['last_synced_at'])

    return {
        'status': 'created' if created else 'updated',
        'document_id': doc.id,
        'chunks': len(pieces),
    }
