"""Staff side of the mobile API: emailed-code sign-in, staff portal, HR, support and the admin console.

Staff tokens are separate from member tokens (see core._bearer), expire after 12 hours and are only
issued after the emailed one-time code, exactly like the website. Every endpoint checks the role, and
the changes that matter are written to the audit log.
"""

import hashlib
import secrets
import time
from datetime import date
from decimal import Decimal
from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.core.cache import cache
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from apps.accounts.models import STAFF_ROLES, LoginAttempt
from apps.accounts.emails import build
from apps.accounts.recovery import mail_ok, send_invite
from apps.chat.models import Ticket
from apps.core import analytics
from apps.core.audit import audit, broadcast, notify, verify_chain
from apps.core.models import AuditLog, ErrorEvent, SurveyResponse, WarehouseFact
from apps.firms.models import Firm
from apps.logistics import dispatch
from apps.logistics.models import CollectorProfile, Pickup
from apps.marketplace.models import Listing, Order
from apps.ml.models import ModelVersion, ScanRecord
from apps.payments import daraja, ledger
from apps.payments.models import Transaction
from apps.staff.models import Application, Attendance, JobPosting, Payslip, StaffProfile
from apps.trust.models import Dispute
from . import ser
from .core import data, endpoint, err
from .models import ApiToken

U = get_user_model()
STAFF_TOKEN_HOURS = 12
CODE_SECONDS = 300
HR = ('hr', 'admin')

# What each role can open from the staff home screen (key = screen the app shows).
TOOLS = {
    'support': ['tickets', 'disputes', 'social', 'community', 'chat'],
    'developer': ['errors', 'health', 'social', 'community', 'chat'],
    'maintenance': ['health', 'social', 'community', 'chat'],
    'analyst': ['analytics', 'adoption', 'warehouse', 'mining', 'model_eval', 'surveys', 'social', 'community', 'chat'],
    'hr': ['hr_people', 'hr_attendance', 'hr_payroll', 'hr_jobs', 'hr_applications', 'social', 'community', 'chat'],
    'admin': [
        'overview',
        'users',
        'announce',
        'hr_people',
        'hr_attendance',
        'hr_payroll',
        'hr_jobs',
        'hr_applications',
        'tickets',
        'disputes',
        'payments',
        'firms',
        'dispatch',
        'models',
        'model_eval',
        'analytics',
        'adoption',
        'warehouse',
        'mining',
        'surveys',
        'audit',
        'errors',
        'health',
        'system',
        'social',
        'community',
        'chat',
    ],
}


def _paged(request, qs, per=25):
    """?page=1&per=25 -> (rows, meta). Works on querysets and lists; meta is merged into the JSON answer."""
    try:
        per = min(max(int(request.GET.get('per', per)), 5), 100)
        page = max(int(request.GET.get('page', 1)), 1)
    except ValueError:
        per, page = 25, 1
    total = qs.count() if hasattr(qs, 'count') and not isinstance(qs, list) else len(qs)
    rows = list(qs[(page - 1) * per : page * per])
    return rows, {'page': page, 'per': per, 'total': total, 'has_more': page * per < total}


def f(x):
    return float(x or 0)


def _locked(key):
    since = timezone.now() - timezone.timedelta(seconds=settings.LOGIN_LOCK_SECONDS)
    return (
        LoginAttempt.objects.filter(ident=key, created__gte=since).count()
        >= settings.LOGIN_MAX_FAILURES
    )


def _mask(e):
    n, _, d = e.partition('@')
    return (n[:2] + '***@' + d) if d else ''


def _send_code(user):
    """Create a one-time code challenge and email it. Returns (challenge_id, code, sent)."""
    code = f'{secrets.randbelow(10**6):06d}'
    cid = secrets.token_urlsafe(18)
    cache.set(
        f'staffotp:{cid}',
        {
            'uid': user.pk,
            'h': hashlib.sha256(code.encode()).hexdigest(),
            'tries': 3,
            'sent': time.time(),
        },
        CODE_SECONDS,
    )
    # same branded HTML email the website sends (code box + "didn't try to sign in?" warning)
    text, html = build(
        'Your sign-in code',
        ['Use this one-time code to finish signing in to CircularAI.'],
        code=code,
        footnote='It expires in 5 minutes. If this was not you, change your password.',
        alert={
            'title': "Didn't try to sign in?",
            'text': (
                'Someone else may know your password. Change it now so they cannot '
                'sign in again, and make sure your email account is also secure.'
            ),
            'label': 'Change my password',
            'url': f'{settings.SITE_URL}/forgot/',
        },
    )
    sent = mail_ok(user.email, 'Your CircularAI sign-in code', text, html)
    return cid, code, sent


# ------------------------------------------------------------------ sign-in
@endpoint('POST', auth=False, rate=('staff-login', 10, 60))
def login(request):
    d = data(request)
    ident = str(d.get('ident', '')).strip().lower()
    key = ident
    if _locked(key):
        audit(request, 'api.staff_locked', key)
        return err('Too many attempts. Try again in 15 minutes.', 429)
    u = authenticate(request, username=ident, password=str(d.get('password', '')))
    if u is None or u.role not in STAFF_ROLES:
        # the same message for "no such account" and "not a staff account"
        LoginAttempt.objects.create(ident=key)
        audit(request, 'api.staff_login_failed', key)
        return err('Incorrect email or password.', 401)
    cid, code, sent = _send_code(u)
    if settings.SHOW_DEMO_LOGINS:
        pass  # developer mode: the code is also returned below
    elif not sent:
        cache.delete(f'staffotp:{cid}')
        return err('We could not send the code to your email right now. Try again shortly.', 503)
    out = {'challenge': cid, 'email_hint': _mask(u.email), 'expires_in': CODE_SECONDS}
    if settings.SHOW_DEMO_LOGINS:
        out['dev_code'] = code
    return JsonResponse(out)


