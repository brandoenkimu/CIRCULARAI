"""Usability (SUS) and requirements surveys, plus the analyst's results page and CSV export."""

import csv
from collections import Counter
from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import redirect, render
from apps.core.audit import audit
from apps.core.permissions import role_required
from apps.core.ratelimit import limit
from .models import SurveyResponse

SUS_ITEMS = [
    'I think that I would like to use this system frequently.',
    'I found the system unnecessarily complex.',
    'I thought the system was easy to use.',
    'I think that I would need the support of a technical person to be able to use this system.',
    'I found the various functions in this system were well integrated.',
    'I thought there was too much inconsistency in this system.',
    'I would imagine that most people would learn to use this system very quickly.',
    'I found the system very cumbersome to use.',
    'I felt very confident using the system.',
    'I needed to learn a lot of things before I could get going with this system.',
]
SUS_TASKS = [
    ('scan', 'Scan an item'),
    ('list', 'Create a listing'),
    ('pay', 'Pay for an order'),
    ('track', 'Track a pickup'),
    ('chat', 'Send a message'),
]
REQ_PROBLEMS = [
    ('buyers', 'Finding buyers'),
    ('price', 'Knowing a fair price'),
    ('transport', 'Transport and collection'),
    ('sorting', 'Sorting the waste'),
    ('payments', 'Getting paid safely'),
    ('trust', 'Trusting the other side'),
]
REQ_FEATURES = [
    ('scan', 'Scan a photo to identify waste'),
    ('estimate', 'Price and recovery estimate'),
    ('tracking', 'Live pickup tracking'),
    ('mpesa', 'M-Pesa payments'),
    ('sms', 'SMS or WhatsApp alerts'),
    ('swahili', 'Swahili language'),
    ('app', 'Mobile app'),
]
REQ_ROLES = [
    ('generator', 'Waste generator'),
    ('collector', 'Collector'),
    ('recycler', 'Recycler or buyer'),
    ('firm', 'Manufacturing firm'),
    ('other', 'Other'),
]


def sus_score(answers):
    """Standard SUS scoring: odd items score-1, even items 5-score, total x 2.5 (0 to 100)."""
    total = 0
    for i in range(10):
        value = int(answers[f'q{i + 1}'])
        total += value - 1 if i % 2 == 0 else 5 - value
    return total * 2.5


def sus_grade(score):
    for floor, label in ((80.3, 'Excellent'), (68, 'Good'), (51, 'Okay'), (0, 'Poor')):
        if score >= floor:
            return label


@limit('survey', 10, 3600)
def survey(request, kind):
    if kind not in ('sus', 'req'):
        return redirect('home')
    if kind == 'sus' and not request.user.is_authenticated:
        return redirect(f'/login/?next=/survey/sus/')
    if request.method == 'POST':
        if request.POST.get('website'):  # honeypot
            return redirect('home')
        answers = {}
        try:
            if kind == 'sus':
                for i in range(1, 11):
                    value = int(request.POST[f'q{i}'])
                    if not 1 <= value <= 5:
                        raise ValueError
                    answers[f'q{i}'] = value
                answers['tasks'] = [t for t, _ in SUS_TASKS if t in request.POST.getlist('tasks')]
                answers['comment'] = request.POST.get('comment', '')[:600]
                score = sus_score(answers)
            else:
                answers = {
                    'role': request.POST.get('role', 'other'),
                    'area': request.POST.get('area', '')[:60],
                    'problem': [p for p, _ in REQ_PROBLEMS if p in request.POST.getlist('problem')],
                    'features': [
                        f for f, _ in REQ_FEATURES if f in request.POST.getlist('features')
                    ],
                    'smartphone': request.POST.get('smartphone', ''),
                    'would_pay': request.POST.get('would_pay', ''),
                    'comment': request.POST.get('comment', '')[:800],
                }
                score = None
        except (KeyError, ValueError):
            messages.error(request, 'Please answer every question.')
            return redirect('survey', kind=kind)
        who = request.user if request.user.is_authenticated else None
        SurveyResponse.objects.create(
            kind=kind,
            user=who,
            role=getattr(who, 'role', answers.get('role', '')),
            answers=answers,
            score=score,
        )
        messages.success(request, 'Thank you. Your answers were saved.')
        return redirect('home')
    return render(
        request,
        'core/survey.html',
        {
            'kind': kind,
            'items': list(enumerate(SUS_ITEMS, 1)),
            'tasks': SUS_TASKS,
            'problems': REQ_PROBLEMS,
            'features': REQ_FEATURES,
            'roles': REQ_ROLES,
        },
    )


@role_required('admin', 'analyst')
def survey_results(request):
    sus = list(SurveyResponse.objects.filter(kind='sus'))
    req = list(SurveyResponse.objects.filter(kind='req'))
    if request.GET.get('csv') in ('sus', 'req'):
        kind = request.GET['csv']
        out = HttpResponse(content_type='text/csv')
        out['Content-Disposition'] = f'attachment; filename="survey-{kind}.csv"'
        writer = csv.writer(out)
        rows = sus if kind == 'sus' else req
        keys = sorted({k for r in rows for k in r.answers})
        writer.writerow(['date', 'role', 'score'] + keys)
        for r in rows:
            writer.writerow(
                [r.created.date(), r.role, r.score] + [str(r.answers.get(k, '')) for k in keys]
            )
        audit(request, 'survey.exported', kind)
        return out
    scores = [r.score for r in sus]
    mean = round(sum(scores) / len(scores), 1) if scores else None
    by_role = {}
    for r in sus:
        by_role.setdefault(r.role, []).append(r.score)
    per_item = [
        {
            'text': text,
            'mean': round(sum(r.answers[f'q{i}'] for r in sus) / len(sus), 2) if sus else None,
        }
        for i, text in enumerate(SUS_ITEMS, 1)
    ]
    counts = lambda key: Counter(v for r in req for v in (r.answers.get(key) or []))
    context = {
        'sus_n': len(sus),
        'sus_mean': mean,
        'sus_grade': sus_grade(mean) if mean is not None else '',
        'sus_roles': [(k, round(sum(v) / len(v), 1), len(v)) for k, v in sorted(by_role.items())],
        'per_item': per_item,
        'req_n': len(req),
        'problems': [(l, counts('problem')[k]) for k, l in REQ_PROBLEMS],
        'features': [(l, counts('features')[k]) for k, l in REQ_FEATURES],
        'req_roles': Counter(r.answers.get('role') for r in req).most_common(),
        'would_pay': Counter(r.answers.get('would_pay') for r in req).most_common(),
        'smartphone': Counter(r.answers.get('smartphone') for r in req).most_common(),
        'comments': [r.answers['comment'] for r in req + sus if r.answers.get('comment')][:20],
    }
    return render(request, 'core/survey_results.html', context)
