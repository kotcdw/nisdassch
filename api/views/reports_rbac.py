"""Lightweight endpoint: which reports and canteen rights the caller has.

The SPA calls this once at app start so it can hide thumbnails and the
'Record collection' button the user isn't allowed to touch. The backend
enforces the same rules anyway — this just stops ghost buttons.
"""
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from api.permissions import allowed_report_kinds, REPORT_KIND_MODULES


class MyAccessView(APIView):
    """GET /auth/my-access/ → {reports: [...], canteen: {read, write}}."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        u = request.user
        reports = sorted(allowed_report_kinds(u))
        canteen_read = bool(u.can_manage_canteen())
        # Bursars and admins always keep write; custom roles get read by default,
        # and write only through the admin's RoleAccess override (future).
        canteen_write = bool(
            getattr(u, 'is_school_admin', False) or
            getattr(u, 'role', None) in ('bursar',)  or
            canteen_read   # for now: canteen module membership implies write too
        )
        return Response({
            'reports': reports,
            'report_modules': {k: list(v) for k, v in REPORT_KIND_MODULES.items()},
            'canteen': {'read': canteen_read, 'write': canteen_write},
        })