@endpoint('POST', auth=False, rate=('staff-verify', 15, 60))
def verify(request):
    d = data(request)
    cid = str(d.get('challenge', ''))
    o = cache.get(f'staffotp:{cid}')
    if not o:
        return err('This code has expired. Sign in again.', 400, code='expired')
    code = str(d.get('code', '')).strip()
    if not secrets.compare_digest(hashlib.sha256(code.encode()).hexdigest(), o['h']):
        o['tries'] -= 1
        audit(request, 'api.staff_otp_failed', str(o['uid']))
        if o['tries'] <= 0:
            cache.delete(f'staffotp:{cid}')
            return err('Too many wrong codes. Sign in again.', 400, code='expired')
        cache.set(f'staffotp:{cid}', o, CODE_SECONDS)
        return err(f"That code is not right. {o['tries']} tries left.", 400)
    cache.delete(f'staffotp:{cid}')
    u = U.objects.filter(pk=o['uid'], is_active=True).first()
    if not u or u.role not in STAFF_ROLES:
        return err('This account cannot sign in.', 403)
    LoginAttempt.objects.filter(ident__in=[u.email, u.phone]).delete()
    token = ApiToken.issue(u, str(d.get('device', '')), hours=STAFF_TOKEN_HOURS)
    audit(request, 'api.staff_login', u.email, user=u)
    return JsonResponse({'token': token, 'user': ser.user(u), 'tools': TOOLS.get(u.role, [])})


@endpoint('POST', auth=False, rate=('staff-resend', 6, 600))
def resend(request):
    cid = str(data(request).get('challenge', ''))
    o = cache.get(f'staffotp:{cid}')
    if not o:
        return err('This code has expired. Sign in again.', 400, code='expired')
    if time.time() - o['sent'] < 30:
        return err('Please wait a few seconds before asking for another code.', 429)
    u = U.objects.filter(pk=o['uid'], is_active=True).first()
    cache.delete(f'staffotp:{cid}')
    if not u:
        return err('This account cannot sign in.', 403)
    cid2, code, sent = _send_code(u)
    if not sent and not settings.SHOW_DEMO_LOGINS:
        return err('We could not send the code right now.', 503)
    out = {'challenge': cid2, 'email_hint': _mask(u.email), 'expires_in': CODE_SECONDS}
    if settings.SHOW_DEMO_LOGINS:
        out['dev_code'] = code
    return JsonResponse(out)


# ------------------------------------------------------------------ portal
def _profile(user):
    return StaffProfile.objects.get_or_create(
        user=user,
        defaults={'job_title': user.get_role_display(), 'hire_date': timezone.localdate()},
    )[0]


def _month(request):
    raw = request.GET.get('month') or str(data(request).get('month', ''))
    try:
        y, m = (int(p) for p in raw.split('-'))
        return date(y, m, 1)
    except (ValueError, TypeError):
        return timezone.localdate().replace(day=1)


def _att(a):
    return {
        'day': a.day.isoformat(),
        'clock_in': timezone.localtime(a.clock_in).isoformat(),
        'clock_out': timezone.localtime(a.clock_out).isoformat() if a.clock_out else None,
        'hours': a.hours,
        'late': a.late,
    }


def _slip(s, own_view=True):
    out = {
        'id': s.pk,
        'period': s.period.isoformat(),
        'status': s.status,
        'basic': f(s.basic),
        'allowances': f(s.allowances),
        'gross': f(s.gross),
        'paye': f(s.paye),
        'nssf': f(s.nssf),
        'shif': f(s.shif),
        'housing_levy': f(s.housing_levy),
        'other_deductions': f(s.other_deductions),
        'deductions': f(s.deductions),
        'net': f(s.net),
        'notes': s.notes,
        'reference': s.reference,
        'paid_at': s.paid_at.isoformat() if s.paid_at else None,
        'name': s.user.name,
        'role': s.user.role,
    }
    return out


@endpoint('GET', staff=True)
def portal(request):
    u = request.user
    p = _profile(u)
    today = timezone.localdate()
    days = list(Attendance.objects.filter(user=u, day__gte=today.replace(day=1))[:31])
    rec = next((d for d in days if d.day == today), None)
    return JsonResponse(
        {
            'profile': {
                'employee_no': p.employee_no,
                'job_title': p.job_title,
                'department': p.department,
                'employment_type': p.get_employment_type_display(),
                'hire_date': p.hire_date.isoformat(),
                'status': p.status,
            },
            'today': _att(rec) if rec else None,
            'month_hours': round(sum(d.hours for d in days), 1),
            'late_days': sum(1 for d in days if d.late),
            'days': [_att(d) for d in days],
            'payslips': [
                _slip(s)
                for s in Payslip.objects.filter(user=u, status__in=['approved', 'paid'])[:3]
            ],
            'tools': TOOLS.get(u.role, []),
        }
    )


@endpoint('POST', staff=True, rate=('clock', 10, 60))
def clock(request):
    rec = Attendance.objects.filter(user=request.user, day=timezone.localdate()).first()
    if rec is None:
        rec = Attendance.objects.create(user=request.user)
        msg = 'Clocked in. Have a good day.'
    elif rec.clock_out is None:
        rec.clock_out = timezone.now()
        rec.save(update_fields=['clock_out'])
        msg = f'Clocked out. You worked {rec.hours} hours today.'
    else:
        msg = 'You have already clocked out for today.'
    return JsonResponse({'message': msg, 'today': _att(rec)})


@endpoint('GET', staff=True)
def payslips(request):
    rows = Payslip.objects.filter(user=request.user, status__in=['approved', 'paid'])
    return JsonResponse({'items': [_slip(s) for s in rows]})


@endpoint('GET', staff=True)
def payslip(request, pk):
    s = get_object_or_404(Payslip.objects.select_related('user'), pk=pk)
    if request.user.role not in HR and (s.user_id != request.user.pk or s.status == 'draft'):
        raise Http404
    audit(request, 'payslip.viewed', f'#{s.pk} {s.user.email} {s.period:%Y-%m} (app)')
    return JsonResponse(
        {'payslip': _slip(s), 'profile': {'employee_no': _profile(s.user).employee_no}}
    )


# ------------------------------------------------------------------ HR
def _person(p):
    return {
        'id': p.pk,
        'user_id': p.user_id,
        'name': p.user.name,
        'email': p.user.email,
        'role': p.user.role,
        'active': p.user.is_active,
        'employee_no': p.employee_no,
        'job_title': p.job_title,
        'department': p.department,
        'employment_type': p.employment_type,
        'monthly_salary': f(p.monthly_salary),
        'pay_phone': p.pay_phone,
        'hire_date': p.hire_date.isoformat(),
        'status': p.status,
    }


