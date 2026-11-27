"""Custom user: email is the login, phone is an alternative identifier (needed for M-Pesa)."""

import re
from datetime import timedelta
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils import timezone

ROLES = [
    ('generator', 'Waste generator'),
    ('collector', 'Collector'),
    ('buyer', 'Recycler / buyer'),
    ('manufacturer', 'Manufacturer / firm'),
    ('support', 'Support agent'),
    ('developer', 'Developer'),
    ('maintenance', 'Maintenance'),
    ('analyst', 'Data analyst'),
    ('hr', 'HR manager'),
    ('admin', 'Administrator'),
]
# Everyone who works for the platform. They sign in with an emailed code and use the staff portal.
STAFF_ROLES = {'support', 'developer', 'maintenance', 'analyst', 'hr', 'admin'}
AREAS = [
    'Kerugoya',
    'Kutus',
    'Sagana',
    'Wanguru',
    'Mwea',
    'Kagio',
    'Baricho',
    'Nairobi CBD',
    'Westlands',
    'Thika',
    'Nyeri',
]


def normalise_phone(raw):
    """07xx / 7xx / +2547xx / 2547xx -> 2547XXXXXXXX (Daraja format). Returns '' if invalid."""
    d = re.sub(r'\D', '', raw or '')
    if d.startswith('0'):
        d = '254' + d[1:]
    elif d.startswith('7') or d.startswith('1'):
        d = '254' + d
    return d if re.fullmatch(r'254[17]\d{8}', d) else ''


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra):
        if not email:
            raise ValueError('Email required')
        u = self.model(email=self.normalize_email(email).lower(), **extra)
        u.set_password(password)
        u.save(using=self._db)
        return u

    def create_superuser(self, email, password=None, **extra):
        extra.update(is_staff=True, is_superuser=True, role='admin')
        return self.create_user(email, password, **extra)


class User(AbstractUser):
    username = None
    first_name = last_name = None
    name = models.CharField(max_length=80)
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=13, blank=True, db_index=True)
    role = models.CharField(max_length=12, choices=ROLES, default='generator')
    area = models.CharField(max_length=40, blank=True, default='Kerugoya')
    lat = models.FloatField(null=True, blank=True)
    lon = models.FloatField(null=True, blank=True)
    email_verified = models.BooleanField(
        default=False
    )  # set by the emailed link (or by Google/Facebook); needed before paying
    sms_alerts = models.BooleanField(
        default=True
    )  # SMS copies of important notifications (needs AT_* keys)
    reliability = models.FloatField(default=0.8)  # 0..1, used by buyer/collector matching
    provider = models.CharField(
        max_length=20, blank=True
    )  # google/facebook/apple once OAuth is wired
    is_demo = models.BooleanField(default=False)
    last_seen = models.DateTimeField(null=True, blank=True)
    terms_accepted_at = models.DateTimeField(null=True, blank=True)
    whatsapp_alerts = models.BooleanField(default=False)  # WhatsApp copies of key notifications
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['name']
    objects = UserManager()

    @property
    def is_staff_member(self):
        return self.role in STAFF_ROLES

    @property
    def is_online(self):
        return bool(self.last_seen and timezone.now() - self.last_seen < timedelta(minutes=2))

    @property
    def last_seen_text(self):
        """'online', 'last seen 5 min ago', 'last seen yesterday 14:05' or '' when never seen."""
        if self.is_online:
            return 'online'
        if not self.last_seen:
            return ''
        seen = timezone.localtime(self.last_seen)
        delta = timezone.now() - self.last_seen
        if delta < timedelta(hours=1):
            return f'last seen {max(1, int(delta.total_seconds() // 60))} min ago'
        if seen.date() == timezone.localdate():
            return f'last seen today {seen:%H:%M}'
        if seen.date() == timezone.localdate() - timedelta(days=1):
            return f'last seen yesterday {seen:%H:%M}'
        return f'last seen {seen:%d %b %H:%M}'

    @property
    def needs_otp(self):
        return self.role in STAFF_ROLES

    def __str__(self):
        return f'{self.name} <{self.email}>'


class LoginAttempt(models.Model):
    """Failed-login counter per identifier for account lockout."""

    ident = models.CharField(max_length=120, db_index=True)
    created = models.DateTimeField(auto_now_add=True)
