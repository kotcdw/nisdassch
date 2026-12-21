"""OWASP A01 — Broken Access Control.

A simple owner/role check that raises 404 (not 403) when the caller has no
business seeing the object. 404 avoids leaking that the object exists.
"""
from django.http import Http404


def require_owner_or_role(obj, request, *,
                          owner_field: str = 'user_id',
                          role_check=None):
    """Raise 404 unless the request user owns `obj` or passes `role_check(user)`.

    Call this at the top of any detail endpoint that takes an object pk from the URL.
    """
    user = request.user
    if user and getattr(user, 'is_authenticated', False):
        if role_check and role_check(user):
            return
        if obj and getattr(obj, owner_field, None) == user.id:
            return
    raise Http404()
