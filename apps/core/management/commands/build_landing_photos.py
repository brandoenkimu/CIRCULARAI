"""python manage.py build_landing_photos
Picks random HELD-OUT photos (validation split, never used to train) from TrashNet, runs the active model on each, and writes
static/img/photos/*.jpg + apps/core/landing_photos.json. The landing page shows the model's real answer, including mistakes.
"""

import io, json, random
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand
from PIL import Image
from apps.ml import service, training


class Command(BaseCommand):
    def handle(self, *a, **o):
        root = Path(settings.ML_DATASET)
        classes = sorted(d.name for d in root.iterdir() if d.is_dir())
        files, y = [], []
        for ci, c in enumerate(classes):
            for f in sorted((root / c).iterdir()):
                if f.suffix.lower() in {'.jpg', '.jpeg', '.png'}:
                    files.append(f)
                    y.append(ci)
        import numpy as np

        _, va = training.split(np.array(y))
        rng = random.Random(11)
        out = []
        mv = service.active_model()
        dest = Path(settings.BASE_DIR) / 'static' / 'img' / 'photos'
        dest.mkdir(parents=True, exist_ok=True)
        for ci, c in enumerate(classes):
            pool = [i for i in va if y[i] == ci]
            rng.shuffle(pool)
            for i in pool[:3]:
                data = files[i].read_bytes()
                r = service.classify(data, mv)
                name = f'{c}_{len(out) + 1}.jpg'
                Image.open(io.BytesIO(data)).convert('RGB').resize((480, 360)).save(
                    dest / name, quality=80, optimize=True
                )
                out.append(
                    {
                        'file': name,
                        'truth': c,
                        'pred': r['label'],
                        'conf': round(r['confidence'] * 100),
                        'ok': r['label'] == c,
                    }
                )
        rng.shuffle(out)
        (Path(__file__).resolve().parents[2] / 'landing_photos.json').write_text(
            json.dumps(out, indent=1)
        )
        self.stdout.write(f"{len(out)} photos, {sum(p['ok'] for p in out)} correct")
