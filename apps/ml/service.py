"""Inference: load the active ONNX model once (cached per version) and classify a photo.
Also produces an occlusion heat map (which region drove the prediction) and a recovery estimate."""

import io, json
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps
from django.conf import settings

_cache = {}


def active_model():
    from .models import ModelVersion

    return ModelVersion.objects.filter(active=True, status='ready').first()


def load(mv):
    """Returns (onnx session, meta). Cached by model id."""
    if mv.pk in _cache:
        return _cache[mv.pk]
    import onnxruntime as ort

    d = Path(mv.path)
    if not (d / 'waste_cnn.onnx').exists():
        # The path was saved on another machine (e.g. C:\\...\\ml_models\\v3): use the same folder name here.
        d = settings.ML_DIR / d.name.replace('\\', '/').split('/')[-1]
    so = ort.SessionOptions()
    so.intra_op_num_threads = 2
    sess = ort.InferenceSession(str(d / 'waste_cnn.onnx'), so, providers=['CPUExecutionProvider'])
    meta = json.loads((d / 'meta.json').read_text())
    _cache[mv.pk] = (sess, meta)
    return _cache[mv.pk]


def prepare(img, meta):
    """PIL image -> normalised NCHW float32 (centre crop to square, resize)."""
    img = ImageOps.exif_transpose(img).convert('RGB')
    s = min(img.size)
    l, t = (img.width - s) // 2, (img.height - s) // 2
    img = img.crop((l, t, l + s, t + s)).resize((meta['size'], meta['size']), Image.BILINEAR)
    x = (
        np.asarray(img, dtype=np.float32) / 255 - np.array(meta['mean'], dtype=np.float32)
    ) / np.array(meta['std'], dtype=np.float32)
    return x.transpose(2, 0, 1)[None].astype(np.float32), img


def softmax(z):
    e = np.exp(z - z.max(axis=-1, keepdims=True))
    return e / e.sum(axis=-1, keepdims=True)


def classify(data, mv=None):
    """data: image bytes. Returns dict(label, confidence, probs, heat(list 8x8), model_id)."""
    mv = mv or active_model()
    if mv is None:
        raise RuntimeError('No trained model is active. Train one in Admin > Models.')
    sess, meta = load(mv)
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception:
        raise ValueError('That file is not a readable image.')
    x, _ = prepare(img, meta)
    p = softmax(sess.run(None, {'input': x})[0])[0]
    i = int(p.argmax())
    label = meta['classes'][i]
    # Occlusion heat map: grey out each cell of an 8x8 grid and see how much the winning probability drops.
    g = 6
    n = meta['size']
    c = n // g
    batch = []
    for r in range(g):
        for q in range(g):
            y = x.copy()
            y[:, :, r * c : (r + 1) * c, q * c : (q + 1) * c] = 0
            batch.append(y[0])
    ps = softmax(sess.run(None, {'input': np.stack(batch)})[0])[:, i]
    drop = np.clip(p[i] - ps, 0, None)
    heat = (drop / (drop.max() or 1)).reshape(g, g).round(2).tolist()
    return {
        'label': label,
        'confidence': round(float(p[i]), 4),
        'probs': {k: round(float(v), 4) for k, v in zip(meta['classes'], p)},
        'heat': heat,
        'model_id': mv.pk,
        'val_acc': meta.get('val_acc'),
    }


def estimate(label, kg, quality=0.8):
    """Material recovery intelligence: recoverable kg, value (KES) and CO2e avoided from weight x recovery x quality."""
    from apps.marketplace.models import Material

    m = (
        Material.objects.filter(scan_label=label).first()
        or Material.objects.filter(slug=label).first()
    )
    if not m:
        return None
    rec = round(kg * m.recovery_rate * quality, 2)
    return {
        'rate': m.recovery_rate,
        'price': float(m.price_per_kg),
        'co2': m.co2_per_kg,
        'material': m.slug,
        'material_name': m.name,
        'recoverable_kg': rec,
        'value_kes': round(rec * float(m.price_per_kg)),
        'co2_kg': round(rec * m.co2_per_kg, 2),
    }
