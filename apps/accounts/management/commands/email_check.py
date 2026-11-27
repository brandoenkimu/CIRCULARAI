from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Shows the email settings in use and sends a real test message: python manage.py email_check you@gmail.com'

    def add_arguments(self, p):
        p.add_argument('to', nargs='?', default='')

    def handle(self, *a, **o):
        S = settings
        self.stdout.write(
            f'Backend : {S.EMAIL_BACKEND}\nHost    : {S.EMAIL_HOST or "(not set)"}:{S.EMAIL_PORT}  TLS={S.EMAIL_USE_TLS}\nUser    : {S.EMAIL_HOST_USER or "(not set)"}\nPassword: {"set (%d chars)" % len(S.EMAIL_HOST_PASSWORD) if S.EMAIL_HOST_PASSWORD else "(not set)"}\nFrom    : {S.DEFAULT_FROM_EMAIL}\nOwner   : {S.OWNER_EMAIL or "(not set)"}  placeholder domains: {", ".join(S.FAKE_EMAIL_DOMAINS)}'
        )
        if 'console' in S.EMAIL_BACKEND:
            self.stdout.write(
                self.style.ERROR(
                    '\nEmails are only printed in the terminal. Set EMAIL_HOST (and the other EMAIL_* values) in .env, then restart.'
                )
            )
            return
        to = o['to'] or S.OWNER_EMAIL or S.EMAIL_HOST_USER
        if not to:
            self.stdout.write(
                self.style.ERROR('Give an address: python manage.py email_check you@gmail.com')
            )
            return
        try:
            send_mail(
                'CircularAI email test',
                'If you can read this, real email works.',
                S.DEFAULT_FROM_EMAIL,
                [to],
            )
            self.stdout.write(self.style.SUCCESS(f'Sent to {to}. Check the inbox (and spam).'))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'FAILED: {e}'))
            if 'Username and Password not accepted' in str(e) or '535' in str(e):
                self.stdout.write(
                    'Gmail rejected the login: use a 16-character App password (not your normal password), with 2-Step Verification on, and EMAIL_HOST_USER must be that same Gmail address.'
                )
