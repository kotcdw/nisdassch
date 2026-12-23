"""Free-tier LLM router with automatic failover and daily usage caps.

SIONAI ships with the following free-tier providers out of the box:

| Provider | Model            | Free tier         | Why we use it |
|----------|------------------|-------------------|---------------|
| Groq     | llama-3.3-70b    | 30 req/min       | Fast, strong   |
| Google   | gemini-2.0-flash | 15 rpm, 1M tok/d | Multimodal     |
| Mistral  | mistral-small    | 1 req/sec        | Backup         |
| Ollama   | phi3:mini (3.8B) | unlimited local  | Last-resort    |

Each provider is configured by one AI_ROTATION_PROVIDERS line in .env:

    AI_ROTATION_PROVIDERS=groq,gemini,mistral,ollama

and a matching `AI_<PROVIDER>_API_KEY` + optional `AI_<PROVIDER>_MODEL`.
Ollama needs no API key but does need AI_OLLAMA_BASE_URL (default http://localhost:11434/v1).

The router takes a question, picks the first available provider, and silently
falls back to the next one on error OR when the daily cap is reached. Usage
counters live in Redis so they survive restarts and respect the real free-tier
limits. When every provider is exhausted it raises LLMUnavailable so callers
fall back to the deterministic SUBJECT_TEMPLATES.
"""
from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass
from datetime import date
from typing import Iterator

from django.conf import settings
from django.core.cache import cache

from .llm import LLMConfig, LLMUnavailable, _openai_chat, _anthropic_chat, _gemini_chat

log = logging.getLogger(__name__)

# Free-tier defaults — the values a new install gets without any env setup.
# Each dict value is (openai-compatible base URL, default model, daily request cap).
# None cap means "whatever the provider itself enforces at runtime".
PROVIDER_DEFAULTS = {
    'groq': {
        'base_url': 'https://api.groq.com/openai/v1',
        'model':    'llama-3.3-70b-versatile',
        'rpm':      30,           # Groq free tier: 30 req/min
        'daily':    14400,        # 30 rpm × 60 × 8 school hours — generous
        'adapter':  'openai',     # uses the OpenAI-compatible adapter
    },
    'gemini': {
        'base_url': 'https://generativelanguage.googleapis.com/v1beta',
        'model':    'gemini-2.0-flash',
        'rpm':      15,
        'daily':    1500,         # Google docs: 1,500 req/day on Gemini 2.0 Flash free
        'adapter':  'gemini',
    },
    'mistral': {
        'base_url': 'https://api.mistral.ai/v1',
        'model':    'mistral-small-latest',
        'rpm':      60,
        'daily':    1000,
        'adapter':  'openai',
    },
    'together': {
        'base_url': 'https://api.together.xyz/v1',
        'model':    'meta-llama/Llama-3-8b-chat-hf',
        'rpm':      60,
        'daily':    1000,
        'adapter':  'openai',
    },
    'huggingface': {
        'base_url': 'https://api-inference.huggingface.co/v1',
        'model':    'meta-llama/Llama-3.2-3B-Instruct',
        'rpm':      30,
        'daily':    1000,
        'adapter':  'openai',
    },
    'ollama': {
        'base_url': 'http://localhost:11434/v1',
        'model':    'phi3:mini',
        'rpm':      None,         # no network cap, limited by CPU
        'daily':    None,
        'adapter':  'openai',
    },
    'openai': {
        'base_url': 'https://api.openai.com/v1',
        'model':    'gpt-4o-mini',
        'rpm':      None,
        'daily':    None,
        'adapter':  'openai',
    },
    'anthropic': {
        'base_url': 'https://api.anthropic.com/v1',
        'model':    'claude-3-5-sonnet-latest',
        'rpm':      None,
        'daily':    None,
        'adapter':  'anthropic',
    },
}


def _env(key: str, default: str = '') -> str:
    return (getattr(settings, key, None) or os.environ.get(key, default) or '').strip()


@dataclass
class ProviderStatus:
    name: str
    model: str
    available: bool
    reason: str
    today_calls: int
    daily_cap: int | None


def rotation_list() -> list[str]:
    """Which providers to try, in order."""
    raw = _env('AI_ROTATION_PROVIDERS', 'groq,gemini,mistral,ollama')
    out = []
    for name in raw.split(','):
        name = name.strip().lower()
        if name and name in PROVIDER_DEFAULTS:
            out.append(name)
    return out


