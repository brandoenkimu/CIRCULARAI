"""Tamper-evident audit log (hash chain) and error tracker."""

import hashlib
from datetime import timezone
from django.conf import settings
from django.db import models
from django.utils import timezone as django_tz


class AuditLog(models.Model):
    created = models.DateTimeField(
        default=django_tz.now, db_index=True
    )  # set explicitly so the hash covers the stored value
    actor = models.CharField(max_length=120, default='guest')
    role = models.CharField(max_length=12, default='guest')
    action = models.CharField(max_length=60, db_index=True)
    detail = models.CharField(max_length=300, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    prev_hash = models.CharField(max_length=64, blank=True)
    hash = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ['-id']

    def compute(self):
        s = f'{self.prev_hash}|{self.created.astimezone(timezone.utc).isoformat()}|{self.actor}|{self.role}|{self.action}|{self.detail}'
        return hashlib.sha256(s.encode()).hexdigest()


class ErrorEvent(models.Model):
    created = models.DateTimeField(auto_now_add=True, db_index=True)
    path = models.CharField(max_length=200)
    kind = models.CharField(max_length=80)
    message = models.TextField()
    trace = models.TextField(blank=True)
    user = models.CharField(max_length=120, blank=True)
    status = models.CharField(max_length=10, default='open')  # open / resolved
    count = models.PositiveIntegerField(default=1)
    severity = models.CharField(max_length=10, default='error', db_index=True)  # critical / error
    last_seen = models.DateTimeField(null=True, blank=True)  # latest repeat of this same failure

    class Meta:
        ordering = ['-created']


class AdoptionReminder(models.Model):
    """One nudge sent to a member (install the app, make a first scan). Used to cap how often anyone is nudged."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='adoption_reminders'
    )
    kind = models.CharField(max_length=12)  # install / scan
    created = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created']


class Notification(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications'
    )
    title = models.CharField(max_length=120)
    body = models.CharField(max_length=300, blank=True)
    url = models.CharField(max_length=200, blank=True)
    read = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created']


class WarehouseFact(models.Model):
    """Star-schema fact table filled by the ETL job (core.warehouse.run_etl). Dimensions are denormalised columns for fast OLAP."""

    listing_id = models.PositiveIntegerField(unique=True)
    day = models.DateField(db_index=True)
    material = models.CharField(max_length=40, db_index=True)
    area = models.CharField(max_length=40, db_index=True)
    owner_role = models.CharField(max_length=12)
    status = models.CharField(max_length=10)
    kg = models.FloatField()
    recoverable_kg = models.FloatField()
    value_kes = models.FloatField()
    co2_kg = models.FloatField()
    quality = models.FloatField()


class SurveyResponse(models.Model):
    """One filled-in questionnaire: the System Usability Scale (kind 'sus') or the requirements survey ('req')."""

    KINDS = [('sus', 'System Usability Scale'), ('req', 'Requirements survey')]
    kind = models.CharField(max_length=4, choices=KINDS, db_index=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+'
    )
    role = models.CharField(max_length=20, blank=True)
    answers = models.JSONField(default=dict)
    score = models.FloatField(null=True, blank=True)  # SUS score 0-100
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created']


class PushSubscription(models.Model):
    """A browser/phone that agreed to receive web-push notifications."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='push_subscriptions'
    )
    endpoint = models.URLField(max_length=600, unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)
    created = models.DateTimeField(auto_now_add=True)
