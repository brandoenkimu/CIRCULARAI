"""Sign-in tokens for the mobile app. Only a hash is stored, so a database leak cannot be replayed."""

import hashlib
import secrets
from datetime import timedelta
from django.conf import settings
from django.db import models
from django.utils import timezone

TOKEN_DAYS = 90


def hash_key(key):
    return hashlib.sha256(key.encode()).hexdigest()


class ApiToken(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='api_tokens'
    )
    key_hash = models.CharField(max_length=64, unique=True)
    device = models.CharField(max_length=80, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    last_used = models.DateTimeField(null=True, blank=True)
    expires = models.DateTimeField()

    @classmethod
    def issue(cls, user, device='', hours=None):
        """Create a token and return the plain key. It is shown once and never stored."""
        key = secrets.token_urlsafe(32)
        cls.objects.create(
            user=user,
            key_hash=hash_key(key),
            device=device[:80],
            expires=timezone.now()
            + (timedelta(hours=hours) if hours else timedelta(days=TOKEN_DAYS)),
        )
        return key


class DeviceToken(models.Model):
    """A phone that should get push notifications (Firebase Cloud Messaging registration token)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='device_tokens'
    )
    token = models.CharField(max_length=300, unique=True)
    platform = models.CharField(max_length=10, blank=True)
    created = models.DateTimeField(auto_now_add=True)
