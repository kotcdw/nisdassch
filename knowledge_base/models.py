"""SIONAI's own brain — a pgvector store of curated educational content.

Three levels of hierarchy:

    Source      → a curated upstream (NaCCa, GES, OpenStax, Wikipedia…)
    Document    → one indexed page/PDF/article from a Source
    Chunk       → ~400-token slice of a Document with a 384-dim embedding

Retrieval:  embed the user question → pgvector k-NN search over Chunk.embedding
            → top 5 chunks returned, grouped by Document, passed to the LLM.
"""
from __future__ import annotations

from django.db import models


# Embedding dimension matches sentence-transformers/all-MiniLM-L6-v2 (384).
# If you later swap to a larger model, change EMBED_DIM and re-embed everything.
EMBED_DIM = 384


class Source(models.Model):
    """A curated upstream — e.g. 'NaCCa Curriculum', 'OpenStax', 'Wikipedia'."""

    name       = models.CharField(max_length=140, unique=True)
    slug       = models.SlugField(max_length=80, unique=True)
    home_url   = models.URLField(blank=True)
    description = models.TextField(blank=True)
    # Source quality — used to re-rank chunks in retrieval. 100 = highest.
    weight     = models.PositiveSmallIntegerField(default=50)
    # Who can read content from this source: everyone | staff_only | teachers_only
    audience   = models.CharField(
        max_length=20, default='everyone',
        choices=[('everyone', 'Everyone'), ('staff_only', 'Staff only'),
                 ('teachers_only', 'Teachers only')],
    )
    is_active  = models.BooleanField(default=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-weight', 'name']

    def __str__(self):
        return self.name


class Document(models.Model):
    """One article / PDF / chapter from a Source."""

    source     = models.ForeignKey(Source, on_delete=models.CASCADE, related_name='documents')
    title      = models.CharField(max_length=300)
    url        = models.URLField(max_length=1000)
    # Optional faceting so SIONAI can filter 'JHS Science' queries fast
    level      = models.CharField(max_length=20, blank=True)
    subject    = models.CharField(max_length=80, blank=True)
    language   = models.CharField(max_length=10, default='en')
    license    = models.CharField(max_length=80, blank=True)
    # SHA-256 of the fetched content — lets us detect upstream edits cheaply
    content_hash = models.CharField(max_length=64, blank=True, db_index=True)
    fetched_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=['level', 'subject']),
            models.Index(fields=['source', 'content_hash']),
        ]
        constraints = [
            models.UniqueConstraint(fields=['source', 'url'], name='kb_doc_source_url_uniq'),
        ]

    def __str__(self):
        return self.title[:80]


class Chunk(models.Model):
    """A ~400-token slice of a Document with a sentence-transformer embedding."""

    document  = models.ForeignKey(Document, on_delete=models.CASCADE, related_name='chunks')
    ordinal   = models.PositiveIntegerField()   # position within the document
    text      = models.TextField()
    token_count = models.PositiveIntegerField(default=0)
    # The embedding column is added by migration 0001 as pgvector(384).
    # Django doesn't ship a native VectorField; we expose it via raw SQL in
    # retrieval.search_chunks() rather than through the ORM.

    class Meta:
        ordering = ['document', 'ordinal']
        indexes = [models.Index(fields=['document', 'ordinal'])]
        constraints = [
            models.UniqueConstraint(fields=['document', 'ordinal'], name='kb_chunk_doc_ord_uniq'),
        ]

    def __str__(self):
        return f'{self.document.title[:40]} #{self.ordinal}'
