"""Sentence-transformers embedder, cached as a module-level singleton.

We default to `all-MiniLM-L6-v2` — 384-dim, 80 MB on disk, ~500 MB RAM when
loaded. It's small enough to run comfortably alongside Django on a 4 GB VPS
and strong enough for short educational passages. Swap the model via
SIONAI_EMBED_MODEL env var; if you do, change EMBED_DIM in models.py and
re-embed every chunk.

First call pays the ~3 s cold-start to download and load the model; every
subsequent call takes ~20 ms per short passage on a 2-core VPS.
"""
from __future__ import annotations

import logging
import os
import threading
from typing import Iterable

log = logging.getLogger(__name__)

_LOCK = threading.Lock()
_MODEL = None


def _model_name() -> str:
    return (os.environ.get('SIONAI_EMBED_MODEL') or 'sentence-transformers/all-MiniLM-L6-v2').strip()


def get_model():
    """Return the loaded SentenceTransformer, downloading on first use."""
    global _MODEL
    if _MODEL is not None:
        return _MODEL
    with _LOCK:
        if _MODEL is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as e:
                raise RuntimeError(
                    'sentence-transformers is not installed. '
                    "Run:  pip install 'sentence-transformers>=3.0'"
                ) from e
            name = _model_name()
            log.info('sionai: loading embedding model %s (first call takes ~3s)', name)
            _MODEL = SentenceTransformer(name)
    return _MODEL


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed a list of texts, returning a list of float vectors."""
    if not texts:
        return []
    m = get_model()
    vecs = m.encode(
        texts, batch_size=32, show_progress_bar=False,
        convert_to_numpy=True, normalize_embeddings=True,
    )
    return [v.tolist() for v in vecs]


def embed_text(text: str) -> list[float]:
    """Embed a single text."""
    return embed_texts([text])[0] if text else []


def chunk_text(text: str, max_chars: int = 1600, overlap: int = 160) -> Iterable[str]:
    """Split a long document into overlapping chunks of ~400 tokens each.

    400 tokens ≈ 1600 characters for English educational prose. Overlap of 160
    chars preserves context across chunk boundaries so a sentence split in the
    middle still retrieves cleanly.
    """
    text = (text or '').strip()
    if not text:
        return
    i = 0
    n = len(text)
    while i < n:
        end = min(i + max_chars, n)
        # Prefer to break on paragraph then sentence then word for cleaner chunks
        if end < n:
            for sep in ('\n\n', '. ', ' '):
                cut = text.rfind(sep, i + max_chars // 2, end)
                if cut > i:
                    end = cut + len(sep)
                    break
        yield text[i:end].strip()
        if end >= n:
            return
        i = max(i + max_chars - overlap, end - overlap)
