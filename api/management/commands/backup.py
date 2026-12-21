"""Take a backup of the school's data.

    python manage.py backup

Writes a dated folder under backups/ holding:

  data.json.gz   every record, in a form that loads into any database
  database.sql   a PostgreSQL dump, when pg_dump is available
  media.zip      everything anyone has uploaded
  manifest.json  what was saved, and how many of each

The JSON dump is the important one: restore reads it, and it does not
depend on the PostgreSQL version. database.sql is the faster path for a
database administrator restoring by hand. Old backups are thinned
automatically — every one from the last fortnight, then one a month.
"""
import gzip
import json
import os
import shutil
import subprocess
import zipfile
from datetime import datetime, timedelta
from io import StringIO
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import connection
from django.utils import timezone


def _find_pg_dump():
    """pg_dump is not on PATH in a default Windows PostgreSQL install."""
    import glob
    for pattern in (r'C:\Program Files\PostgreSQL\*\bin\pg_dump.exe',
                    r'C:\Program Files (x86)\PostgreSQL\*\bin\pg_dump.exe'):
        hits = sorted(glob.glob(pattern), reverse=True)
        if hits:
            return hits[0]
    return None


# Rebuilt from the schema on restore, or meaningless afterwards.
SKIP = [
    'contenttypes', 'auth.Permission', 'sessions.Session',
    'admin.LogEntry', 'token_blacklist',
]


class Command(BaseCommand):
    help = 'Back up the database and uploaded files to backups/.'

    def add_arguments(self, parser):
        parser.add_argument('--to', default='', help='Where to write it (default: backups/)')
        parser.add_argument('--keep-days', type=int, default=14,
                            help='Keep every backup from this many days (default 14)')
        parser.add_argument('--no-media', action='store_true',
                            help='Database only — skip uploaded files')
        parser.add_argument('--quiet', action='store_true', help='Only report problems')

    def handle(self, *args, **o):
        started = timezone.now()
        root = Path(o['to']) if o['to'] else Path(getattr(settings, 'BACKUP_DIR', Path(settings.BASE_DIR) / 'backups'))
        root.mkdir(parents=True, exist_ok=True)
        stamp = started.strftime('%Y-%m-%d-%H%M')
        out = root / f'nisdas-{stamp}'
        out.mkdir(exist_ok=True)

        def say(msg, style=None):
            if not o['quiet']:
                self.stdout.write(style(msg) if style else msg)

        say(f'Backing up to {out}')

        # ── 1. Every record, in a portable form ──────────────────
        buf = StringIO()
        call_command('dumpdata', *(f'--exclude={s}' for s in SKIP),
                     '--natural-foreign', '--natural-primary',
                     indent=0, stdout=buf)
        raw = buf.getvalue()
        data_path = out / 'data.json.gz'
        with gzip.open(data_path, 'wt', encoding='utf-8') as fh:
            fh.write(raw)

        # Read it back before claiming it worked. A backup nobody has
        # opened is a guess.
        with gzip.open(data_path, 'rt', encoding='utf-8') as fh:
            records = json.load(fh)
        say(f'  data.json.gz   {len(records):,} records, '
            f'{data_path.stat().st_size / 1024:.0f} KB')

        # ── 2. A native PostgreSQL dump, when pg_dump is to hand ──
        # This is a convenience for restoring by hand; restore reads the
        # JSON above, so a missing pg_dump costs the backup nothing.
        db_copy = None
        cfg = connection.settings_dict
        engine = cfg['ENGINE']
        pg_dump = shutil.which('pg_dump') or _find_pg_dump()
        if pg_dump:
            db_copy = out / 'database.sql'
            env = {**os.environ, 'PGPASSWORD': cfg.get('PASSWORD') or ''}
            cmd = [pg_dump,
                   '-h', cfg.get('HOST') or '127.0.0.1',
                   '-p', str(cfg.get('PORT') or 5432),
                   '-U', cfg.get('USER') or '',
                   '-d', cfg.get('NAME') or '',
                   '--no-owner', '--no-privileges', '-f', str(db_copy)]
            try:
                r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=600)
                if r.returncode == 0 and db_copy.exists():
                    say(f'  database.sql   {db_copy.stat().st_size / 1024:.0f} KB')
                else:
                    db_copy.unlink(missing_ok=True)
                    db_copy = None
                    say('  database.sql   skipped (pg_dump refused; the JSON dump stands)')
            except Exception:
                db_copy.unlink(missing_ok=True)
                db_copy = None
                say('  database.sql   skipped (pg_dump failed; the JSON dump stands)')
        else:
            say('  database.sql   skipped (pg_dump not found; the JSON dump stands)')

        # ── 3. Uploaded files ────────────────────────────────────
        media_count = 0
        if not o['no_media']:
            media_root = Path(settings.MEDIA_ROOT)
            if media_root.exists():
                zpath = out / 'media.zip'
                with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED) as z:
                    for f in media_root.rglob('*'):
                        if f.is_file():
                            z.write(f, f.relative_to(media_root))
                            media_count += 1
                say(f'  media.zip      {media_count} file(s), '
                    f'{zpath.stat().st_size / 1024:.0f} KB')

        # ── 4. What is in here ───────────────────────────────────
        counts = {}
        for model in apps.get_models():
            label = model._meta.label
            if any(label.startswith(s) or s in label for s in SKIP):
                continue
            try:
                counts[label] = model.objects.count()
            except Exception:
                pass
        manifest = {
            'taken_at': started.isoformat(),
            'engine': engine,
            'records': len(records),
            'media_files': media_count,
            'has_db_copy': db_copy is not None,
            'counts': {k: v for k, v in sorted(counts.items()) if v},
        }
        (out / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')

        # ── 5. Thin the old ones ─────────────────────────────────
        removed = self._rotate(root, o['keep_days'])
        if removed:
            say(f'  thinned        {removed} older backup(s)')

        seconds = (timezone.now() - started).total_seconds()
        head = ', '.join(f'{v} {k.split(".")[-1].lower()}'
                         for k, v in list(manifest['counts'].items())[:4] if v)
        say(self.style.SUCCESS(
            f'Backup complete in {seconds:.1f}s — {len(records):,} records '
            f'({head}…)'))
        say(f'Restore with:  python manage.py restore "{out.name}"')
        return str(out)

    def _rotate(self, root, keep_days):
        """Keep everything recent, then one per month. Never the newest."""
        folders = sorted(p for p in root.glob('nisdas-*') if p.is_dir())
        if len(folders) <= 1:
            return 0
        cutoff = datetime.now() - timedelta(days=keep_days)
        seen_months, removed = set(), 0
        for p in folders[:-1]:                      # the latest is always kept
            try:
                when = datetime.strptime(p.name[7:], '%Y-%m-%d-%H%M')
            except ValueError:
                continue
            if when >= cutoff:
                continue
            month = (when.year, when.month)
            if month not in seen_months:
                seen_months.add(month)              # keep the first of its month
                continue
            shutil.rmtree(p, ignore_errors=True)
            removed += 1
        return removed