@endpoint('GET', 'POST', staff=True, roles=HR)
def hr_people(request):
    if request.method == 'POST':
        d = data(request)
        email = str(d.get('email', '')).strip().lower()
        name = str(d.get('name', '')).strip()[:120]
        role = str(d.get('role', ''))
        if '@' not in email or len(name) < 3 or role not in STAFF_ROLES:
            return err('Enter a name, a valid email and a staff role.')
        if role == 'admin' and request.user.role != 'admin':
            return err('Only an administrator can add an administrator.', 403)
        if U.objects.filter(email=email).exists():
            return err('An account with that email already exists.')
        try:
            salary = Decimal(str(d.get('monthly_salary') or 0))
        except Exception:
            return err('Enter the salary as a number.')
        if salary < 0:
            return err('Salary cannot be negative.')
        u = U.objects.create_user(email, None, name=name, role=role, email_verified=True)
        u.set_unusable_password()
        u.save()
        p = StaffProfile.objects.create(
            user=u,
            job_title=str(d.get('job_title', '')).strip()[:80] or u.get_role_display(),
            monthly_salary=salary,
        )
        audit(request, 'hr.staff_added', f'{u.email} as {u.role} (app)')
        sent = send_invite(u, request.user.name)
        return JsonResponse({'person': _person(p), 'invited': bool(sent)}, status=201)
    for u in U.objects.filter(role__in=STAFF_ROLES):
        _profile(u)
    rows = StaffProfile.objects.select_related('user').order_by('user__role', 'user__name')
    return JsonResponse({'items': [_person(p) for p in rows]})


@endpoint('GET', 'PATCH', staff=True, roles=HR)
def hr_person(request, pk):
    p = get_object_or_404(StaffProfile.objects.select_related('user'), pk=pk)
    if request.method == 'PATCH':
        if p.user_id == request.user.pk and request.user.role != 'admin':
            return err('Nobody sets their own pay.', 403)
        if p.user.role == 'admin' and request.user.role != 'admin':
            return err('Only an administrator can change an administrator.', 403)
        d = data(request)
        for k in ('job_title', 'department', 'pay_phone'):
            if k in d:
                setattr(p, k, str(d[k]).strip()[:80])
        if d.get('employment_type') in dict(StaffProfile.TYPES):
            p.employment_type = d['employment_type']
        if d.get('status') in dict(StaffProfile.STATUS):
            if p.user_id == request.user.pk and d['status'] != 'active':
                return err('You cannot suspend your own account.')
            p.status = d['status']
        if 'monthly_salary' in d:
            try:
                p.monthly_salary = max(Decimal(str(d['monthly_salary'])), Decimal('0'))
            except Exception:
                return err('Enter the salary as a number.')
        p.save()
        p.user.is_active = p.status == 'active'
        p.user.save(update_fields=['is_active'])
        audit(request, 'hr.staff_updated', f'{p.user.email} salary {p.monthly_salary} (app)')
    return JsonResponse({'person': _person(p)})


@endpoint('GET', staff=True, roles=HR)
def hr_attendance(request):
    month = _month(request)
    nxt = date(month.year + (month.month == 12), month.month % 12 + 1, 1)
    recs = list(
        Attendance.objects.filter(day__gte=month, day__lt=nxt)
        .select_related('user')
        .order_by('-day')
    )
    agg = {}
    for r in recs:
        a = agg.setdefault(
            r.user.pk,
            {'name': r.user.name, 'role': r.user.role, 'days': 0, 'late': 0, 'hours': 0.0},
        )
        a['days'] += 1
        a['late'] += 1 if r.late else 0
        a['hours'] += r.hours
    summary = sorted(
        ({**a, 'hours': round(a['hours'], 1)} for a in agg.values()), key=lambda a: a['name']
    )
    return JsonResponse(
        {
            'month': f'{month:%Y-%m}',
            'summary': summary,
            'recent': [{**_att(r), 'name': r.user.name} for r in recs[:60]],
        }
    )


@endpoint('GET', 'POST', staff=True, roles=HR)
def hr_payroll(request):
    month = _month(request)
    if request.method == 'POST':
        made = 0
        for p in StaffProfile.objects.filter(status='active').select_related('user'):
            _, created = Payslip.objects.get_or_create(
                user=p.user,
                period=month,
                defaults={'basic': p.monthly_salary, 'created_by': request.user},
            )
            made += created
        audit(request, 'payroll.generated', f'{month:%Y-%m}: {made} draft payslips (app)')
    slips = list(Payslip.objects.filter(period=month).select_related('user'))
    return JsonResponse(
        {
            'month': f'{month:%Y-%m}',
            'count': len(slips),
            'net_total': round(sum(f(s.net) for s in slips), 2),
            'items': [_slip(s) for s in slips],
        }
    )


@endpoint('GET', 'PATCH', 'POST', staff=True, roles=HR)
def hr_payslip(request, pk):
    s = get_object_or_404(Payslip.objects.select_related('user'), pk=pk)
    own = s.user_id == request.user.pk
    d = data(request)
    if request.method == 'POST':
        if own:
            return err('You cannot approve or pay your own payslip.', 403)
        action = d.get('action')
        if action == 'approve' and s.status == 'draft':
            s.status = 'approved'
            s.save(update_fields=['status'])
            notify(s.user, 'Your payslip is ready', f'{s.period:%B %Y}', f'/staff/payslips/{s.pk}/')
            audit(request, 'payroll.approved', f'#{s.pk} {s.user.email} {s.period:%Y-%m} (app)')
        elif action == 'pay' and s.status == 'approved':
            ref = str(d.get('reference', '')).strip()
            if len(ref) < 6:
                return err('Enter the M-Pesa or bank reference (at least 6 characters).')
            s.status, s.reference, s.paid_at = 'paid', ref[:40], timezone.now()
            s.save(update_fields=['status', 'reference', 'paid_at'])
            audit(
                request, 'payroll.paid', f'#{s.pk} {s.user.email} net {s.net} ref {ref[:40]} (app)'
            )
        else:
            return err('That action is not possible for this payslip.')
    elif request.method == 'PATCH':
        if own:
            return err('You cannot edit your own payslip.', 403)
        if s.status != 'draft':
            return err('Only a draft payslip can be edited.')
        for k in (
            'basic',
            'allowances',
            'paye',
            'nssf',
            'shif',
            'housing_levy',
            'other_deductions',
        ):
            if k in d:
                try:
                    v = Decimal(str(d[k]))
                except Exception:
                    return err(f'Enter {k} as a number.')
                if v < 0:
                    return err('Amounts cannot be negative.')
                setattr(s, k, v)
        if 'notes' in d:
            s.notes = str(d['notes'])[:200]
        s.save()
        audit(request, 'payroll.edited', f'#{s.pk} {s.user.email} (app)')
    return JsonResponse({'payslip': _slip(s), 'own': own})


