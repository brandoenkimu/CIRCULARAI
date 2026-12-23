"""Staff portal (attendance, payslips), HR tools (staff, payroll, hiring) and the public careers pages."""

import csv
from apps.core.paging import paginate
from datetime import date
from decimal import Decimal
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from apps.accounts.models import STAFF_ROLES
from apps.accounts.recovery import send_invite
from apps.core.audit import audit, notify
from apps.core.permissions import role_required
from apps.core.ratelimit import limit
from .forms import (
    ApplicationForm,
    JobForm,
    PayslipForm,
    StaffCreateForm,
    StaffProfileForm,
)
from . import hiring
from .models import Application, Attendance, JobPosting, Payslip, StaffProfile

U = get_user_model()
hr_only = role_required('hr', 'admin')

# What each staff role can open from their portal (name shown, url name, short help).
TOOLS = {
    'support': [
        ('Tickets', 'tickets', 'Answer customer problems'),
        ('Disputes', 'admin-disputes', 'Review order disputes'),
    ],
    'developer': [
        ('Error tracker', 'admin-errors', 'Failures and stack traces'),
        ('Fault tolerance', 'admin-health', 'Service health checks'),
    ],
    'maintenance': [('Fault tolerance', 'admin-health', 'Service health checks')],
    'analyst': [
        ('Analytics', 'admin-analytics', 'Trends and clusters'),
        ('Data warehouse', 'admin-warehouse', 'OLAP cube and ETL'),
        ('Model evaluation', 'model-eval', 'Classifier accuracy and confusion matrix'),
        ('Survey results', 'survey-results', 'Usability (SUS) and requirements'),
    ],
    'hr': [
        ('Staff', 'hr-staff', 'Profiles and new hires'),
        ('Attendance', 'hr-attendance', 'Who was in, late days, hours'),
        ('Payroll', 'hr-payroll', 'Payslips for the month'),
        ('Jobs', 'hr-jobs', 'Open positions'),
        ('Applications', 'hr-applications', 'Candidates'),
    ],
    'admin': [
        ('Staff', 'hr-staff', 'Profiles and new hires'),
        ('Attendance', 'hr-attendance', 'Who was in, late days, hours'),
        ('Payroll', 'hr-payroll', 'Payslips for the month'),
        ('Jobs', 'hr-jobs', 'Open positions'),
        ('Applications', 'hr-applications', 'Candidates'),
    ],
}


def _profile(user):
    """Every staff member has a profile; create a blank one the first time it is needed."""
    return StaffProfile.objects.get_or_create(
        user=user,
        defaults={'job_title': user.get_role_display(), 'hire_date': timezone.localdate()},
    )[0]


def _month(request):
    """?month=YYYY-MM as the first day of that month (defaults to this month)."""
    raw = request.GET.get('month') or request.POST.get('month') or ''
    try:
        y, m = (int(p) for p in raw.split('-'))
        return date(y, m, 1)
    except (ValueError, TypeError):
        today = timezone.localdate()
        return today.replace(day=1)


def _staff_only(request):
    if request.user.role not in STAFF_ROLES:
        raise PermissionDenied


# ------------------------------------------------------------------ portal


@login_required
def portal(request):
    _staff_only(request)
    profile = _profile(request.user)
    today = timezone.localdate()
    month_start = today.replace(day=1)
    days = Attendance.objects.filter(user=request.user, day__gte=month_start)
    context = {
        'profile': profile,
        'today': Attendance.objects.filter(user=request.user, day=today).first(),
        'days': days[:31],
        'month_hours': round(sum(d.hours for d in days), 1),
        'late_days': sum(1 for d in days if d.late),
        'slips': Payslip.objects.filter(user=request.user, status__in=['approved', 'paid'])[:3],
        'tools': TOOLS.get(request.user.role, []),
    }
    return render(request, 'staff/portal.html', context)


