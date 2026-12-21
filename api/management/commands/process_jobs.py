import time
from django.core.management.base import BaseCommand
from api.jobs import process_queued


class Command(BaseCommand):
    help = 'Process queued background jobs (email, SMS, notifications).'

    def add_arguments(self, parser):
        parser.add_argument('--loop', action='store_true', help='Keep polling for queued jobs.')
        parser.add_argument('--sleep', type=float, default=3.0, help='Seconds between polls in loop mode.')
        parser.add_argument('--limit', type=int, default=25, help='Maximum jobs per batch.')

    def handle(self, *args, **options):
        if not options['loop']:
            n = process_queued(options['limit'])
            self.stdout.write(self.style.SUCCESS(f'Processed {n} job(s).'))
            return
        self.stdout.write('Background worker started. Press Ctrl+C to stop.')
        try:
            while True:
                n = process_queued(options['limit'])
                if n:
                    self.stdout.write(f'Processed {n} job(s).')
                else:
                    time.sleep(options['sleep'])
        except KeyboardInterrupt:
            self.stdout.write('Worker stopped.')
