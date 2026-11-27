from django.conf import settings
from django.db import models


class CollectorProfile(models.Model):
    """Operating data for a collector: where they are, what they can carry, and whether they are taking jobs."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='collector'
    )
    vehicle = models.CharField(max_length=20, default='Pickup truck')
    capacity_kg = models.PositiveIntegerField(default=800)  # most they can carry in one route
    radius_km = models.PositiveIntegerField(default=25)  # how far they will travel for a pickup
    on_duty = models.BooleanField(default=True)
    lat = models.FloatField(null=True, blank=True)  # last known base / position
    lon = models.FloatField(null=True, blank=True)
    located = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f'{self.user.name} ({self.vehicle})'


class Route(models.Model):
    """A planned tour for one collector. Pickups in it carry stop_order."""

    STATUS = [('planned', 'Planned'), ('active', 'In progress'), ('done', 'Completed')]
    collector = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='routes'
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='+'
    )
    status = models.CharField(max_length=8, choices=STATUS, default='planned')
    km = models.FloatField(default=0)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created']


class Pickup(models.Model):
    STATUS = [
        ('requested', 'Requested'),
        ('scheduled', 'Scheduled'),
        ('collected', 'Collected'),
        ('delivered', 'Delivered'),
        ('cancelled', 'Cancelled'),
    ]
    listing = models.ForeignKey(
        'marketplace.Listing', on_delete=models.CASCADE, related_name='pickups'
    )
    generator = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='pickups_requested'
    )
    collector = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='pickups_assigned',
    )
    route = models.ForeignKey(
        Route, null=True, blank=True, on_delete=models.SET_NULL, related_name='stops'
    )
    stop_order = models.PositiveIntegerField(default=0)
    assigned_by = models.CharField(max_length=12, blank=True)  # 'auto', 'admin' or 'self'
    status = models.CharField(max_length=10, choices=STATUS, default='requested')
    window = models.CharField(max_length=40, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created']

    @property
    def kg(self):
        return float(self.listing.kg)