@login_required
@require_POST
@limit('clock', 10, 60)
def clock(request):
    """One tap to clock in, one tap to clock out. One record per person per day."""
    _staff_only(request)
    record = Attendance.objects.filter(user=request.user, day=timezone.localdate()).first()
    if record is None:
        Attendance.objects.create(user=request.user)
        messages.success(request, 'Clocked in. Have a good day.')
    elif record.clock_out is None:
        record.clock_out = timezone.now()
        record.save(update_fields=['clock_out'])
        messages.success(request, f'Clocked out. You worked {record.hours} hours today.')
    else:
        messages.info(request, 'You have already clocked out for today.')
    return redirect('staff-portal')


@login_required
def my_payslips(request):
    _staff_only(request)
    slips = Payslip.objects.filter(user=request.user, status__in=['approved', 'paid'])
    return render(request, 'staff/payslips.html', {'slips': slips})


@login_required
def payslip_view(request, pk):
    """A printable payslip. Only its owner (once approved) and HR/admin can open it."""
    slip = get_object_or_404(Payslip.objects.select_related('user__staff_profile'), pk=pk)
    is_hr = request.user.role in ('hr', 'admin')
    if not is_hr and (slip.user_id != request.user.pk or slip.status == 'draft'):
        raise PermissionDenied
    audit(request, 'payslip.viewed', f'#{slip.pk} {slip.user.email} {slip.period:%Y-%m}')
    return render(request, 'staff/payslip.html', {'slip': slip, 'profile': _profile(slip.user)})


# ------------------------------------------------------------------ HR: staff


@hr_only
def hr_staff(request):
    form = StaffCreateForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        d = form.cleaned_data
        user = U.objects.create_user(
            d['email'], None, name=d['name'], role=d['role'], email_verified=True
        )
        user.set_unusable_password()
        user.save()
        StaffProfile.objects.create(
            user=user,
            job_title=d['job_title'] or user.get_role_display(),
            monthly_salary=d['monthly_salary'],
        )
        audit(request, 'hr.staff_added', f'{user.email} as {user.role}')
        sent = send_invite(user, request.user.name)
        messages.success(
            request,
            (
                f'{user.name} added. An invitation was emailed.'
                if sent
                else f'{user.name} added, but the email could not be sent. Fix email settings, then use "Send reset link" in Console > Users.'
            ),
        )
        return redirect('hr-staff')
    profiles = StaffProfile.objects.select_related('user')
    for role in STAFF_ROLES:
        for user in U.objects.filter(role=role):
            _profile(user)
    return render(
        request,
        'staff/hr_staff.html',
        {'form': form, 'profiles': profiles.order_by('user__role', 'user__name')},
    )


@hr_only
def hr_staff_edit(request, pk):
    profile = get_object_or_404(StaffProfile.objects.select_related('user'), pk=pk)
    own = profile.user_id == request.user.pk
    if own and request.user.role != 'admin':
        raise PermissionDenied  # nobody sets their own pay
    form = StaffProfileForm(request.POST or None, instance=profile)
    if request.method == 'POST' and form.is_valid():
        saved = form.save()
        profile.user.is_active = saved.status == 'active'
        profile.user.save(update_fields=['is_active'])
        audit(request, 'hr.staff_updated', f'{profile.user.email} salary {saved.monthly_salary}')
        messages.success(request, 'Profile saved.')
        return redirect('hr-staff')
    return render(
        request, 'staff/form.html', {'form': form, 'title': profile.user.name, 'back': 'hr-staff'}
    )