def _job(j):
    return {
        'id': j.pk,
        'title': j.title,
        'role': j.role,
        'department': j.department,
        'employment_type': j.employment_type,
        'location': j.location,
        'status': j.status,
        'deadline': j.deadline.isoformat() if j.deadline else None,
        'applications': getattr(j, 'n', None),
    }


@endpoint('GET', 'POST', staff=True, roles=HR)
def hr_jobs(request):
    if request.method == 'POST':
        d = data(request)
        if d.get('close'):
            JobPosting.objects.filter(pk=d['close']).update(status='closed')
            audit(request, 'hr.job_closed', f"{d['close']} (app)")
        else:
            title = str(d.get('title', '')).strip()[:100]
            role = str(d.get('role', 'support'))
            desc = str(d.get('description', '')).strip()
            if len(title) < 3 or len(desc) < 10 or role not in STAFF_ROLES:
                return err('Enter a title, a staff role and a description.')
            j = JobPosting.objects.create(
                title=title,
                role=role,
                department=str(d.get('department', ''))[:60],
                description=desc,
                requirements=str(d.get('requirements', '')),
            )
            audit(request, 'hr.job_posted', f'{j.title} (app)')
    jobs = JobPosting.objects.annotate(n=Count('applications'))
    return JsonResponse({'items': [_job(j) for j in jobs]})


def _app(a):
    return {
        'id': a.pk,
        'job': a.job.title,
        'name': a.name,
        'email': a.email,
        'phone': a.phone,
        'cv_link': a.cv_link,
        'cover_letter': a.cover_letter,
        'status': a.status,
        'notes': a.notes,
        'created': a.created.isoformat(),
        'ai_verdict': a.ai_verdict,
        'ai_score': a.ai_score,
        'ai_flags': (a.ai_report or {}).get('flags', []),
        'cv_url': f'{settings.SITE_URL}/hr/applications/{a.pk}/cv/' if a.cv_file else '',
        'education': a.education,
        'years_experience': a.years_experience,
        'interview_at': a.interview_at.isoformat() if a.interview_at else None,
        'interview_where': a.interview_where,
    }


@endpoint('GET', 'POST', staff=True, roles=HR)
def hr_applications(request):
    if request.method == 'POST':
        d = data(request)
        a = get_object_or_404(Application.objects.select_related('job'), pk=d.get('id'))
        action = str(d.get('action', ''))
        if action == 'hire':
            if U.objects.filter(email=a.email.lower()).exists():
                return err('That email already has an account.')
            if a.job.role == 'admin' and request.user.role != 'admin':
                return err('Only an administrator can hire an administrator.', 403)
            u = U.objects.create_user(
                a.email, None, name=a.name, role=a.job.role, email_verified=True
            )
            u.set_unusable_password()
            u.save()
            StaffProfile.objects.create(
                user=u,
                job_title=a.job.title,
                department=a.job.department,
                employment_type=a.job.employment_type,
            )
            a.status = 'hired'
            a.save(update_fields=['status'])
            audit(request, 'hr.hired', f'{a.email} as {a.job.role} (app)')
            send_invite(u, request.user.name)
        elif action in dict(Application.STATUS) and action != 'hired':
            from apps.staff import hiring
            from apps.staff.views import _parse_when

            hiring.change_status(
                a, action, note=str(d.get('notes', a.notes)), interview_at=_parse_when(str(d.get('interview_at', ''))),
                interview_where=str(d.get('interview_where', '')),
            )
            audit(request, 'hr.application_status', f'{a.email} -> {action} (app)')
        else:
            return err('Unknown action.')
    qs = Application.objects.select_related('job')
    if request.GET.get('job', '').isdigit():
        qs = qs.filter(job_id=int(request.GET['job']))
    if request.GET.get('status') in dict(Application.STATUS):
        qs = qs.filter(status=request.GET['status'])
    if request.GET.get('sort') == 'ai':
        qs = qs.order_by('-ai_score', '-created')
    rows, meta = _paged(request, qs, 25)
    return JsonResponse(
        {
            **meta,
            'items': [_app(a) for a in rows],
            'statuses': [s for s, _ in Application.STATUS],
        }
    )


# ------------------------------------------------------------------ support
@endpoint('GET', 'POST', staff=True, roles=('support', 'admin'))
def tickets(request):
    if request.method == 'POST':
        t = get_object_or_404(Ticket, pk=data(request).get('id'))
        s = data(request).get('status')
        if s not in dict(Ticket.STATUS):
            return err('Unknown status.')
        t.status = s
        t.save()
        audit(request, 'ticket.status', f'#{t.pk} -> {s} (app)')
    qs = (
        Ticket.objects.all()
        if request.user.role == 'admin'
        else Ticket.objects.filter(Q(user=request.user) | Q(agent=request.user))
    )
    return JsonResponse(
        {
            'items': [
                {
                    'id': t.pk,
                    'subject': t.subject,
                    'status': t.status,
                    'created': t.created.isoformat(),
                    'user': ser.person(t.user),
                    'agent': t.agent.name if t.agent else '',
                }
                for t in qs.select_related('user', 'agent')[:100]
            ]
        }
    )


