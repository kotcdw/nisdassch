"""Put a backup back.

    python manage.py restore nisdas-2026-12-19-2213

Replaces everything currently in the database with what the backup
holds, and puts the uploaded files back. It asks first, because there
is no undo. Pass --yes to skip the question when a script runs it.

The JSON dump is used, not database.sql, so a backup taken on one
restores just as well into PostgreSQL.
"""
import gzip
import json
import zipfile
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction


class Command(BaseCommand):
    help = 'Restore the database and uploaded files from a backup folder.'

    def add_arguments(self, parser):
        parser.add_argument('backup', help='Folder name under backups/, or a full path')
        parser.add_argument('--yes', action='store_true', help='Do not ask first')
        parser.add_argument('--no-media', action='store_true', help='Database only')

    def handle(self, *args, **o):
        folder = Path(o['backup'])
        if not folder.is_absolute():
            folder = Path(getattr(settings, 'BACKUP_DIR', Path(settings.BASE_DIR) / 'backups')) / o['backup']
        if not folder.is_dir():
            raise CommandError(f'No backup at {folder}')
        data_file = folder / 'data.json.gz'
        if not data_file.exists():
            raise CommandError(f'{folder} holds no data.json.gz — it is not a backup.')

        manifest = {}
        mf = folder / 'manifest.json'
        if mf.exists():
            manifest = json.loads(mf.read_text(encoding='utf-8'))

        self.stdout.write(f'Backup:  {folder.name}')
        if manifest:
            self.stdout.write(f'Taken:   {manifest.get("taken_at", "unknown")}')
            self.stdout.write(f'Holds:   {manifest.get("records", "?"):,} records, '
                              f'{manifest.get("media_files", 0)} uploaded file(s)')

        if not o['yes']:
            self.stdout.write(self.style.WARNING(
                '\nThis REPLACES everything in the database now. There is no undo.'))
            if input('Type "restore" to go ahead: ').strip().lower() != 'restore':
                self.stdout.write('Nothing was changed.')
                return

        with gzip.open(data_file, 'rt', encoding='utf-8') as fh:
            records = json.load(fh)

        labels = {r['model'] for r in records}
        # Empty every table first. Deleting model by model fails the moment
        # it meets a protected foreign key — an invoice protects its pupil —
        # so use Django's own flush, which clears at SQL level in the right
        # order and puts content types and permissions back afterwards.
        # One transaction: if the load fails, the old data is still there.
        with transaction.atomic():
            call_command('flush', '--no-input', verbosity=0)
            call_command('loaddata', str(data_file), verbosity=0)

        self.stdout.write(self.style.SUCCESS(f'  {len(records):,} records restored'))

        # Sequences fall behind after a bulk load on PostgreSQL: the next
        # insert would reuse an id that is already taken.
        if 'postgresql' in connection.settings_dict['ENGINE']:
            self._reset_sequences()
            self.stdout.write('  id sequences reset')

        if not o['no_media']:
            z = folder / 'media.zip'
            if z.exists():
                root = Path(settings.MEDIA_ROOT)
                root.mkdir(parents=True, exist_ok=True)
                with zipfile.ZipFile(z) as zf:
                    zf.extractall(root)
                    self.stdout.write(f'  {len(zf.namelist())} uploaded file(s) restored')

        self.stdout.write(self.style.SUCCESS('Restore complete.'))

    def _reset_sequences(self):
        from django.core.management.color import no_style
        style = no_style()
        for app in apps.get_app_configs():
            models = list(app.get_models())
            if not models:
                continue
            for sql in connection.ops.sequence_reset_sql(style, models):
                with connection.cursor() as cur:
                    cur.execute(sql)
