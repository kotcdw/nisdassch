"""Small helper for writing audit-trail entries from API and service code."""
from accounts.models import AuditLog


def log_audit(user, action, summary, *, entity='', object_id='', details=None):
    actor = user if getattr(user, 'is_authenticated', False) else None
    try:
        return AuditLog.objects.create(
            actor=actor, action=action[:40], entity=(entity or '')[:60],
            object_id=str(object_id or '')[:64], summary=str(summary)[:255],
            details=details or {},
        )
    except Exception:
        return None