@endpoint('GET', 'POST', staff=True, roles=('support', 'admin'))
def disputes(request):
    if request.method == 'POST':
        d = data(request)
        x = get_object_or_404(Dispute, pk=d.get('id'))
        x.status = 'resolved'
        x.resolution = str(d.get('resolution', ''))[:300]
        x.save()
        audit(request, 'dispute.resolved', f'#{x.pk} (app)')
        for u in (x.raised_by, x.against):
            if u:
                notify(
                    u,
                    'Dispute resolved',
                    x.resolution or 'The support team closed this report.',
                    '/dashboard/',
                )
    rows = Dispute.objects.select_related('raised_by', 'against')[:100]
    return JsonResponse(
        {
            'items': [
                {
                    'id': x.pk,
                    'kind': x.kind,
                    'ref': x.ref,
                    'reason': x.reason,
                    'status': x.status,
                    'resolution': x.resolution,
                    'raised_by': ser.person(x.raised_by),
                    'against': ser.person(x.against) if x.against else None,
                }
                for x in rows
            ]
        }
    )


# ------------------------------------------------------------------ admin console
@endpoint('GET', staff=True, roles=('admin',))
def overview(request):
    now = timezone.now()
    per_hour = [0] * 12
    for a in AuditLog.objects.filter(created__gte=now - timezone.timedelta(hours=12)).values_list(
        'created', flat=True
    ):
        per_hour[11 - min(11, int((now - a).total_seconds() // 3600))] += 1
    mv = ModelVersion.objects.filter(active=True).first()
    return JsonResponse(
        {
            'users': U.objects.count(),
            'open_listings': Listing.objects.filter(status='open').count(),
            'open_errors': ErrorEvent.objects.filter(status='open').count(),
            'audits': AuditLog.objects.count(),
            'scans': ScanRecord.objects.count(),
            'pickups': Pickup.objects.exclude(status__in=['delivered', 'cancelled']).count(),
            'tickets': Ticket.objects.exclude(status='solved').count(),
            'per_hour': per_hour,
            'model': {'name': mv.name, 'val_acc': mv.val_acc} if mv else None,
            'recent': [
                {
                    'time': a.created.isoformat(),
                    'actor': a.actor,
                    'action': a.action,
                    'detail': a.detail,
                }
                for a in AuditLog.objects.all()[:6]
            ],
        }
    )


def _user_row(u, apps=None):
    return {
        'app': (apps or {}).get(u.pk, ''),
        'id': u.pk,
        'name': u.name,
        'email': u.email,
        'phone': u.phone,
        'role': u.role,
        'area': u.area,
        'active': u.is_active,
        'verified': u.email_verified,
        'joined': u.date_joined.isoformat(),
        'last_seen': u.last_seen.isoformat() if u.last_seen else None,
    }


@endpoint('GET', staff=True, roles=('admin',))
def users(request):
    qs = U.objects.order_by('-date_joined')
    q = request.GET.get('q', '').strip()
    if q:
        qs = qs.filter(Q(email__icontains=q) | Q(name__icontains=q) | Q(phone__icontains=q))
    if request.GET.get('role'):
        qs = qs.filter(role=request.GET['role'])
    from apps.core.adoption import install_map

    rows, meta = _paged(request, qs)
    apps = install_map(rows)
    return JsonResponse(
        {
            **meta,
            'items': [_user_row(u, apps) for u in rows],
            'roles': [r for r, _ in U._meta.get_field('role').choices],
        }
    )


@endpoint('PATCH', staff=True, roles=('admin',))
def user_update(request, pk):
    u = get_object_or_404(U, pk=pk)
    if u.pk == request.user.pk:
        return err('You cannot change your own account here.', 403)
    d = data(request)
    if d.get('role') in dict(U._meta.get_field('role').choices):
        audit(request, 'admin.role_changed', f'{u.email}: {u.role} -> {d["role"]} (app)')
        u.role = d['role']
        u.is_staff = u.role == 'admin'
        ApiToken.objects.filter(
            user=u
        ).delete()  # their old tokens are for the wrong kind of account
    if 'active' in d:
        u.is_active = d['active'] in (True, 'true', '1', 1)
        audit(request, 'admin.reinstated' if u.is_active else 'admin.suspended', f'{u.email} (app)')
        if not u.is_active:
            ApiToken.objects.filter(user=u).delete()
    u.save()
    return JsonResponse({'user': _user_row(u)})


@endpoint('POST', staff=True, roles=('admin',), rate=('invite', 20, 3600))
def user_invite(request):
    d = data(request)
    em = str(d.get('email', '')).strip().lower()
    nm = str(d.get('name', '')).strip()[:120]
    role = str(d.get('role', 'support'))
    if '@' not in em or not nm or role not in dict(U._meta.get_field('role').choices):
        return err('Enter a name, a valid email and a role.')
    if U.objects.filter(email=em).exists():
        return err('An account with that email already exists.')
    u = U.objects.create_user(
        em, None, name=nm, role=role, is_staff=(role == 'admin'), email_verified=True
    )
    u.set_unusable_password()
    u.save()
    audit(request, 'admin.staff_invited', f'{em} as {role} (app)')
    return JsonResponse(
        {'user': _user_row(u), 'invited': bool(send_invite(u, request.user.name))}, status=201
    )


@endpoint('GET', 'POST', staff=True, roles=('admin',), rate=('announce', 10, 3600))
def announce(request):
    """Admin system update: GET lists the last ones, POST sends one to everyone or to a single role."""
    if request.method == 'GET':
        rows = AuditLog.objects.filter(action='admin.announcement').order_by('-id')[:20]
        return JsonResponse(
            {
                'items': [
                    {'text': a.detail, 'by': a.actor, 'at': timezone.localtime(a.created).isoformat()}
                    for a in rows
                ],
                'roles': [{'value': v, 'label': l} for v, l in U._meta.get_field('role').choices],
            }
        )
    d = data(request)
    title = str(d.get('title', '')).strip()[:120]
    body = str(d.get('body', '')).strip()[:300]
    link = str(d.get('link', '')).strip()[:200]
    who = str(d.get('audience', 'all'))
    if len(title) < 3 or not body:
        return err('Write a title and a short message.')
    if link and (not link.startswith('/') or link.startswith('//')):
        return err('The link must be a page on the site, for example /marketplace/.')
    users = U.objects.filter(is_active=True)
    if who != 'all':
        if who not in dict(U._meta.get_field('role').choices):
            return err('Choose who should receive it.')
        users = users.filter(role=who)
    n = broadcast(users, title, body, link)
    audit(request, 'admin.announcement', f'{who}: {title} ({n} people) (app)')
    return JsonResponse({'sent': n}, status=201)


@endpoint('POST', staff=True, roles=('admin',), rate=('reset', 20, 3600))
def user_reset(request, pk):
    u = get_object_or_404(U, pk=pk)
    audit(request, 'admin.reset_link_sent', f'{u.email} (app)')
    return JsonResponse({'sent': bool(send_invite(u, request.user.name))})


@endpoint('GET', staff=True, roles=('admin',))
def audit_log(request):
    ok, bad = verify_chain()
    qs = AuditLog.objects.all()
    q = request.GET.get('q', '').strip()
    if q:
        qs = qs.filter(Q(action__icontains=q) | Q(actor__icontains=q) | Q(detail__icontains=q))
    rows, meta = _paged(request, qs, 30)
    return JsonResponse(
        {
            **meta,
            'intact': ok,
            'broken_at': bad,
            'total': AuditLog.objects.count(),
            'matching': meta['total'],
            'items': [
                {
                    'id': a.pk,
                    'time': a.created.isoformat(),
                    'actor': a.actor,
                    'role': a.role,
                    'action': a.action,
                    'detail': a.detail,
                    'ip': a.ip,
                }
                for a in rows
            ],
        }
    )


def _error_row(e):
    return {
        'id': e.pk,
        'time': e.created.isoformat(),
        'last_seen': (e.last_seen or e.created).isoformat(),
        'path': e.path,
        'kind': e.kind,
        'message': e.message[:300],
        'trace': e.trace[-1500:],
        'status': e.status,
        'count': e.count,
        'severity': e.severity,
        'user': e.user,
    }


@endpoint('GET', 'POST', staff=True, roles=('admin', 'developer'))
def errors(request):
    """The error log. ?id=N returns just that error (a notification about it opens it)."""
    if request.method == 'POST':
        e = get_object_or_404(ErrorEvent, pk=data(request).get('id'))
        e.status = 'resolved' if e.status == 'open' else 'open'
        e.save()
        audit(request, 'error.' + e.status, f'#{e.pk} (app)')
    one = request.GET.get('id', '')
    qs = ErrorEvent.objects.all()
    if one.isdigit():
        qs = qs.filter(pk=int(one))
    rows, meta = _paged(request, qs.order_by('-last_seen', '-created'), 20)
    return JsonResponse({**meta, 'items': [_error_row(e) for e in rows]})


@endpoint('GET', 'POST', staff=True, roles=('admin', 'analyst'))
def adoption_view(request):
    """Sign-ups, installs, weekly activity and first scans. POST (admin only) sends the reminders now."""
    from apps.core import adoption

    sent = None
    if request.method == 'POST':
        if request.user.role != 'admin':
            return err('Only an admin can send reminders.', 403)
        sent = adoption.send_reminders()
        audit(request, 'adoption.reminders', f"install {sent['install']}, scan {sent['scan']} (app)")
    out = adoption.stats()
    out['funnel'] = [{'label': a, 'n': b} for a, b in out['funnel']]
    out['to_remind'] = adoption.send_reminders(dry_run=True)
    if sent is not None:
        out['sent'] = sent
    return JsonResponse(out)


@endpoint('GET', staff=True, roles=('admin', 'developer', 'maintenance'))
def health(request):
    import shutil
    from django.db import connection

    checks = []
    t = time.time()
    try:
        with connection.cursor() as c:
            c.execute('SELECT 1')
        checks.append(('Database', 'ok', f'{connection.vendor}, {(time.time() - t) * 1000:.0f} ms'))
    except Exception as e:
        checks.append(('Database', 'bad', str(e)[:80]))
    mv = ModelVersion.objects.filter(active=True, status='ready').first()
    checks.append(
        (
            'Waste classifier',
            'ok' if mv else 'warn',
            f'{mv.name}, val acc {mv.val_acc:.1%}' if mv else 'No active model',
        )
    )
    checks.append(
        (
            'M-Pesa (Daraja)',
            'ok' if daraja.configured() else 'warn',
            'Configured' if daraja.configured() else 'Not configured',
        )
    )
    try:
        d = shutil.disk_usage('/')
        checks.append(
            ('Disk', 'ok' if d.free / d.total > 0.1 else 'warn', f'{d.free / 1e9:.1f} GB free')
        )
    except OSError:
        pass
    ok, bad = verify_chain()
    checks.append(('Audit chain', 'ok' if ok else 'bad', 'Intact' if ok else f'Broken at #{bad}'))
    n = ErrorEvent.objects.filter(status='open').count()
    checks.append(('Open errors', 'ok' if n == 0 else 'warn', f'{n} unresolved'))
    return JsonResponse({'checks': [{'name': a, 'state': b, 'detail': c} for a, b, c in checks]})


@endpoint('GET', staff=True, roles=('admin',))
def system(request):
    from django.db import connection
    from apps.core import sms

    def row(name, ok, detail):
        return {'name': name, 'ok': bool(ok), 'detail': detail}

    chain_ok = verify_chain()[0]
    return JsonResponse(
        {
            'checks': [
                row('Database', True, connection.vendor),
                row(
                    'M-Pesa STK push',
                    daraja.configured(),
                    'configured' if daraja.configured() else 'not configured',
                ),
                row(
                    'M-Pesa payouts (B2C)',
                    daraja.b2c_configured(),
                    'configured' if daraja.b2c_configured() else 'not configured',
                ),
                row(
                    'SMS', sms.configured(), 'configured' if sms.configured() else 'not configured'
                ),
                row(
                    'Debug mode',
                    not settings.DEBUG,
                    'ON (turn off in production)' if settings.DEBUG else 'off',
                ),
                row('Audit chain', chain_ok, 'intact' if chain_ok else 'BROKEN'),
                row(
                    'Photo storage',
                    'Supabase' in settings.STORAGES['default']['BACKEND'] or settings.DEBUG,
                    settings.STORAGES['default']['BACKEND'].rsplit('.', 1)[-1],
                ),
                row(
                    'Push (FCM)',
                    bool(getattr(settings, 'FCM_SERVICE_ACCOUNT', '')),
                    (
                        'configured'
                        if getattr(settings, 'FCM_SERVICE_ACCOUNT', '')
                        else 'not configured'
                    ),
                ),
            ]
        }
    )


@endpoint('GET', 'POST', staff=True, roles=('admin',), rate=('payout', 30, 3600))
def payments(request):
    if request.method == 'POST':
        d = data(request)
        u = get_object_or_404(U, pk=d.get('user'))
        if d.get('mode') == 'b2c':
            try:
                po = ledger.start_payout(u, request)
            except daraja.DarajaError as e:
                return err(str(e))
            msg = f'Payout of KES {po.amount} sent to {u.name}.'
        else:
            ref = str(d.get('reference', '')).strip()
            if len(ref) < 6:
                return err('Enter the M-Pesa transaction code for this payout.')
            msg = f'Recorded payout of KES {ledger.pay_out(u, ref, request)} to {u.name}.'
        audit(request, 'payment.payout', f'{u.email} (app)')
        out = {'message': msg}
    else:
        out = {}

    def tot(**kw):
        return f(Transaction.objects.filter(**kw).aggregate(t=Sum('amount'))['t'])

    owed = (
        Transaction.objects.filter(status='owed')
        .values('payee')
        .annotate(t=Sum('amount'), n=Count('id'))
        .order_by('-t')
    )
    names = {u.pk: u for u in U.objects.filter(pk__in=[r['payee'] for r in owed])}
    recent, meta = _paged(request, Transaction.objects.select_related('payer', 'payee'), 20)
    out.update(
        {
            'page': meta['page'],
            'total': meta['total'],
            'has_more': meta['has_more'],
            'received': tot(kind='payment_in'),
            'owed_total': tot(status='owed'),
            'paid_total': tot(status='paid'),
            'fees': tot(kind='platform_fee'),
            'b2c': daraja.b2c_configured(),
            'owed': [
                {
                    'user_id': r['payee'],
                    'name': names[r['payee']].name,
                    'phone': names[r['payee']].phone,
                    'amount': f(r['t']),
                    'count': r['n'],
                }
                for r in owed
                if r['payee'] in names
            ],
            'recent': [
                {
                    'id': t.pk,
                    'time': t.created.isoformat(),
                    'kind': t.kind,
                    'status': t.status,
                    'amount': f(t.amount),
                    'payer': t.payer.name if t.payer else 'Platform',
                    'payee': t.payee.name if t.payee else 'Platform',
                    'reference': t.reference,
                }
                for t in recent
            ],
        }
    )
    return JsonResponse(out)


@endpoint('GET', 'POST', staff=True, roles=('admin',))
def firms(request):
    if request.method == 'POST':
        d = data(request)
        fm = get_object_or_404(Firm, pk=d.get('id'))
        fm.verified = d.get('action') == 'verify'
        fm.save()
        audit(request, 'firm.verified' if fm.verified else 'firm.unverified', f'{fm.name} (app)')
        notify(
            fm.owner,
            'Firm ' + ('verified' if fm.verified else 'unverified'),
            fm.name,
            '/dashboard/manufacturer/',
        )
    return JsonResponse(
        {
            'items': [
                {
                    'id': x.pk,
                    'name': x.name,
                    'area': x.area,
                    'owner': x.owner.name,
                    'verified': x.verified,
                    'radius_km': x.radius_km,
                    'materials': [m.name for m in x.materials.all()],
                }
                for x in Firm.objects.select_related('owner').prefetch_related('materials')
            ]
        }
    )


@endpoint('GET', 'POST', staff=True, roles=('admin',))
def dispatch_board(request):
    if request.method == 'POST':
        d = data(request)
        a = d.get('action')
        if a == 'auto':
            n, left = dispatch.assign_pending(request, by='admin')
            msg = f'Assigned {n} pickup(s). {len(left)} could not be placed.'
        elif a == 'assign':
            p = get_object_or_404(Pickup, pk=d.get('pickup'))
            cid = d.get('collector')
            dispatch.move(
                p, get_object_or_404(U, pk=cid, role='collector') if cid else None, request
            )
            msg = f'Pickup #{p.pk} updated.'
        elif a == 'replan':
            for cp in CollectorProfile.objects.all():
                dispatch.plan_routes(cp.user_id, request)
            msg = 'All routes re-optimised.'
        else:
            return err('Unknown action.')
        audit(request, 'dispatch.' + a, '(app)')
    else:
        msg = ''
    pending = list(
        Pickup.objects.filter(status='requested', collector__isnull=True).select_related(
            'listing__material', 'generator'
        )
    )
    active = list(
        Pickup.objects.filter(status__in=dispatch.OPEN)
        .select_related('listing__material', 'collector')
        .order_by('collector_id', 'stop_order')
    )
    plan = {p.pk: (cp, dist) for p, cp, dist in dispatch.preview(pending)}
    return JsonResponse(
        {
            'message': msg,
            'auto': settings.AUTO_DISPATCH,
            'pending': [
                {
                    'id': p.pk,
                    'label': f'{p.listing.material.name} {p.listing.kg} kg',
                    'area': p.listing.area,
                    'suggest': plan[p.pk][0].user.name if p.pk in plan else None,
                }
                for p in pending
            ],
            'active': [
                {
                    'id': p.pk,
                    'label': f'{p.listing.material.name} {p.listing.kg} kg',
                    'collector': p.collector.name,
                    'stop': p.stop_order,
                    'status': p.status,
                }
                for p in active
            ],
            'collectors': [
                {
                    'id': r['cp'].user_id,
                    'name': r['cp'].user.name,
                    'duty': r['cp'].on_duty,
                    'jobs': r['jobs'],
                }
                for r in dispatch.workload()
            ],
        }
    )


@endpoint('GET', 'POST', staff=True, roles=('admin',))
def models(request):
    if request.method == 'POST':
        mv = get_object_or_404(ModelVersion, pk=data(request).get('id'), status='ready')
        ModelVersion.objects.update(active=False)
        mv.active = True
        mv.save()
        audit(request, 'model.activated', f'{mv.name} acc {mv.val_acc} (app)')
    return JsonResponse(
        {
            'training_here': False,
            'note': 'Training runs on the developer machine. Register a trained model with: python manage.py import_model ml_models/<folder> --activate',
            'items': [
                {
                    'id': v.pk,
                    'name': v.name,
                    'status': v.status,
                    'active': v.active,
                    'val_acc': v.val_acc,
                    'epochs': v.epochs,
                    'created': v.created.isoformat(),
                }
                for v in ModelVersion.objects.all()[:20]
            ],
        }
    )


@endpoint('GET', staff=True, roles=('admin', 'analyst'))
def model_eval(request):
    from apps.ml import service

    mv = service.active_model()
    meta = (mv.meta if mv else {}) or {}
    classes = meta.get('classes', [])
    matrix = meta.get('confusion', [])
    rows = []
    for i, name in enumerate(classes):
        tp = matrix[i][i] if matrix else 0
        support = sum(matrix[i]) if matrix else 0
        predicted = sum(r[i] for r in matrix) if matrix else 0
        pr = tp / predicted if predicted else 0
        rc = tp / support if support else 0
        rows.append(
            {
                'name': name,
                'precision': round(pr, 3),
                'recall': round(rc, 3),
                'f1': round(2 * pr * rc / (pr + rc), 3) if pr + rc else 0,
                'support': support,
            }
        )
    return JsonResponse(
        {
            'model': mv.name if mv else None,
            'accuracy': meta.get('val_acc') or 0,
            'target': settings.MODEL_TARGET_ACCURACY,
            'classes': rows,
            'confusion': matrix,
            'labels': classes,
        }
    )


@endpoint('GET', staff=True, roles=('admin', 'analyst'))
def analytics_view(request):
    mats = list(
        Listing.objects.values('material__name')
        .annotate(kg=Sum('kg'), n=Count('id'))
        .order_by('-kg')
    )
    areas = list(Listing.objects.values('area').annotate(kg=Sum('kg')).order_by('-kg'))
    daily = list(
        Order.objects.filter(status__in=['paid', 'collected', 'delivered'])
        .annotate(d=TruncDate('created'))
        .values('d')
        .annotate(v=Sum('amount'))
        .order_by('d')[:30]
    )
    return JsonResponse(
        {
            'materials': [
                {'name': m['material__name'], 'kg': f(m['kg']), 'n': m['n']} for m in mats
            ],
            'areas': [{'name': a['area'], 'kg': f(a['kg'])} for a in areas],
            'daily': [{'day': x['d'].isoformat(), 'value': f(x['v'])} for x in daily],
            'forecast': _plain(analytics.forecast()),
            'next_by_material': _plain(analytics.forecast_by('material')),
            'next_by_area': _plain(analytics.forecast_by('area')),
        }
    )


def _plain(x):
    """Make analytics output JSON-safe (Decimals and dates become numbers and strings)."""
    if isinstance(x, dict):
        return {str(k): _plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    if isinstance(x, Decimal):
        return float(x)
    if hasattr(x, 'isoformat'):
        return x.isoformat()
    return x


@endpoint('GET', 'POST', staff=True, roles=('admin', 'analyst'))
def warehouse(request):
    if request.method == 'POST':
        n = analytics.run_etl()
        audit(request, 'warehouse.etl', f'{n} facts (app)')
    rows_, cols_, grid, (rf, cf, mf) = analytics.pivot(
        request.GET.get('rows', 'material'),
        request.GET.get('cols', 'area'),
        request.GET.get('measure', 'kg'),
    )
    return JsonResponse(
        {
            'facts': WarehouseFact.objects.count(),
            'rows_by': rf,
            'cols_by': cf,
            'measure': mf,
            'rows': rows_,
            'cols': cols_,
            'table': [[round(grid[r].get(c, 0), 1) for c in cols_] for r in rows_],
            'dims': ['material', 'area', 'status', 'owner_role'],
            'measures': ['kg', 'recoverable_kg', 'value_kes', 'co2_kg'],
        }
    )


@endpoint('GET', staff=True, roles=('admin', 'analyst'))
def mining(request):
    try:
        k = min(max(int(request.GET.get('k', 3)), 2), 6)
    except ValueError:
        k = 3
    return JsonResponse(
        {
            'k': k,
            'clusters': _plain(analytics.kmeans(k)),
            'rules': _plain(analytics.association_rules()),
            'anomalies': _plain(analytics.anomalies()),
        }
    )


@endpoint('GET', staff=True, roles=('admin', 'analyst'))
def surveys(request):
    from apps.core.surveys import SUS_ITEMS, sus_grade

    sus = list(SurveyResponse.objects.filter(kind='sus'))
    req = list(SurveyResponse.objects.filter(kind='req'))
    scores = [r.score for r in sus]
    mean = round(sum(scores) / len(scores), 1) if scores else None
    return JsonResponse(
        {
            'sus_n': len(sus),
            'sus_mean': mean,
            'sus_grade': sus_grade(mean) if mean is not None else '',
            'req_n': len(req),
            'items': [
                {
                    'text': t,
                    'mean': (
                        round(sum(r.answers[f'q{i}'] for r in sus) / len(sus), 2) if sus else None
                    ),
                }
                for i, t in enumerate(SUS_ITEMS, 1)
            ],
            'comments': [r.answers['comment'] for r in req + sus if r.answers.get('comment')][:20],
        }
    )


@endpoint('POST', staff=True, rate=('export-link', 20, 60))
def export_link(request):
    """The app asks for a report; it gets a five-minute signed link to open in the phone's browser."""
    from apps.core import export_views
    from apps.core.report_data import REPORTS

    body = data(request)
    key, fmt = body.get('key', ''), body.get('fmt', 'xlsx')
    if key not in REPORTS:
        return err('Unknown report.', 404)
    if request.user.role not in REPORTS[key][0]:
        return err('Your role cannot download this report.', 403)
    if fmt not in export_views.FORMATS:
        return err('Choose xlsx, pdf or csv.', 400)
    return JsonResponse({'url': export_views.make_link(request, request.user, key, fmt), 'expires_in': export_views.LINK_SECONDS})
