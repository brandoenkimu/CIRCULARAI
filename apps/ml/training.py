"""
Waste-image classifier training (PyTorch) -> ONNX export.

Transfer learning: an ImageNet-pretrained MobileNetV2 (weights in ml_models/pretrained, from the
pytorchcv project) is used as a frozen feature extractor; a new classifier head is trained on the
waste photos (default dataset: TrashNet, 6 classes). Frozen features are cached once per image
(original, flipped, brightness-jittered views), so training takes minutes on CPU.
Backbone + head are exported as ONE ONNX file, so the web app only needs onnxruntime (no torch).

Usable from the command line (manage.py train_waste_model) and from the admin page.
"""

import json, os, random, time
from pathlib import Path
import numpy as np
from PIL import Image

SIZE = 176
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)  # ImageNet statistics the backbone expects
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)
WEIGHTS = (
    Path(__file__).resolve().parents[2]
    / 'ml_models'
    / 'pretrained'
    / 'mobilenetv2_w1-0887-13a021bc.pth'
)


def load_dataset(root):
    """Read every image under root/<class>/*.jpg (centre-cropped square, resized to SIZE)."""
    root = Path(root)
    classes = sorted(d.name for d in root.iterdir() if d.is_dir())
    X, y = [], []
    for ci, c in enumerate(classes):
        for f in sorted((root / c).iterdir()):
            if f.suffix.lower() not in {'.jpg', '.jpeg', '.png'}:
                continue
            im = Image.open(f).convert('RGB')
            s = min(im.size)
            l, t = (im.width - s) // 2, (im.height - s) // 2
            X.append(
                np.asarray(
                    im.crop((l, t, l + s, t + s)).resize((SIZE, SIZE), Image.BILINEAR),
                    dtype=np.uint8,
                )
            )
            y.append(ci)
    if not X:
        raise RuntimeError(
            f'No training photos found under {root}. Put them in data/trashnet/<class>/.'
        )
    return np.stack(X), np.array(y), classes


def split(y, val_frac=0.2, seed=7):
    """Stratified split so every class appears in validation."""
    rng = random.Random(seed)
    tr, va = [], []
    for c in sorted(set(y.tolist())):
        idx = [i for i, v in enumerate(y) if v == c]
        rng.shuffle(idx)
        k = max(1, int(len(idx) * val_frac))
        va += idx[:k]
        tr += idx[k:]
    return np.array(tr), np.array(va)


def view(im, kind):
    """kind 0 original, 1 horizontal flip, 2 brightness/contrast jitter + vertical flip"""
    p = im.astype(np.float32) / 255
    if kind == 1:
        p = p[:, ::-1]
    if kind == 2:
        p = np.clip(
            (p[::-1] - 0.5) * random.uniform(0.8, 1.2) + 0.5 + random.uniform(-0.1, 0.1), 0, 1
        )
    return (p - MEAN) / STD


def backbone():
    import torch.nn as nn, torch
    from pytorchcv.models.mobilenetv2 import mobilenetv2_w1

    m = mobilenetv2_w1(pretrained=False)
    try:
        state = torch.load(WEIGHTS, map_location='cpu', weights_only=True)
    except TypeError:  # older PyTorch without the weights_only option
        state = torch.load(WEIGHTS, map_location='cpu')
    m.load_state_dict(state)
    layers = list(m.features.children())[:-1]  # drop the fixed 7x7 pool so any input size works
    return nn.Sequential(*layers, nn.AdaptiveAvgPool2d(1), nn.Flatten()).eval()


def features(bb, arr, bs=64):
    import torch

    out = []
    with torch.no_grad():
        for i in range(0, len(arr), bs):
            x = torch.from_numpy(np.ascontiguousarray(arr[i : i + bs].transpose(0, 3, 1, 2)))
            out.append(bb(x))
    return torch.cat(out)


