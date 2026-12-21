"""Create a timestamped PostgreSQL backup; prune old backups.

Writes `nisdas-YYYY-MM-DD-HHMM.sql.gz` to BACKUP_DIR (default /backups).
Keeps the last 7 daily + 4 weekly + 12 monthly by default.

Usage:
    python manage.py backup_database
    python manage.py backup_database --dir /var/backups/nisdas --keep-daily 14

Call it from cron. Example (every day at 2am):
    0 2 * * *  docker compose -f docker-compose.prod.yml exec -T web python manage.py backup_database
"""
from __future__ import annotations

import gzip
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Create a compressed PostgreSQL backup and prune old ones.'

    def add_arguments(self, parser):
        parser.add_argument('--dir', default=os.environ.get('BACKUP_DIR', '/backups'))
        parser.add_argument('--keep-daily', type=int, default=7)
        parser.add_argument('--keep-weekly', type=int, default=4)
        parser.add_argument('--keep-monthly', type=int, default=12)
        parser.add_argument('--no-prune', action='store_true')

    def handle(self, *args, **opts):
        bdir = Path(opts['dir']); bdir.mkdir(parents=True, exist_ok=True)
        db = settings.DATABASES.get('default', {})
        engine = (db.get('ENGINE') or '').lower()
        if 'postgres' not in engine:
            self.stdout.write(self.style.WARNING(
                f'Database engine is {engine!r} — this command only backs up PostgreSQL. Nothing done.'))
            return
        now = datetime.now()
        stamp = now.strftime('%Y-%m-%d-%H%M')
        target = bdir / f'nisdas-{stamp}.sql.gz'

        env = os.environ.copy()
        if db.get('PASSWORD'): env['PGPASSWORD'] = db['PASSWORD']

        cmd = ['pg_dump',
               '-h', db.get('HOST') or 'localhost',
               '-p', str(db.get('PORT') or 5432),
               '-U', db.get('USER') or 'postgres',
               '-d', db.get('NAME') or 'postgres',
               '--no-owner', '--no-privileges']

        self.stdout.write(f'→ Dumping to {target}')
        try:
            with gzip.open(target, 'wb', compresslevel=6) as gz:
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, env=env)
                assert proc.stdout is not None
                shutil.copyfileobj(proc.stdout, gz)
                proc.wait(timeout=1800)
                if proc.returncode != 0:
                    target.unlink(missing_ok=True)
                    self.stderr.write(self.style.ERROR(f'pg_dump failed with code {proc.returncode}'))
                    sys.exit(1)
        except FileNotFoundError:
            self.stderr.write(self.style.ERROR(
                'pg_dump not found on PATH. Install postgresql-client in the image.'))
            sys.exit(2)
        size_mb = target.stat().st_size / (1024 * 1024)
        self.stdout.write(self.style.SUCCESS(f'✔ Backup written: {target.name} ({size_mb:.1f} MB)'))

        # Write a status file so the admin UI can read last-backup info
        try:
            (bdir / 'last-backup.json').write_text(
                '{"timestamp": "' + now.isoformat() + '", '
                '"file": "' + target.name + '", '
                '"size_bytes": ' + str(target.stat().st_size) + '}')
        except Exception:
            pass

        if opts.get('no_prune'):
            return

        kept = self._prune(bdir, opts['keep_daily'], opts['keep_weekly'], opts['keep_monthly'], now)
        self.stdout.write(f'  Kept {len(kept)} backups after pruning.')

    def _prune(self, bdir: Path, keep_d: int, keep_w: int, keep_m: int, now: datetime):
        pat = re.compile(r'nisdas-(\d{4}-\d{2}-\d{2}-\d{4})\.sql\.gz')
        files = []
        for f in bdir.glob('nisdas-*.sql.gz'):
            m = pat.match(f.name)
            if not m: continue
            try: dt = datetime.strptime(m.group(1), '%Y-%m-%d-%H%M')
            except ValueError: continue
            files.append((dt, f))
        files.sort(key=lambda x: x[0], reverse=True)
        keep: set[Path] = set()
        daily = 0; weeks: set[str] = set(); months: set[str] = set()
        for dt, f in files:
            age = now - dt
            if age <= timedelta(days=keep_d) and daily < keep_d:
                keep.add(f); daily += 1; continue
            wk = dt.strftime('%G-%V')
            if len(weeks) < keep_w and wk not in weeks:
                keep.add(f); weeks.add(wk); continue
            mo = dt.strftime('%Y-%m')
            if len(months) < keep_m and mo not in months:
                keep.add(f); months.add(mo); continue
        for _, f in files:
            if f not in keep:
                try: f.unlink()
                except Exception: pass
        return keep
