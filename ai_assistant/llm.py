"""
Provider abstraction for the SIONAI assistant.

One public function: `chat(messages, model=None, tools=None, stream=False, temperature=None)`.
Adapters for OpenAI-compatible APIs (OpenAI, LibreChat, LocalAI, Ollama's OpenAI endpoint),
Anthropic (Claude), and Google Gemini. Driven by Django settings or env vars.

Returns either a dict `{'content': str, 'tool_calls': [...], 'raw': {...}}` for non-streaming,
or an iterator yielding `{'delta': str}` / `{'tool_calls': [...]}` / `{'done': True, 'content': str}`
for streaming.

When no provider is configured, every call raises `LLMUnavailable`; callers fall back to the
deterministic templates in knowledge.py.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Iterator

import requests
from django.conf import settings


class LLMUnavailable(Exception):
    """No provider configured, or the provider rejected the request."""


@dataclass
class LLMConfig:
    provider: str          # 'openai' | 'anthropic' | 'gemini'
    model: str
    api_key: str
    base_url: str          # for openai-compatible gateways (LibreChat, LocalAI, Ollama)
    max_tokens: int = 2000
    temperature: float = 0.6
    timeout: int = 60


def _env(key, default=''):
    return (getattr(settings, key, None) or os.environ.get(key, default) or '').strip()


def load_config() -> LLMConfig | None:
    provider = _env('AI_PROVIDER') or _env('AI_ASSISTANT_PROVIDER')
    if not provider:
        return None
    provider = provider.lower()
    api_key = _env('AI_API_KEY') or _env('AI_ASSISTANT_API_KEY')
    if not api_key:
        return None
    model = _env('AI_MODEL') or _env('AI_ASSISTANT_MODEL') or {
        'openai': 'gpt-4o-mini',
        'anthropic': 'claude-3-5-sonnet-latest',
        'gemini': 'gemini-1.5-pro',
    }.get(provider, 'gpt-4o-mini')
    base = _env('AI_BASE_URL') or _env('AI_ASSISTANT_BASE_URL') or {
        'openai': 'https://api.openai.com/v1',
        'anthropic': 'https://api.anthropic.com/v1',
        'gemini': 'https://generativelanguage.googleapis.com/v1beta',
    }.get(provider, '')
    try:
        max_tokens = int(_env('AI_MAX_TOKENS') or '2000')
    except ValueError:
        max_tokens = 2000
    try:
        temperature = float(_env('AI_TEMPERATURE') or '0.6')
    except ValueError:
        temperature = 0.6
    return LLMConfig(provider=provider, model=model, api_key=api_key, base_url=base,
                     max_tokens=max_tokens, temperature=temperature)


def is_available() -> bool:
    return load_config() is not None


# ────────────────────────────────────────────────────────────────────
# OpenAI-compatible (works with LibreChat, LocalAI, Ollama, Together, Groq)
# ────────────────────────────────────────────────────────────────────

def _openai_chat(cfg: LLMConfig, messages, tools, stream, temperature):
    body = {
        'model': cfg.model,
        'messages': messages,
        'temperature': temperature if temperature is not None else cfg.temperature,
        'max_tokens': cfg.max_tokens,
    }
    if tools:
        body['tools'] = [{'type': 'function', 'function': t} for t in tools]
        body['tool_choice'] = 'auto'
    if stream:
        body['stream'] = True

    headers = {
        'Authorization': f'Bearer {cfg.api_key}',
        'Content-Type': 'application/json',
    }
    url = cfg.base_url.rstrip('/') + '/chat/completions'
    try:
        r = requests.post(url, json=body, headers=headers, timeout=cfg.timeout, stream=stream)
        r.raise_for_status()
    except requests.RequestException as e:
        raise LLMUnavailable(f'{cfg.provider} request failed: {e}')

    if not stream:
        data = r.json()
        choice = data['choices'][0]['message']
        return {
            'content': choice.get('content') or '',
            'tool_calls': choice.get('tool_calls') or [],
            'raw': data,
        }
    return _openai_stream(r)


def _openai_stream(r) -> Iterator[dict]:
    content = []
    tool_calls_acc: dict[int, dict] = {}
    for line in r.iter_lines(decode_unicode=True):
        if not line or not line.startswith('data:'):
            continue
        payload = line[5:].strip()
        if payload == '[DONE]':
            break
        try:
            chunk = json.loads(payload)
        except json.JSONDecodeError:
            continue
        delta = chunk['choices'][0].get('delta', {})
        if 'content' in delta and delta['content']:
            content.append(delta['content'])
            yield {'delta': delta['content']}
        if 'tool_calls' in delta:
            for tc in delta['tool_calls']:
                idx = tc.get('index', 0)
                slot = tool_calls_acc.setdefault(idx, {'id': '', 'name': '', 'arguments': ''})
                if tc.get('id'):
                    slot['id'] = tc['id']
                fn = tc.get('function', {})
                if fn.get('name'):
                    slot['name'] = fn['name']
                if fn.get('arguments'):
                    slot['arguments'] += fn['arguments']
    if tool_calls_acc:
        yield {'tool_calls': list(tool_calls_acc.values())}
    yield {'done': True, 'content': ''.join(content)}


# ────────────────────────────────────────────────────────────────────
# Anthropic (Claude) — the house model; also gives the best long-form quality
# ────────────────────────────────────────────────────────────────────

def _anthropic_chat(cfg: LLMConfig, messages, tools, stream, temperature):
    sys_parts = [m['content'] for m in messages if m['role'] == 'system']
    msg_parts = [{'role': ('user' if m['role'] == 'user' else 'assistant'),
                  'content': m['content']} for m in messages if m['role'] in ('user', 'assistant')]
    body = {
        'model': cfg.model,
        'max_tokens': cfg.max_tokens,
        'messages': msg_parts,
        'temperature': temperature if temperature is not None else cfg.temperature,
    }
    if sys_parts:
        body['system'] = '\n\n'.join(sys_parts)
    if tools:
        body['tools'] = [{'name': t['name'], 'description': t.get('description', ''),
                          'input_schema': t.get('parameters', {'type': 'object', 'properties': {}})}
                         for t in tools]
    headers = {
        'x-api-key': cfg.api_key,
        'anthropic-version': '2023-06-01',
        'Content-Type': 'application/json',
    }
    url = cfg.base_url.rstrip('/') + '/messages'

    if stream:
        body['stream'] = True
        try:
            r = requests.post(url, json=body, headers=headers, timeout=cfg.timeout, stream=True)
            r.raise_for_status()
        except requests.RequestException as e:
            raise LLMUnavailable(f'anthropic request failed: {e}')
        return _anthropic_stream(r)

    try:
        r = requests.post(url, json=body, headers=headers, timeout=cfg.timeout)
        r.raise_for_status()
    except requests.RequestException as e:
        raise LLMUnavailable(f'anthropic request failed: {e}')
    data = r.json()
    content_parts, tool_calls = [], []
    for block in data.get('content', []):
        if block.get('type') == 'text':
            content_parts.append(block.get('text', ''))
        elif block.get('type') == 'tool_use':
            tool_calls.append({'id': block.get('id'), 'name': block.get('name'),
                               'arguments': json.dumps(block.get('input', {}))})
    return {'content': ''.join(content_parts), 'tool_calls': tool_calls, 'raw': data}


def _anthropic_stream(r) -> Iterator[dict]:
    content = []
    tool_calls: list[dict] = []
    current_tool = None
    for line in r.iter_lines(decode_unicode=True):
        if not line or not line.startswith('data:'):
            continue
        payload = line[5:].strip()
        if not payload or payload == '[DONE]':
            continue
        try:
            evt = json.loads(payload)
        except json.JSONDecodeError:
            continue
        t = evt.get('type', '')
        if t == 'content_block_start' and evt.get('content_block', {}).get('type') == 'tool_use':
            current_tool = {'id': evt['content_block'].get('id'),
                            'name': evt['content_block'].get('name'), 'arguments': ''}
        elif t == 'content_block_delta':
            d = evt.get('delta', {})
            if d.get('type') == 'text_delta':
                content.append(d.get('text', ''))
                yield {'delta': d.get('text', '')}
            elif d.get('type') == 'input_json_delta' and current_tool is not None:
                current_tool['arguments'] += d.get('partial_json', '')
        elif t == 'content_block_stop' and current_tool is not None:
            tool_calls.append(current_tool); current_tool = None
    if tool_calls:
        yield {'tool_calls': tool_calls}
    yield {'done': True, 'content': ''.join(content)}


# ────────────────────────────────────────────────────────────────────
# Google Gemini (non-streaming is enough for us; stream fallback)
# ────────────────────────────────────────────────────────────────────

def _gemini_chat(cfg: LLMConfig, messages, tools, stream, temperature):
    contents = []
    sys_parts = []
    for m in messages:
        if m['role'] == 'system':
            sys_parts.append(m['content'])
        else:
            contents.append({'role': 'user' if m['role'] == 'user' else 'model',
                             'parts': [{'text': m['content']}]})
    body = {
        'contents': contents,
        'generationConfig': {
            'temperature': temperature if temperature is not None else cfg.temperature,
            'maxOutputTokens': cfg.max_tokens,
        },
    }
    if sys_parts:
        body['systemInstruction'] = {'parts': [{'text': '\n\n'.join(sys_parts)}]}
    if tools:
        body['tools'] = [{'functionDeclarations': tools}]
    url = f"{cfg.base_url.rstrip('/')}/models/{cfg.model}:generateContent?key={cfg.api_key}"
    try:
        r = requests.post(url, json=body, headers={'Content-Type': 'application/json'}, timeout=cfg.timeout)
        r.raise_for_status()
    except requests.RequestException as e:
        raise LLMUnavailable(f'gemini request failed: {e}')
    data = r.json()
    cand = (data.get('candidates') or [{}])[0]
    parts = cand.get('content', {}).get('parts', [])
    text = ''.join(p.get('text', '') for p in parts if 'text' in p)
    tool_calls = []
    for p in parts:
        if 'functionCall' in p:
            fc = p['functionCall']
            tool_calls.append({'id': fc.get('name', 'fn') + '_1', 'name': fc.get('name'),
                               'arguments': json.dumps(fc.get('args', {}))})
    result = {'content': text, 'tool_calls': tool_calls, 'raw': data}
    if stream:
        # Fake stream: yield the whole text as one delta
        def _one():
            if text:
                yield {'delta': text}
            if tool_calls:
                yield {'tool_calls': tool_calls}
            yield {'done': True, 'content': text}
        return _one()
    return result


# ────────────────────────────────────────────────────────────────────
# Public entrypoint
# ────────────────────────────────────────────────────────────────────

def chat(messages, *, model=None, tools=None, stream=False, temperature=None):
    cfg = load_config()
    if cfg is None:
        raise LLMUnavailable('No AI provider configured. Set AI_PROVIDER + AI_API_KEY (+ optionally AI_MODEL, AI_BASE_URL).')
    if model:
        cfg = LLMConfig(**{**cfg.__dict__, 'model': model})
    if cfg.provider in ('openai', 'librechat', 'localai', 'ollama'):
        return _openai_chat(cfg, messages, tools, stream, temperature)
    if cfg.provider == 'anthropic':
        return _anthropic_chat(cfg, messages, tools, stream, temperature)
    if cfg.provider == 'gemini':
        return _gemini_chat(cfg, messages, tools, stream, temperature)
    raise LLMUnavailable(f'Unknown provider: {cfg.provider}')
