"""Health check, system status and backups for administrators.

GET  /api/v1/health/                       anyone: is the app and database up
GET  /api/v1/system/status/                school admins: disk, backups, jobs, warnings
GET  /api/v1/system/backups/               school admins: list backups
POST /api/v1/system/backups/               school admins: take a backup now
GET  /api/v1/system/backups/<name>/download/  super admin: the backup as a zip
"""
import io
import json
import platform
import re
import shutil
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import django
from django.conf import settings
from django.core.management import call_command
from django.db import connection
from django.http import HttpResponse
from django.utils import timezone
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.audit import log_audit
from api.models import BackgroundJob
from api.permissions import IsSchoolAdmin

NAME_RE = re.compile(r'^nisdas-\d{4}-\d{2}-\d{2}-\d{4}$')
BACKUP_STALE_HOURS = 48


def backup_root():
    return Path(getattr(settings, 'BACKUP_DIR', Path(settings.BASE_DIR) / 'backups'))


def _folder_size(path):
    return sum(f.stat().st_size for f in path.rglob('*') if f.is_file())


def list_backups():
    root = backup_root()
    if not root.is_dir():
        return []
    out = []
    for p in sorted((p for p in root.glob('nisdas-*') if p.is_dir() and NAME_RE.match(p.name)), reverse=True):
        manifest = {}
        mf = p / 'manifest.json'
        if mf.exists():
            try:
                manifest = json.loads(mf.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                manifest = {}
        try:
            taken = datetime.strptime(p.name[7:], '%Y-%m-%d-%H%M')
        except ValueError:
            continue
        out.append({
            'name': p.name,
            'taken_at': manifest.get('taken_at') or taken.isoformat(),
            'records': manifest.get('records'),
            'media_files': manifest.get('media_files'),
            'has_db_copy': bool(manifest.get('has_db_copy')),
            'complete': (p / 'data.json.gz').exists() and mf.exists(),
            'size_bytes': _folder_size(p),
            '_taken': taken,
        })
    return out


def _public(b):
    return {k: v for k, v in b.items() if not k.startswith('_')}


class HealthView(APIView):
    """For uptime monitors. Says nothing about the school's data."""
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    def get(self, request):
        try:
            with connection.cursor() as c:
                c.execute('SELECT 1')
            return Response({'status': 'ok', 'database': 'ok', 'time': timezone.now().isoformat()})
        except Exception:
            return Response({'status': 'error', 'database': 'unreachable'}, status=503)


class SystemStatusView(APIView):
    permission_classes = [IsSchoolAdmin]

    def get(self, request):
        warnings = []
        now = timezone.now()

        backups = list_backups()
        latest = backups[0] if backups else None
        age_hours = None
        if latest:
            age_hours = round((datetime.now() - latest['_taken']).total_seconds() / 3600, 1)
            if age_hours > BACKUP_STALE_HOURS:
                warnings.append({'level': 'warn', 'text': f'The last backup is {int(age_hours // 24)} day(s) old. '
                                 'Take one now, or set up the daily backup (NISDAS.bat, option 7).'})
        else:
            warnings.append({'level': 'danger', 'text': 'No backup has been taken yet. Take one now.'})

        disk = None
        try:
            usage = shutil.disk_usage(settings.BASE_DIR)
            disk = {'total_bytes': usage.total, 'free_bytes': usage.free,
                    'free_pct': round(usage.free * 100 / usage.total, 1) if usage.total else None}
            if usage.total and usage.free / usage.total < 0.10:
                warnings.append({'level': 'danger', 'text': 'Less than 10% disk space is free on the server.'})
        except OSError:
            pass

        day_ago = now - timedelta(days=1)
        jobs = {
            'queued': BackgroundJob.objects.filter(status=BackgroundJob.Status.QUEUED).count(),
            'failed_24h': BackgroundJob.objects.filter(status=BackgroundJob.Status.FAILED, created_at__gte=day_ago).count(),
            'stuck': BackgroundJob.objects.filter(status=BackgroundJob.Status.QUEUED,
                                                  created_at__lt=now - timedelta(minutes=30)).count(),
        }
        if jobs['failed_24h']:
            warnings.append({'level': 'warn', 'text': f'{jobs["failed_24h"]} background job(s) failed in the last day '
                             '(SMS, e-mail or report sending).'})
        if jobs['stuck']:
            warnings.append({'level': 'warn', 'text': f'{jobs["stuck"]} background job(s) have waited over 30 minutes. '
                             'Check that the job worker is running.'})

        sms_live = bool(getattr(settings, 'HUBTEL_SMS_CLIENT_ID', '') and getattr(settings, 'HUBTEL_SMS_CLIENT_SECRET', ''))
        email_live = 'console' not in getattr(settings, 'EMAIL_BACKEND', '') and 'locmem' not in getattr(settings, 'EMAIL_BACKEND', '')
        if not sms_live:
            warnings.append({'level': 'info', 'text': 'SMS is in simulation mode: messages are logged but not sent.'})
        if not email_live:
            warnings.append({'level': 'info', 'text': 'E-mail is not set up: messages are printed to the server window.'})

        db_ok = True
        try:
            with connection.cursor() as c:
                c.execute('SELECT 1')
        except Exception:
            db_ok = False

        return Response({
            'checked_at': now.isoformat(),
            'database': {'ok': db_ok, 'engine': connection.vendor},
            'disk': disk,
            'backups': {'count': len(backups), 'latest': _public(latest) if latest else None,
                        'latest_age_hours': age_hours, 'stale_after_hours': BACKUP_STALE_HOURS},
            'jobs': jobs,
            'sms_live': sms_live,
            'email_live': email_live,
            'debug': settings.DEBUG,
            'versions': {'python': platform.python_version(), 'django': django.get_version()},
            'warnings': warnings,
        })


class BackupListView(APIView):
    permission_classes = [IsSchoolAdmin]

    def get(self, request):
        return Response([_public(b) for b in list_backups()])

    def post(self, request):
        # Read the body before the try: a malformed body is the caller's
        # mistake (400), not a failed backup (500).
        no_media = bool(request.data.get('no_media'))
        try:
            call_command('backup', quiet=True, no_media=no_media, stdout=io.StringIO())
        except Exception as exc:  # surface the reason to the admin
            return Response({'detail': f'Backup failed: {exc}'}, status=500)
        backups = list_backups()
        latest = _public(backups[0]) if backups else None
        log_audit(request.user, 'backup', f'Backup taken: {latest and latest["name"]}', entity='system.Backup',
                  object_id=latest and latest['name'])
        return Response(latest, status=201)


class BackupDownloadView(APIView):
    """The whole backup folder as one zip. Super Administrator only: it
    holds every record in the school, password hashes included."""
    permission_classes = [IsSchoolAdmin]

    def get(self, request, name):
        if not request.user.is_super_admin:
            return Response({'detail': 'Only the Super Administrator can download backups.'}, status=403)
        if not NAME_RE.match(name or ''):
            return Response({'detail': 'Not found.'}, status=404)
        folder = backup_root() / name
        if not folder.is_dir():
            return Response({'detail': 'Not found.'}, status=404)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_STORED) as z:
            for f in folder.rglob('*'):
                if f.is_file():
                    z.write(f, f'{name}/{f.relative_to(folder)}')
        log_audit(request.user, 'download', f'Backup downloaded: {name}', entity='system.Backup', object_id=name)
        resp = HttpResponse(buf.getvalue(), content_type='application/zip')
        resp['Content-Disposition'] = f'attachment; filename="{name}.zip"'
        return resp