def _key_for_provider(name: str) -> str:
    return _env(f'AI_{name.upper()}_API_KEY')


def _model_for_provider(name: str) -> str:
    override = _env(f'AI_{name.upper()}_MODEL')
    return override or PROVIDER_DEFAULTS[name]['model']


def _base_for_provider(name: str) -> str:
    override = _env(f'AI_{name.upper()}_BASE_URL')
    return override or PROVIDER_DEFAULTS[name]['base_url']


def _usage_key(name: str) -> str:
    return f'sionai:llm_usage:{name}:{date.today().isoformat()}'


def _increment_usage(name: str) -> int:
    key = _usage_key(name)
    try:
        current = cache.get(key) or 0
        cache.set(key, current + 1, 60 * 60 * 25)   # 25h TTL to guarantee day rollover
        return current + 1
    except Exception:
        return 0


def _today_usage(name: str) -> int:
    try:
        return int(cache.get(_usage_key(name)) or 0)
    except Exception:
        return 0


def _build_config(name: str) -> LLMConfig | None:
    defaults = PROVIDER_DEFAULTS[name]
    api_key = _key_for_provider(name)
    # Ollama + anything with an empty configured key is OK; the OpenAI adapter
    # just sends 'Bearer ' in that case and local-only providers accept it.
    if not api_key and name != 'ollama':
        return None
    return LLMConfig(
        provider=defaults['adapter'],
        model=_model_for_provider(name),
        api_key=api_key or 'ollama-local',
        base_url=_base_for_provider(name),
        max_tokens=int(_env('AI_MAX_TOKENS') or '2000'),
        temperature=float(_env('AI_TEMPERATURE') or '0.6'),
    )


def status() -> list[ProviderStatus]:
    """Snapshot of every provider — for a /ai/llm-status/ debug page."""
    out = []
    for name in rotation_list():
        cfg = _build_config(name)
        cap = PROVIDER_DEFAULTS[name]['daily']
        used = _today_usage(name)
        if cfg is None:
            out.append(ProviderStatus(name, '', False, 'no API key configured', used, cap))
        elif cap is not None and used >= cap:
            out.append(ProviderStatus(name, cfg.model, False, f'daily cap reached ({cap})', used, cap))
        else:
            out.append(ProviderStatus(name, cfg.model, True, 'ready', used, cap))
    return out


def _dispatch(cfg: LLMConfig, messages, tools, stream, temperature):
    """Call the right adapter based on config.provider."""
    if cfg.provider == 'anthropic':
        return _anthropic_chat(cfg, messages, tools, stream, temperature)
    if cfg.provider == 'gemini':
        return _gemini_chat(cfg, messages, tools, stream, temperature)
    return _openai_chat(cfg, messages, tools, stream, temperature)


def chat(messages, *, tools=None, stream=False, temperature=None) -> dict | Iterator[dict]:
    """Try each provider in the rotation until one succeeds.

    Returns the same shape that llm.chat() returns — a dict for non-stream,
    an iterator for stream mode. Raises LLMUnavailable if every provider is
    exhausted or rejected the request.
    """
    errors = []
    for name in rotation_list():
        cap = PROVIDER_DEFAULTS[name]['daily']
        used = _today_usage(name)
        if cap is not None and used >= cap:
            errors.append(f'{name}: daily cap ({cap}) reached')
            continue
        cfg = _build_config(name)
        if cfg is None:
            errors.append(f'{name}: no API key')
            continue
        try:
            t0 = time.time()
            result = _dispatch(cfg, messages, tools, stream, temperature)
            elapsed = int((time.time() - t0) * 1000)
            log.info('sionai: %s/%s answered in %dms', name, cfg.model, elapsed)
            _increment_usage(name)
            # Stamp the provider onto the result so the caller can show it
            if isinstance(result, dict):
                result.setdefault('_meta', {})['provider'] = name
                result['_meta']['model'] = cfg.model
            return result
        except LLMUnavailable as e:
            log.warning('sionai: %s failed, trying next: %s', name, e)
            errors.append(f'{name}: {e}')
            continue
        except Exception as e:
            log.exception('sionai: %s crashed: %s', name, e)
            errors.append(f'{name}: {e}')
            continue
    raise LLMUnavailable(
        'All free-tier providers exhausted or unavailable. '
        'Details: ' + '; '.join(errors[:4])
    )


def is_rotation_available() -> bool:
    """True if at least one provider in the rotation is ready."""
    return any(p.available for p in status())