@hr_only
def hr_attendance(request):
    month = _month(request)
    nxt = date(month.year + (month.month == 12), month.month % 12 + 1, 1)
    rows = (
        Attendance.objects.filter(day__gte=month, day__lt=nxt)
        .values('user__name', 'user__role')
        .annotate(days=Count('id'))
        .order_by('user__name')
    )
    detail = list(Attendance.objects.filter(day__gte=month, day__lt=nxt).select_related('user'))
    late = {}
    hours = {}
    for rec in detail:
        late[rec.user.name] = late.get(rec.user.name, 0) + (1 if rec.late else 0)
        hours[rec.user.name] = hours.get(rec.user.name, 0) + rec.hours
    summary = [
        {
            'name': r['user__name'],
            'role': r['user__role'],
            'days': r['days'],
            'late': late.get(r['user__name'], 0),
            'hours': round(hours.get(r['user__name'], 0), 1),
        }
        for r in rows
    ]
    if request.GET.get('csv'):
        out = HttpResponse(content_type='text/csv')
        out['Content-Disposition'] = f'attachment; filename="attendance-{month:%Y-%m}.csv"'
        writer = csv.writer(out)
        writer.writerow(['Name', 'Role', 'Days present', 'Late days', 'Hours'])
        writer.writerows(
            [[s['name'], s['role'], s['days'], s['late'], s['hours']] for s in summary]
        )
        audit(request, 'hr.attendance_exported', f'{month:%Y-%m}')
        return out
    return render(
        request,
        'staff/hr_attendance.html',
        {'summary': summary, 'month': month, 'recent': detail[:60]},
    )


# ------------------------------------------------------------------ HR: payroll


@hr_only
def hr_payroll(request):
    month = _month(request)
    if request.method == 'POST' and request.POST.get('generate'):
        made = 0
        for profile in StaffProfile.objects.filter(status='active').select_related('user'):
            _, created = Payslip.objects.get_or_create(
                user=profile.user,
                period=month,
                defaults={'basic': profile.monthly_salary, 'created_by': request.user},
            )
            made += created
        audit(request, 'payroll.generated', f'{month:%Y-%m}: {made} draft payslips')
        messages.success(request, f'{made} draft payslip(s) created for {month:%B %Y}.')
        return redirect(f'{request.path}?month={month:%Y-%m}')
    slips = Payslip.objects.filter(period=month).select_related('user')
    totals = slips.aggregate(n=Count('id'))
    net_total = sum((s.net for s in slips), Decimal('0'))
    return render(
        request,
        'staff/hr_payroll.html',
        {'slips': slips, 'month': month, 'count': totals['n'], 'net_total': net_total},
    )


@hr_only
def hr_payslip_edit(request, pk):
    """Edit a draft, approve it, then record the payment. Paid payslips are locked."""
    slip = get_object_or_404(Payslip.objects.select_related('user'), pk=pk)
    own = slip.user_id == request.user.pk
    if request.method == 'POST' and request.POST.get('action'):
        action = request.POST['action']
        if own:
            raise PermissionDenied  # separation of duties: HR cannot approve or pay their own slip
        if action == 'approve' and slip.status == 'draft':
            slip.status = 'approved'
            slip.save(update_fields=['status'])
            notify(
                slip.user,
                'Your payslip is ready',
                f'{slip.period:%B %Y}',
                f'/staff/payslips/{slip.pk}/',
            )
            audit(request, 'payroll.approved', f'#{slip.pk} {slip.user.email} {slip.period:%Y-%m}')
        elif action == 'pay' and slip.status == 'approved':
            ref = request.POST.get('reference', '').strip()
            if len(ref) < 6:
                messages.error(
                    request, 'Enter the M-Pesa or bank reference (at least 6 characters).'
                )
                return redirect('hr-payslip', pk=slip.pk)
            slip.status, slip.reference, slip.paid_at = 'paid', ref[:40], timezone.now()
            slip.save(update_fields=['status', 'reference', 'paid_at'])
            audit(
                request,
                'payroll.paid',
                f'#{slip.pk} {slip.user.email} net {slip.net} ref {ref[:40]}',
            )
        return redirect(f'/hr/payroll/?month={slip.period:%Y-%m}')
    if slip.status != 'draft':
        return render(
            request,
            'staff/payslip.html',
            {'slip': slip, 'profile': _profile(slip.user), 'hr': True, 'own': own},
        )
    form = PayslipForm(request.POST or None, instance=slip)
    if request.method == 'POST' and form.is_valid():
        if own:
            raise PermissionDenied
        form.save()
        audit(request, 'payroll.edited', f'#{slip.pk} {slip.user.email}')
        messages.success(request, 'Payslip saved.')
        return redirect('hr-payslip', pk=slip.pk)
    return render(
        request,
        'staff/form.html',
        {
            'form': form,
            'title': f'Payslip: {slip.user.name}, {slip.period:%B %Y}',
            'back': 'hr-payroll',
        },
    )


