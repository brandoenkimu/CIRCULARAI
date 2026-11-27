"""python manage.py import_model ml_models/v1 --activate  : register an already trained directory (waste_cnn.onnx + meta.json)."""

import json
from pathlib import Path
from django.core.management.base import BaseCommand
from apps.ml.models import ModelVersion


class Command(BaseCommand):
    def add_arguments(self, p):
        p.add_argument('path')
        p.add_argument('--activate', action='store_true')

    def handle(self, *a, **o):
        d = Path(o['path']).resolve()
        meta = json.loads((d / 'meta.json').read_text())
        mv = ModelVersion.objects.create(
            name=f'CNN {ModelVersion.objects.count() + 1}',
            path=str(d),
            status='ready',
            val_acc=meta['val_acc'],
            epochs=meta['epochs'],
            progress=meta['epochs'],
            meta=meta,
        )
        if o['activate']:
            ModelVersion.objects.update(active=False)
            mv.active = True
            mv.save()
        self.stdout.write(f'registered {mv.name} acc {mv.val_acc}')
