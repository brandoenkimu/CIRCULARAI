"""The hiring pipeline in one place: check the CV, tell HR, email the applicant what happens next.

Used by the website and the mobile staff API so both behave the same.
"""

import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.accounts.emails import build
from apps.accounts.recovery import mail_ok
from apps.core.audit import notify

from . import cvcheck
from .models import Application

log = logging.getLogger(__name__)
U = get_user_model()

AUTO_SHORTLIST_SCORE = getattr(settings, 'HR_AUTO_SHORTLIST_SCORE', 75)  # set to 101 to turn auto-shortlisting off


def track_url(app):
    return f'{settings.SITE_URL}/careers/status/{app.token}/'


def run_check(app, upload=None):
    """Read the CV (the new upload, or the saved file) and store the verdict on the application."""
    text, problem = '', ''
    if upload is not None:
        text, problem = cvcheck.extract_text(upload)
    elif app.cv_file:
        try:
            with app.cv_file.open('rb') as fh:
                from django.core.files.base import ContentFile

                data = ContentFile(fh.read(), name=app.cv_file.name)
                data.size = len(data)
                text, problem = cvcheck.extract_text(data)
        except Exception:
            problem = 'The saved CV could not be opened.'
    elif app.cv_link:
        problem = 'Only a link was given, so the CV could not be read. A human should open the link.'
    rep = cvcheck.analyse(text, name=app.name, email=app.email, job=app.job, problem=problem)
    dup = (
        Application.objects.filter(cv_hash=rep['hash']).exclude(pk=app.pk).exclude(email=app.email).exists()
        if rep.get('hash')
        else False
    )
    if dup:
        rep['flags'].append('The same CV text was already submitted by a different email address.')
        if rep['verdict'] == 'valid':
            rep['verdict'] = 'review'
    if app.cv_link and not text and not problem:
        pass
    app.ai_score, app.ai_verdict, app.ai_report, app.cv_hash = rep['score'], rep['verdict'], rep, rep.get('hash', '')
    if app.cv_link and not app.cv_file and rep['verdict'] == 'invalid':
        app.ai_verdict = 'review'  # a link we cannot open is not proof of a bad CV
    app.save(update_fields=['ai_score', 'ai_verdict', 'ai_report', 'cv_hash'])
    return rep


def _mail(app, subject, heading, lines, button_label='Track my application', footnote=''):
    text, html = build(heading, lines, button=track_url(app), button_label=button_label, footnote=footnote)
    return mail_ok(app.email, subject, text, html)


def on_applied(app):
    """Called right after someone applies: confirm by email, tell HR, shortlist automatically when the CV is strong."""
    _mail(
        app,
        f'We received your application: {app.job.title}',
        'Application received',
        [
            f'Hi {app.name.split()[0]},',
            f'Thank you for applying for {app.job.title} at CircularAI. We have your details and CV.',
            'What happens next: our team reads every application, usually within a few days. '
            'You will get an email here as soon as your status changes. You can also follow it at any time with the button below.',
        ],
    )
    for hr in U.objects.filter(role__in=['hr', 'admin'], is_active=True):
        label = {'valid': 'valid CV', 'review': 'CV needs a look', 'invalid': 'CV not valid', 'pending': 'not checked'}[app.ai_verdict]
        notify(hr, 'New job application', f'{app.name} for {app.job.title}: {label} ({app.ai_score}/100)', f'/hr/applications/{app.pk}/')
    if app.ai_verdict == 'invalid':
        _mail(
            app,
            'Please upload a valid CV',
            'We could not read your CV',
            [
                f'Hi {app.name.split()[0]},',
                'The file you uploaded does not look like a complete CV (' + (app.ai_report.get('flags') or ['not enough readable text'])[0].rstrip('.') + ').',
                'Please upload a PDF or Word CV with your education, experience and skills. Use the button below, then choose "Upload a new CV".',
            ],
            button_label='Upload a new CV',
        )
    elif app.ai_verdict == 'valid' and (app.ai_score or 0) >= AUTO_SHORTLIST_SCORE and app.status == 'new':
        change_status(app, 'shortlisted', by='CircularAI (automatic)', note='Strong CV, shortlisted automatically')


NEXT = {
    'shortlisted': (
        'You have been shortlisted',
        ['Good news: your application stood out and you are on our shortlist.'],
        'Next step: we will email you an interview date and time. Keep an eye on your inbox and phone, and reply quickly so we can book you in.',
    ),
    'interview': (
        'Interview invitation',
        ['We would like to meet you for an interview.'],
        'Next step: confirm you can attend by replying to this email. Bring or have ready your ID and certificates, and be ready to talk about the projects in your CV.',
    ),
    'offered': (
        'We would like to offer you the job',
        ['Congratulations, we would like to offer you the position.'],
        'Next step: HR will email your offer details. When you accept, we create your staff account and send a link where you choose your password.',
    ),
    'rejected': (
        'Update on your application',
        ['Thank you for the time you put into applying. After careful review we will not take your application further for this position.'],
        'We keep strong CVs on file, so please apply again when a new role opens on our careers page.',
    ),
}


def change_status(app, status, by='', note='', interview_at=None, interview_where=''):
    """Move an application to a new stage and email the applicant what to do next."""
    app.status = status
    fields = ['status']
    if note:
        app.notes = note[:300]
        fields.append('notes')
    if interview_at is not None:
        app.interview_at = interview_at
        fields.append('interview_at')
    if interview_where:
        app.interview_where = interview_where[:200]
        fields.append('interview_where')
    app.save(update_fields=fields)
    if status not in NEXT:
        return False
    heading, lines, nxt = NEXT[status]
    body = [f'Hi {app.name.split()[0]},', f'{app.job.title}: ' + lines[0]]
    if status == 'interview' and app.interview_at:
        when = timezone.localtime(app.interview_at).strftime('%A %d %B %Y at %H:%M')
        body.append(f'Date and time: {when} (Nairobi time).')
        if app.interview_where:
            body.append(f'Where: {app.interview_where}')
    if note and status in ('interview', 'offered', 'shortlisted'):
        body.append(f'Message from our team: {note}')
    body.append(nxt)
    return _mail(app, f'{heading}: {app.job.title}', heading, body)


STEPS = [
    ('new', 'Application received'),
    ('shortlisted', 'Shortlisted'),
    ('interview', 'Interview'),
    ('offered', 'Offer'),
    ('hired', 'Hired'),
]
ORDER = [k for k, _ in STEPS]


def timeline(app):
    """For the tracking page: each stage marked done, current or waiting."""
    if app.status == 'rejected':
        return [{'label': 'Application received', 'state': 'done'}, {'label': 'Not taken forward', 'state': 'stop'}]
    cur = ORDER.index(app.status) if app.status in ORDER else 0
    return [{'label': l, 'state': 'done' if i < cur else 'now' if i == cur else 'wait'} for i, (k, l) in enumerate(STEPS)]


def next_text(app):
    if app.status in NEXT:
        return NEXT[app.status][2]
    if app.status == 'hired':
        return 'Welcome to CircularAI. Check your email for the link where you choose your password.'
    return 'We are reading your application. You will get an email as soon as your status changes.'