# ------------------------------------------------------------------ hiring


@hr_only
def hr_jobs(request):
    form = JobForm(request.POST or None)
    if request.method == 'POST' and request.POST.get('close'):
        JobPosting.objects.filter(pk=request.POST['close']).update(status='closed')
        audit(request, 'hr.job_closed', request.POST['close'])
        return redirect('hr-jobs')
    if request.method == 'POST' and form.is_valid():
        job = form.save()
        audit(request, 'hr.job_posted', job.title)
        messages.success(request, 'Position published on the careers page.')
        return redirect('hr-jobs')
    jobs = JobPosting.objects.annotate(n=Count('applications'))
    return render(request, 'staff/hr_jobs.html', {'form': form, 'jobs': jobs})


@hr_only
def hr_applications(request):
    if request.method == 'POST':
        app = get_object_or_404(
            Application.objects.select_related('job'), pk=request.POST.get('id')
        )
        action = request.POST.get('action', '')
        if action == 'hire':
            if U.objects.filter(email=app.email.lower()).exists():
                messages.error(request, 'That email already has an account.')
                return redirect('hr-applications')
            user = U.objects.create_user(
                app.email, None, name=app.name, role=app.job.role, phone='', email_verified=True
            )
            user.set_unusable_password()
            user.save()
            StaffProfile.objects.create(
                user=user,
                job_title=app.job.title,
                department=app.job.department,
                employment_type=app.job.employment_type,
            )
            app.status = 'hired'
            app.save(update_fields=['status'])
            audit(request, 'hr.hired', f'{app.email} as {app.job.role}')
            sent = send_invite(user, request.user.name)
            messages.success(
                request,
                (
                    f'{app.name} hired. An invitation to set a password was emailed.'
                    if sent
                    else f'{app.name} hired, but the invitation email could not be sent.'
                ),
            )
        elif action in dict(Application.STATUS) and action != 'hired':
            when = _parse_when(request.POST.get('interview_at', ''))
            sent = hiring.change_status(
                app, action, note=request.POST.get('notes', ''), interview_at=when,
                interview_where=request.POST.get('interview_where', ''),
            )
            audit(request, 'hr.application_status', f'{app.email} -> {action}')
            if action in hiring.NEXT:
                messages.success(request, f'{app.name} moved to {action}. ' + ('The applicant was emailed.' if sent else 'The email could not be sent.'))
        nxt = request.POST.get('next', '')
        if nxt.startswith('/hr/applications/'):
            return redirect(nxt)
        return redirect('hr-applications')
    qs = Application.objects.select_related('job')
    if request.GET.get('job', '').isdigit():
        qs = qs.filter(job_id=int(request.GET['job']))
    if request.GET.get('status') in dict(Application.STATUS):
        qs = qs.filter(status=request.GET['status'])
    if request.GET.get('ai') in dict(Application.AI):
        qs = qs.filter(ai_verdict=request.GET['ai'])
    if request.GET.get('sort') == 'ai':
        qs = qs.order_by('-ai_score', '-created')
    return render(
        request,
        'staff/hr_applications.html',
        {'apps': paginate(request, qs, 25), 'statuses': Application.STATUS, 'jobs': JobPosting.objects.all(), 'ai_choices': Application.AI},
    )


def careers(request):
    jobs = [j for j in JobPosting.objects.filter(status='open') if j.accepting]
    return render(request, 'staff/careers.html', {'jobs': jobs})


def _parse_when(raw):
    from datetime import datetime

    try:
        return timezone.make_aware(datetime.strptime(raw.strip(), '%Y-%m-%dT%H:%M')) if raw.strip() else None
    except ValueError:
        return None