def train(dataset_dir, out_dir, epochs=40, lr=2e-3, progress=None, seed=7):
    """Cache frozen features, train the head, keep the best validation epoch, export ONNX + meta.json."""
    import torch, torch.nn as nn

    torch.manual_seed(seed)
    random.seed(seed)
    np.random.seed(seed)
    torch.set_num_threads(os.cpu_count() or 2)
    t0 = time.time()
    X, y, classes = load_dataset(dataset_dir)
    tr, va = split(y)
    bb = backbone()
    Ftr = torch.cat(
        [features(bb, np.stack([view(X[i], k) for i in tr]).astype(np.float32)) for k in (0, 1, 2)]
    )
    ytr = torch.from_numpy(np.concatenate([y[tr]] * 3))
    Fva = features(bb, np.stack([view(X[i], 0) for i in va]).astype(np.float32))
    yva = torch.from_numpy(y[va])
    counts = np.bincount(y[tr], minlength=len(classes))
    w = torch.tensor(
        (counts.sum() / (len(classes) * np.maximum(counts, 1))) ** 0.5, dtype=torch.float32
    )
    head = nn.Sequential(
        nn.Dropout(0.3),
        nn.Linear(Ftr.shape[1], 256),
        nn.ReLU(),
        nn.Dropout(0.3),
        nn.Linear(256, len(classes)),
    )
    opt = torch.optim.AdamW(head.parameters(), lr=lr, weight_decay=1e-2)
    lossf = nn.CrossEntropyLoss(weight=w, label_smoothing=0.05)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, epochs)
    best, best_state, hist = -1, None, []
    for ep in range(1, epochs + 1):
        head.train()
        perm = torch.randperm(len(Ftr))
        tl = 0
        for s in range(0, len(perm), 128):
            ix = perm[s : s + 128]
            opt.zero_grad()
            l = lossf(head(Ftr[ix]), ytr[ix])
            l.backward()
            opt.step()
            tl += l.item() * len(ix)
        sched.step()
        head.eval()
        with torch.no_grad():
            pv = head(Fva).argmax(1)
        acc = (pv == yva).float().mean().item()
        rec = {'epoch': ep, 'loss': round(tl / len(Ftr), 4), 'val_acc': round(acc, 4)}
        hist.append(rec)
        if acc >= best:
            best, best_pred = acc, pv.numpy().copy()
            best_state = {k: v.clone() for k, v in head.state_dict().items()}
        if progress:
            progress(rec, epochs)
    head.load_state_dict(best_state)
    head.eval()
    n = len(classes)
    cm = np.zeros((n, n), int)
    for t, p in zip(y[va], best_pred):
        cm[t, p] += 1
    per = {
        classes[i]: {
            'precision': round(float(cm[i, i] / max(cm[:, i].sum(), 1)), 3),
            'recall': round(float(cm[i, i] / max(cm[i].sum(), 1)), 3),
            'support': int(cm[i].sum()),
        }
        for i in range(n)
    }
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    full = nn.Sequential(bb, head).eval()
    torch.onnx.export(
        full,
        torch.zeros(1, 3, SIZE, SIZE),
        str(out / 'waste_cnn.onnx'),
        input_names=['input'],
        output_names=['logits'],
        dynamic_axes={'input': {0: 'b'}, 'logits': {0: 'b'}},
        opset_version=17,
        dynamo=False,
    )
    meta = {
        'classes': classes,
        'size': SIZE,
        'mean': MEAN.tolist(),
        'std': STD.tolist(),
        'val_acc': round(best, 4),
        'epochs': epochs,
        'train_images': int(len(tr)),
        'val_images': int(len(va)),
        'confusion': cm.tolist(),
        'per_class': per,
        'history': hist,
        'seconds': round(time.time() - t0, 1),
        'dataset': str(dataset_dir),
        'backbone': 'MobileNetV2 x1.0 (ImageNet, frozen) + MLP head',
    }
    (out / 'meta.json').write_text(json.dumps(meta, indent=1))
    return meta


if __name__ == '__main__':
    import sys

    m = train(
        sys.argv[1],
        sys.argv[2],
        epochs=int(sys.argv[3]) if len(sys.argv) > 3 else 40,
        progress=lambda r, n: print(
            f"epoch {r['epoch']}/{n} loss {r['loss']} val_acc {r['val_acc']}", flush=True
        ),
    )
    print('best', m['val_acc'], m['per_class'], m['seconds'], 's')
