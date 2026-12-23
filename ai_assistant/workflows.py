"""n8n integration — fire preconfigured workflows from SIONAI.

SIONAI treats n8n as a side channel: a user asks "send fee reminders to
all overdue parents" or "create accounts for the new enrolments from
September 1" and SIONAI invokes the matching n8n workflow by its webhook.

Workflows are declared by env vars, so a school can wire the ones they
want without code changes. Each is a WORKFLOWS entry that the LLM can see
and the agent can call with `fire_workflow`.

Minimum env to enable a workflow:

    N8N_BASE_URL=https://n8n.nisdas.com/
    N8N_TOKEN=some_long_secret      # sent as X-N8N-Signature
    N8N_WORKFLOW_FEE_REMINDER=webhook/aa11bb22cc
    N8N_WORKFLOW_ENROLMENT=webhook/dd33ee44ff

The webhook paths above are picked when you create the workflow in the
n8n editor; everything else is boilerplate.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from typing import Any

import requests

log = logging.getLogger(__name__)
TIMEOUT = 15


def _env(key: str, default: str = '') -> str:
    return (os.environ.get(key, '') or default).strip()


def _base_url() -> str:
    url = _env('N8N_BASE_URL')
    return url.rstrip('/') if url else ''


WORKFLOW_PREFIX = 'N8N_WORKFLOW_'


def list_workflows() -> list[dict[str, Any]]:
    """Return every workflow the env has registered, with a short description."""
    out = []
    for key, val in os.environ.items():
        if not key.startswith(WORKFLOW_PREFIX):
            continue
        slug = key[len(WORKFLOW_PREFIX):].lower().replace('_', '-')
        path = val.strip().lstrip('/')
        if not path:
            continue
        description = (
            _env(f'{key}_DESCRIPTION')
            or _env(f'{key}_DESC')
            or f'n8n workflow {slug}'
        )
        out.append({
            'slug': slug,
            'name': slug.replace('-', ' ').title(),
            'path': path,
            'url': f'{_base_url()}/{path}' if _base_url() else path,
            'description': description,
        })
    return sorted(out, key=lambda w: w['slug'])


def is_available() -> bool:
    return bool(_base_url()) and bool(list_workflows())


def fire_workflow(slug: str, payload: dict[str, Any] | None = None,
                  *, timeout: int = TIMEOUT) -> dict[str, Any]:
    """POST to the n8n webhook for `slug` and return a structured result."""
    base = _base_url()
    if not base:
        return {'ok': False, 'detail': 'N8N_BASE_URL not set'}

    slug = re.sub(r'[^a-z0-9_-]', '', (slug or '').lower().replace(' ', '-'))
    matches = [w for w in list_workflows() if w['slug'] == slug]
    if not matches:
        return {'ok': False, 'detail': f'no workflow registered with slug {slug!r}'}

    url = matches[0]['url']
    headers = {
        'Content-Type': 'application/json',
        'User-Agent':   'NISDAS-SIONAI/2.0',
    }
    token = _env('N8N_TOKEN')
    if token:
        headers['X-N8N-Signature'] = token

    t0 = time.time()
    try:
        r = requests.post(
            url, data=json.dumps(payload or {}),
            headers=headers, timeout=timeout,
        )
    except requests.RequestException as e:
        log.warning('n8n fire %s failed: %s', slug, e)
        return {'ok': False, 'detail': f'network: {e}', 'elapsed_ms': int((time.time() - t0) * 1000)}

    elapsed_ms = int((time.time() - t0) * 1000)
    body_text = (r.text or '')[:4000]
    try:
        body = r.json()
    except Exception:
        body = {'raw': body_text}

    return {
        'ok':        200 <= r.status_code < 300,
        'status':    r.status_code,
        'slug':      slug,
        'body':      body,
        'elapsed_ms': elapsed_ms,
    }


# ─── Tool schema for the LLM rotation ────────────────────────────────────

def openai_tool_schema() -> dict[str, Any]:
    """Return the OpenAI-compatible tool-calling schema for this function."""
    workflows = list_workflows()
    enum = [w['slug'] for w in workflows]
    summary = '\n'.join(f"- {w['slug']}: {w['description']}" for w in workflows)
    return {
        'type': 'function',
        'function': {
            'name': 'fire_workflow',
            'description':
                'Trigger a pre-registered n8n workflow (automation). '
                'Available workflows:\n' + (summary or '(none registered)'),
            'parameters': {
                'type': 'object',
                'properties': {
                    'slug':    {'type': 'string', 'enum': enum or ['none'],
                                'description': 'Which workflow to fire'},
                    'payload': {'type': 'object',
                                'description': 'JSON body passed to the workflow',
                                'additionalProperties': True},
                },
                'required': ['slug'],
            },
        },
    }
