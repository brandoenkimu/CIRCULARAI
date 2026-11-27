"""python manage.py oauth_check -> shows which social logins are configured and the exact redirect URIs to register."""

from django.conf import settings
from django.core.management.base import BaseCommand
from apps.accounts.oauth import redirect_uri


class Command(BaseCommand):
    def handle(self, *a, **o):
        self.stdout.write(
            f'SITE_URL = {settings.SITE_URL}  (open the site on exactly this address when testing)'
        )
        for k, v in settings.OAUTH.items():
            ok = bool(v['id'] and v['secret'])
            self.stdout.write(
                f"{k:9} {'configured' if ok else 'MISSING keys':12} redirect URI to register: {redirect_uri(k)}"
            )
