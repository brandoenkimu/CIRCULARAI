"""Scan API + pages and the admin model-training console."""

import json
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.files.base import ContentFile
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from rest_framework.decorators import api_view, throttle_classes, parser_classes
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from apps.core.audit import audit
from apps.core.permissions import role_required
from . import jobs, service
from .models import ModelVersion, ScanRecord


class ScanThrottle(UserRateThrottle):
    scope = 'scan'


@login_required
def scan_page(request):
    mv = service.active_model()
    return render(request, 'ml/scan.html', {'model': mv, 'recent': request.user.scans.all()[:6]})


@api_view(['POST'])
@throttle_classes([ScanThrottle])
@parser_classes([MultiPartParser])
def scan_api(request):
    """POST multipart: image (jpeg/png/webp, <=6 MB), optional kg and quality. Returns the class, confidence, heat map and recovery estimate."""
    f = request.FILES.get('image')
    if not f:
        return Response({'error': 'Attach a photo in the "image" field.'}, status=400)
    if f.size > 6 * 1024 * 1024:
        return Response({'error': 'Photo is larger than 6 MB.'}, status=413)
    data = f.read()
    try:
        r = service.classify(data)
    except ValueError as e:
        return Response({'error': str(e)}, status=400)
    except RuntimeError as e:
        return Response({'error': str(e)}, status=503)
    try:
        kg = float(request.data.get('kg', 1))
        q = float(request.data.get('quality', 0.8))
    except ValueError:
        kg, q = 1.0, 0.8
    kg = min(max(kg, 0.1), 50000)
    q = min(max(q, 0.3), 1)
    rec = ScanRecord(
        user=request.user,
        predicted=r['label'],
        confidence=r['confidence'],
        probs=r['probs'],
        est_kg=kg,
        model_id=r['model_id'],
    )
    rec.image.save(f'{request.user.pk}.jpg', ContentFile(data), save=True)
    audit(request._request, 'scan.classified', f"{r['label']} {r['confidence']:.2f}")
    return Response(
        {
            **r,
            'scan_id': rec.pk,
            'estimate': service.estimate(r['label'], kg, q),
            'low_confidence': r['confidence'] < 0.55,
        }
    )


@login_required
@require_POST
def scan_feedback(request, pk):
    """User says what the item really was. Saved into data/feedback/<class>/ so the next training run learns from it."""
    s = get_object_or_404(ScanRecord, pk=pk, user=request.user)
    label = request.POST.get('label', '')
    classes = (
        (service.active_model().meta or {}).get('classes', []) if service.active_model() else []
    )
    if label not in classes:
        return JsonResponse({'error': 'Unknown class'}, status=400)
    s.corrected = label
    s.save()
    try:  # best effort: a read-only host (Vercel) cannot keep the file, the corrected label is still saved
        d = settings.ML_FEEDBACK / label
        d.mkdir(parents=True, exist_ok=True)
        (d / f'scan{s.pk}.jpg').write_bytes(s.image.read())
    except OSError:
        pass
    audit(request, 'scan.feedback', f'#{s.pk}: {s.predicted} -> {label}')
    return JsonResponse({'ok': True})


# ---------- admin: model training console ----------
@role_required('admin')
def models_page(request):
    from pathlib import Path

    base = (
        sum(1 for _ in Path(settings.ML_DATASET).rglob('*.jpg'))
        if Path(settings.ML_DATASET).exists()
        else 0
    )
    fb = (
        sum(1 for _ in Path(settings.ML_FEEDBACK).rglob('*.jpg'))
        if Path(settings.ML_FEEDBACK).exists()
        else 0
    )
    return render(
        request,
        'ml/models.html',
        {
            'versions': ModelVersion.objects.all(),
            'base_n': base,
            'fb_n': fb,
            'training': ModelVersion.objects.filter(status='training').exists(),
        },
    )


@role_required('admin')
@require_POST
def train_start(request):
    if ModelVersion.objects.filter(status='training').exists():
        return redirect('models')
    try:
        ep = min(max(int(request.POST.get('epochs', 24)), 2), 80)
    except ValueError:
        ep = 24
    mv = ModelVersion.objects.create(
        name=f'CNN {ModelVersion.objects.count() + 1}', epochs=ep, started_by=request.user
    )
    audit(request, 'model.train_started', f'{mv.name}, {ep} epochs')
    jobs.start(mv.pk, ep)
    return redirect('models')


@role_required('admin')
def train_status(request):
    return JsonResponse(
        {
            'items': [
                {
                    'id': v.pk,
                    'status': v.status,
                    'progress': v.progress,
                    'epochs': v.epochs,
                    'val_acc': v.val_acc,
                    'log': v.log[-600:],
                }
                for v in ModelVersion.objects.all()[:5]
            ]
        }
    )


@role_required('admin')
@require_POST
def activate(request, pk):
    mv = get_object_or_404(ModelVersion, pk=pk, status='ready')
    ModelVersion.objects.update(active=False)
    mv.active = True
    mv.save()
    audit(request, 'model.activated', f'{mv.name} acc {mv.val_acc}')
    return redirect('models')


@role_required('admin', 'analyst')
def model_eval(request):
    """Evidence for the accuracy objective: held-out accuracy against the target, per-class scores and the confusion matrix."""
    mv = service.active_model()
    meta = mv.meta if mv else {}
    classes = meta.get('classes', [])
    matrix = meta.get('confusion', [])
    rows = []
    for i, name in enumerate(classes):
        tp = matrix[i][i] if matrix else 0
        support = sum(matrix[i]) if matrix else 0
        predicted = sum(r[i] for r in matrix) if matrix else 0
        precision = tp / predicted if predicted else 0
        recall = tp / support if support else 0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0
        top = max(matrix[i]) or 1 if matrix else 1
        cells = [
            {'n': n, 'shade': round(n / top, 2), 'diag': j == i} for j, n in enumerate(matrix[i])
        ]
        rows.append(
            {
                'name': name,
                'precision': round(precision, 3),
                'recall': round(recall, 3),
                'f1': round(f1, 3),
                'support': support,
                'cells': cells,
            }
        )
    macro = {
        key: round(sum(r[key] for r in rows) / len(rows), 3) if rows else 0
        for key in ('precision', 'recall', 'f1')
    }
    confusions = sorted(
        (
            (classes[i], classes[j], matrix[i][j])
            for i in range(len(classes))
            for j in range(len(classes))
            if i != j and matrix[i][j]
        ),
        key=lambda t: -t[2],
    )[:5]
    corrected = ScanRecord.objects.exclude(corrected='')
    wrong = sum(1 for s in corrected if s.corrected != s.predicted)
    target = settings.MODEL_TARGET_ACCURACY
    acc = meta.get('val_acc') or 0
    context = {
        'mv': mv,
        'meta': meta,
        'classes': classes,
        'rows': rows,
        'macro': macro,
        'confusions': confusions,
        'target': target,
        'acc': acc,
        'met': acc >= target,
        'field': {'n': corrected.count(), 'wrong': wrong},
        'history': meta.get('history', [])[-12:],
    }
    return render(request, 'ml/eval.html', context)