@hr_only
def hr_application(request, pk):
    """One candidate: the CV check in full, the CV itself, and the next step (with the email it sends)."""
    app = get_object_or_404(Application.objects.select_related('job'), pk=pk)
    return render(
        request,
        'staff/hr_application.html',
        {
            'a': app,
            'rep': app.ai_report or {},
            'statuses': [(v, l) for v, l in Application.STATUS if v != 'hired'],
            'can_hire': app.status != 'hired',
            'timeline': hiring.timeline(app),
        },
    )


@hr_only
def hr_cv(request, pk):
    """Opens the uploaded CV for HR only (the storage link itself is never shown on a public page)."""
    from django.http import FileResponse, Http404

    app = get_object_or_404(Application, pk=pk)
    if not app.cv_file:
        raise Http404
    audit(request, 'hr.cv_opened', app.email)
    try:
        fh = app.cv_file.open('rb')
    except Exception:
        raise Http404
    name = app.cv_file.name.rpartition('/')[2]
    resp = FileResponse(fh, as_attachment=False, filename=f'CV-{app.name.replace(" ", "_")}.{name.rpartition(".")[2]}')
    resp['Cache-Control'] = 'private, no-store'
    return resp


def careers(request):
    jobs = [j for j in JobPosting.objects.filter(status='open') if j.accepting]
    return render(request, 'staff/careers.html', {'jobs': jobs})


@limit('apply', 5, 3600)
def job_detail(request, pk):
    job = get_object_or_404(JobPosting, pk=pk, status='open')
    form = ApplicationForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and job.accepting and form.is_valid():
        email = form.cleaned_data['email'].lower()
        if Application.objects.filter(job=job, email=email).exists():
            messages.info(request, 'You have already applied for this position. Use the link in your email to follow it.')
            return redirect('job-detail', pk=job.pk)
        app = form.save(commit=False)
        app.job, app.email = job, email
        upload = form.cleaned_data.get('cv_file')
        app.save()
        hiring.run_check(app, upload)
        hiring.on_applied(app)
        return redirect('application-track', token=app.token)
    return render(request, 'staff/job_detail.html', {'job': job, 'form': form, 'errors_step': _error_step(form)})


def _error_step(form):
    """Which wizard step holds the first mistake, so the page opens there."""
    if not form.is_bound or not form.errors:
        return 1
    one = {'name', 'email', 'phone', 'education', 'years_experience'}
    two = {'skills', 'portfolio', 'cv_file', 'cv_link'}
    bad = set(form.errors)
    return 1 if bad & one else 2 if bad & two else 3


@limit('track', 40, 3600)
def application_track(request, token):
    """The applicant's own page (the link is in their emails): stage, next steps, and a way to replace the CV."""
    app = get_object_or_404(Application.objects.select_related('job'), token=token)
    if request.method == 'POST' and request.FILES.get('cv_file') and app.status in ('new', 'shortlisted'):
        from . import cvcheck

        up = request.FILES['cv_file']
        text, problem = cvcheck.extract_text(up)
        if problem:
            messages.error(request, problem)
        else:
            app.cv_file = up
            app.save(update_fields=['cv_file'])
            rep = hiring.run_check(app, up)
            messages.success(request, 'Thank you, your new CV was received.' if rep['verdict'] != 'invalid' else 'We received it, but it still does not look like a full CV. Add your education, experience and skills.')
            for hr in U.objects.filter(role__in=['hr', 'admin'], is_active=True):
                notify(hr, 'CV replaced', f'{app.name} uploaded a new CV ({app.ai_score}/100)', f'/hr/applications/{app.pk}/')
        return redirect('application-track', token=token)
    return render(
        request,
        'staff/application_track.html',
        {'a': app, 'timeline': hiring.timeline(app), 'next': hiring.next_text(app), 'bad_cv': app.ai_verdict == 'invalid'},
    )
