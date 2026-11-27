from django.conf import settings
from django.db import models
from django.db.models import Avg, Count


class Review(models.Model):
    """One rating per person per job. kind says what was rated: pickup (collector), product (firm) or order (seller)."""

    rater = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reviews_given'
    )
    ratee = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reviews_received'
    )
    kind = models.CharField(
        max_length=8,
        choices=[('pickup', 'Pickup'), ('product', 'Product order'), ('order', 'Material order')],
    )
    ref = models.PositiveIntegerField()
    stars = models.PositiveSmallIntegerField()
    comment = models.CharField(max_length=300, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created']
        unique_together = [('rater', 'kind', 'ref')]


class Dispute(models.Model):
    STATUS = [('open', 'Open'), ('resolved', 'Resolved')]
    raised_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='disputes'
    )
    against = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='disputes_against',
    )
    kind = models.CharField(max_length=8)
    ref = models.PositiveIntegerField()
    reason = models.CharField(max_length=400)
    status = models.CharField(max_length=8, choices=STATUS, default='open')
    resolution = models.CharField(max_length=300, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['status', '-created']


def rating(user):
    r = Review.objects.filter(ratee=user).aggregate(a=Avg('stars'), n=Count('id'))
    return {'avg': round(r['a'], 1) if r['a'] else None, 'n': r['n']}
