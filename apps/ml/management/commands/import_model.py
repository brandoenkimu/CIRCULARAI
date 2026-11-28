"""Register an already trained model folder (waste_cnn.onnx + meta.json) in whichever database is configured.

    python manage.py import_model ml_models/v9 --activate

Run it against Supabase by pointing DATABASE_URL at it first. Running it again for the same folder
updates the existing record instead of adding a second one.
"""

import json
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from apps.ml.models import ModelVersion


class Command(BaseCommand):
    help = 'Register a trained model folder and optionally make it the active model.'

    def add_arguments(self, p):
        p.add_argument(
            'path', help='folder containing waste_cnn.onnx and meta.json, e.g. ml_models/v9'
        )
        p.add_argument('--activate', action='store_true', help='make it the model used for scans')

    def handle(self, *a, **o):
        d = Path(o['path']).resolve()
        for need in ('waste_cnn.onnx', 'meta.json'):
            if not (d / need).exists():
                raise CommandError(f'{d / need} not found')
        meta = json.loads((d / 'meta.json').read_text())
        # Store the path inside ml_models so it also works on a server with a different disk layout.
        stored = str(settings.ML_DIR / d.name)
        mv = ModelVersion.objects.filter(
            meta__val_acc=meta['val_acc'], path__endswith=d.name
        ).first()
        fields = dict(
            path=stored,
            status='ready',
            val_acc=meta['val_acc'],
            epochs=meta['epochs'],
            progress=meta['epochs'],
            meta=meta,
        )
        if mv:
            for k, v in fields.items():
                setattr(mv, k, v)
        else:
            mv = ModelVersion(name=f'CNN {ModelVersion.objects.count() + 1}', **fields)
        mv.save()
        if o['activate']:
            ModelVersion.objects.exclude(pk=mv.pk).update(active=False)
            mv.active = True
            mv.save()
        self.stdout.write(
            self.style.SUCCESS(
                f'{mv.name}: accuracy {mv.val_acc}, folder {d.name}, active={mv.active}'
            )
        )
