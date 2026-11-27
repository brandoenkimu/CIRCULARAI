"""python manage.py train_waste_model --epochs 24 [--activate]  : train from the command line (needs torch)."""

from django.core.management.base import BaseCommand
from apps.ml.models import ModelVersion
from apps.ml import jobs


class Command(BaseCommand):
    def add_arguments(self, p):
        p.add_argument('--epochs', type=int, default=24)
        p.add_argument('--activate', action='store_true')

    def handle(self, *a, **o):
        mv = ModelVersion.objects.create(
            name=f'CNN {ModelVersion.objects.count() + 1}', epochs=o['epochs']
        )
        jobs._run(mv.pk, o['epochs'])
        mv.refresh_from_db()
        self.stdout.write(f'{mv.status} val_acc={mv.val_acc}')
        if o['activate'] and mv.status == 'ready':
            ModelVersion.objects.update(active=False)
            mv.active = True
            mv.save()
            self.stdout.write('activated')
