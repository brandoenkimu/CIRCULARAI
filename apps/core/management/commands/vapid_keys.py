from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Prints a new VAPID key pair for web-push: python manage.py vapid_keys'

    def handle(self, *args, **options):
        import base64
        from cryptography.hazmat.primitives import serialization
        from py_vapid import Vapid

        vapid = Vapid()
        vapid.generate_keys()
        private = vapid.private_pem().decode().strip().replace('\n', '\\n')
        public = (
            base64.urlsafe_b64encode(
                vapid.public_key.public_bytes(
                    serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
                )
            )
            .decode()
            .rstrip('=')
        )
        self.stdout.write(f'VAPID_PUBLIC_KEY={public}\nVAPID_PRIVATE_KEY={private}')
