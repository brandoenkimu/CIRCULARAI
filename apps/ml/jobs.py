"""Run training in a background thread so the admin page stays responsive.
Production note: swap the thread for Celery/RQ; the function signature stays the same."""

import shutil, threading, traceback
from pathlib import Path
from django.conf import settings
from django.db import close_old_connections


def merged_dataset(dest):
    """Base dataset + user-corrected scans (feedback) linked into one ImageFolder."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for src in (settings.ML_DATASET, settings.ML_FEEDBACK):
        src = Path(src)
        if not src.exists():
            continue
        for cls in [d for d in src.iterdir() if d.is_dir()]:
            (dest / cls.name).mkdir(exist_ok=True)
            for f in cls.iterdir():
                t = dest / cls.name / f'{src.name}_{f.name}'
                if not t.exists():
                    try:
                        t.symlink_to(f.resolve())
                    except OSError:
                        shutil.copy(f, t)
    return dest


def start(mv_id, epochs):
    threading.Thread(target=_run, args=(mv_id, epochs), daemon=True).start()


def _run(mv_id, epochs):
    from .models import ModelVersion
    from . import training

    close_old_connections()
    mv = ModelVersion.objects.get(pk=mv_id)

    def prog(rec, n):
        mv.progress = rec['epoch']
        mv.log += f"epoch {rec['epoch']}/{n}  loss {rec['loss']}  val_acc {rec['val_acc']}\n"
        mv.save(update_fields=['progress', 'log'])

    try:
        out = settings.ML_DIR / f'v{mv.pk}'
        data = merged_dataset(settings.ML_DIR / f'_data_v{mv.pk}')
        meta = training.train(data, out, epochs=epochs, progress=prog)
        shutil.rmtree(data, ignore_errors=True)
        mv.path, mv.meta, mv.val_acc, mv.status = str(out), meta, meta['val_acc'], 'ready'
        mv.save()
    except Exception:
        mv.status = 'failed'
        mv.log += traceback.format_exc()[-3000:]
        mv.save()
    finally:
        close_old_connections()
