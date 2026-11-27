from django.conf import settings
from django.db import models


class ModelVersion(models.Model):
    """A trained classifier. Exactly one is active; the scan endpoint serves the active one."""

    STATUS = [('training', 'Training'), ('ready', 'Ready'), ('failed', 'Failed')]
    name = models.CharField(max_length=60)
    path = models.CharField(max_length=300, blank=True)  # directory with waste_cnn.onnx + meta.json
    status = models.CharField(max_length=10, choices=STATUS, default='training')
    active = models.BooleanField(default=False)
    val_acc = models.FloatField(null=True, blank=True)
    epochs = models.PositiveIntegerField(default=0)
    progress = models.PositiveIntegerField(default=0)  # epochs completed
    meta = models.JSONField(default=dict, blank=True)
    log = models.TextField(blank=True)
    started_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created']


class ScanRecord(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='scans'
    )
    image = models.ImageField(upload_to='scans/')
    predicted = models.CharField(max_length=20)
    confidence = models.FloatField()
    probs = models.JSONField(default=dict)
    corrected = models.CharField(
        max_length=20, blank=True
    )  # user feedback: the true class; feeds retraining
    est_kg = models.FloatField(null=True, blank=True)
    model = models.ForeignKey(ModelVersion, null=True, on_delete=models.SET_NULL)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created']
