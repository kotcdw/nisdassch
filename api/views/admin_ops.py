"""Admin ops endpoints: backup status, security report, system info."""
from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView


def _read_last_backup():
    path = Path(os.environ.get('BACKUP_DIR', '/backups')) / 'last-backup.json'
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except Exception:
        return None


def _list_backups(limit=10):
    bdir = Path(os.environ.get('BACKUP_DIR', '/backups'))
    if not bdir.exists():
        return []
    out = []
    for f in sorted(bdir.glob('nisdas-*.sql.gz'), reverse=True)[:limit]:
        try:
            st = f.stat()
            out.append({
                'name': f.name,
                'size_bytes': st.st_size,
                'modified': datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(),
            })
        except Exception:
            continue
    return out


class BackupStatusView(APIView):
    """GET /ops/backups/ — admin-only."""
    permission_classes = [IsAdminUser]

    def get(self, request):
        last = _read_last_backup()
        return Response({
            'enabled': True,
            'directory': os.environ.get('BACKUP_DIR', '/backups'),
            'last_backup': last,
            'recent': _list_backups(10),
            'schedule': 'daily @ 02:00 UTC',
            'retention': 'keeps 7 daily + 4 weekly + 12 monthly',
        })


class SecurityReportView(APIView):
    """GET /ops/security/ — summary of hardening settings."""
    permission_classes = [IsAdminUser]

    def get(self, request):
        User = get_user_model()
        return Response({
            'debug': settings.DEBUG,
            'https_only': bool(getattr(settings, 'SECURE_SSL_REDIRECT', False)),
            'hsts_seconds': getattr(settings, 'SECURE_HSTS_SECONDS', 0),
            'session_cookie_secure': getattr(settings, 'SESSION_COOKIE_SECURE', False),
            'csrf_cookie_secure': getattr(settings, 'CSRF_COOKIE_SECURE', False),
            'allowed_hosts': list(getattr(settings, 'ALLOWED_HOSTS', [])),
            'cors_allowed_origins': list(getattr(settings, 'CORS_ALLOWED_ORIGINS', [])),
            'users_total': User.objects.count(),
            'superusers': User.objects.filter(is_superuser=True).count(),
            'default_admin_still_present': User.objects.filter(username__in=['admin', 'nisdas', 'headteacher']).exists(),
        })


class SystemInfoView(APIView):
    """GET /ops/system/ — basic runtime info."""
    permission_classes = [IsAdminUser]

    def get(self, request):
        import django, sys
        return Response({
            'django': django.get_version(),
            'python': sys.version.split()[0],
            'debug': settings.DEBUG,
            'time_utc': datetime.now(tz=timezone.utc).isoformat(),
            'time_zone': str(getattr(settings, 'TIME_ZONE', 'UTC')),
        })
