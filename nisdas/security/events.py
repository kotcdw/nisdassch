"""OWASP A09 — structured security event logger.

Writes JSON lines to the 'security' Django logger. Pipe this to Sentry,
Loki, journald, or disk for later review.
"""
import logging
import json


logger = logging.getLogger('security')


def log(event: str, *, user_id=None, ident=None, ip=None, path=None, meta=None, level='info'):
    """Emit one structured security event."""
    payload = {
        'event': event,
        'user_id': user_id,
        'ident': ident,
        'ip': ip,
        'path': path,
        'meta': meta or {},
    }
    msg = json.dumps(payload, default=str, ensure_ascii=False)
    getattr(logger, level, logger.info)(msg)


# Known event names — use these constants so grep/dashboards work
LOGIN_SUCCESS       = 'login.success'
LOGIN_FAILURE       = 'login.failure'
LOGIN_LOCKED        = 'login.locked'
LOGIN_RATE_LIMITED  = 'login.rate_limited'
PASSWORD_RESET      = 'password.reset.requested'
PASSWORD_CHANGED    = 'password.changed'
ROLE_CHANGED        = 'role.changed'
MODULE_GRANT        = 'module.grant'
DATA_EXPORT         = 'data.export'
DATA_REQUEST        = 'data.request.submitted'
SESSION_REVOKED     = 'session.revoked'
SUSPICIOUS_REQUEST  = 'request.suspicious'
