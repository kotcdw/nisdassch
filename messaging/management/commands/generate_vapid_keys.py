import base64
from django.core.management.base import BaseCommand
from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid02

from messaging.models import VapidKey


class Command(BaseCommand):
    help = 'Generate a VAPID key pair for Web Push and store it locally.'

    def add_arguments(self, parser):
        parser.add_argument('--subject', default='mailto:admin@nisdas.local')

    def handle(self, *args, **options):
        vapid = Vapid02()
        vapid.generate_keys()
        private_pem = vapid.private_pem()
        private_pem = private_pem.decode() if isinstance(private_pem, bytes) else str(private_pem)
        public_bytes = vapid.public_key.public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        public_b64 = base64.urlsafe_b64encode(public_bytes).decode().rstrip('=')
        VapidKey.objects.create(public_key=public_b64, private_key=private_pem, subject=options['subject'])
        self.stdout.write(self.style.SUCCESS('VAPID keys generated.'))
        self.stdout.write(f'VAPID_PUBLIC_KEY={public_b64}')
        self.stdout.write('VAPID_PRIVATE_KEY=<stored in database; set VAPID_PRIVATE_KEY env to reuse across servers>')
