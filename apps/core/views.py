"""Landing, role dashboards, notifications and the admin console (overview, users, audit, errors, health, analytics, warehouse, mining)."""

import csv, json, shutil, time
from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from .paging import paginate
from django.db import connection
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.http import HttpResponse, JsonResponse
from apps.payments.models import Transaction
from .series import weekly
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from apps.accounts.views import ROLE_HOME
from apps.chat.models import Ticket, Message
from apps.logistics.models import Pickup
from apps.marketplace.models import Listing, Order, Material
from apps.marketplace.matching import score
from apps.ml.models import ModelVersion, ScanRecord
from . import analytics
from .audit import audit, broadcast, kind_of, verify_chain, verify_chain_cached
from .models import AuditLog, ErrorEvent, Notification, WarehouseFact
from .permissions import role_required

U = get_user_model()

PAGE_SIZE = 50  # audit log rows per page
MEMBER_ROLES = ('generator', 'collector', 'buyer', 'manufacturer')


def home(request):
    import json
    from pathlib import Path
    from django.conf import settings
    from django.templatetags.static import static

    facts = WarehouseFact.objects
    ls = list(Listing.objects.select_related('material'))
    kg = sum(float(l.kg) for l in ls)
    rec = sum(l.recoverable_kg for l in ls)
    co2 = sum(l.co2 for l in ls)
    val = sum(l.value for l in ls)
    photos = (
        json.loads((Path(__file__).parent / 'landing_photos.json').read_text())
        if (Path(__file__).parent / 'landing_photos.json').exists()
        else []
    )
    field = sorted((Path(settings.BASE_DIR) / 'static' / 'img' / 'field').glob('*.jpg'))[
        :4
    ]  # drop 4 field photos here and they appear in the carousel
    ctx = {
        'recent': [l for l in ls if l.status == 'open'][:4],
        'photos': photos,
        'ok_photos': sum(p['ok'] for p in photos),
        'tonnes': round(kg / 1000, 1),
        'co2_t': round(co2 / 1000, 1),
        'kes_m': round(val / 1e6, 2),
        'field_json': json.dumps([static(f'img/field/{f.name}') for f in field]),
        'model': ModelVersion.objects.filter(active=True).first(),
    }
    return render(request, 'core/home.html', ctx)


STEPS = [
    (
        'Scan',
        'Take a photo with your phone. The model names the material and shows what it looked at.',
    ),
    (
        'Estimate',
        'Weight x recovery rate x quality gives recoverable kg, value in KES and CO2e avoided.',
    ),
    ('List', 'Publish the material. Buyers are ranked by a 4-factor match score.'),
    ('Collect', 'A collector accepts the pickup; the route planner shortens the trip.'),
    ('Pay', 'The buyer pays by M-Pesa STK Push. The seller is notified instantly.'),
    ('Learn', 'Corrected scans feed the next training run, and admins track model accuracy.'),
]


def page(request, slug):
    return render(request, f'core/{slug}.html', {'steps': STEPS})


@login_required
def dashboard(request):
    return redirect(ROLE_HOME[request.user.role])


@role_required('generator')
def dash_generator(request):
    u = request.user
    L = Listing.objects.filter(owner=u)
    agg = [(l.recoverable_kg, l.value, l.co2) for l in L.select_related('material')]
    return render(
        request,
        'core/dash_generator.html',
        {
            'n_open': L.filter(status='open').count(),
            'rec': round(sum(a[0] for a in agg)),
            'val': sum(a[1] for a in agg),
            'co2': round(sum(a[2] for a in agg)),
            'pickups': Pickup.objects.filter(generator=u)[:5],
            'orders': Order.objects.filter(listing__owner=u)[:5],
            'scans': u.scans.all()[:4],
            'chart1': weekly((l.created, l.kg) for l in L),
            'chart2': weekly((l.created, l.co2) for l in L.select_related('material')),
        },
    )


@role_required('collector')
def dash_collector(request):
    u = request.user
    mine = Pickup.objects.filter(collector=u)
    return render(
        request,
        'core/dash_collector.html',
        {
            'open': Pickup.objects.filter(status='requested', collector=None).select_related(
                'listing__material', 'generator'
            )[:6],
            'active': mine.filter(status__in=['scheduled', 'collected']).select_related(
                'listing__material'
            ),
            'done': mine.filter(status='delivered').count(),
            'outlook': analytics.outlook('areas'),
            'chart1': weekly((p.created, 1) for p in mine.filter(status='delivered')),
            'chart2': weekly(
                (t.created, t.amount)
                for t in Transaction.objects.filter(payee=u, kind='collection_fee')
            ),
        },
    )


@role_required('buyer')
def dash_buyer(request):
    u = request.user
    L = list(Listing.objects.filter(status='open').select_related('material', 'owner'))
    for l in L:
        l.match, l.parts = score(l, u)
    L.sort(key=lambda l: -l.match)
    return render(
        request,
        'core/dash_buyer.html',
        {
            'top': L[:6],
            'outlook': analytics.outlook(),
            'orders': Order.objects.filter(buyer=u)[:5],
            'spent': Order.objects.filter(
                buyer=u, status__in=['paid', 'collected', 'delivered']
            ).aggregate(s=Sum('amount'))['s']
            or 0,
            'chart1': weekly(
                (o.created, o.amount)
                for o in Order.objects.filter(
                    buyer=u, status__in=['paid', 'collected', 'delivered']
                )
            ),
            'chart2': weekly(
                (o.created, o.listing.kg)
                for o in Order.objects.filter(
                    buyer=u, status__in=['paid', 'collected', 'delivered']
                ).select_related('listing')
            ),
        },
    )


@role_required('support', 'admin')
def dash_support(request):
    return render(
        request,
        'core/dash_support.html',
        {
            'tickets': Ticket.objects.exclude(status='solved').select_related('user')[:15],
            'n_open': Ticket.objects.filter(status='open').count(),
            'unread': Message.objects.filter(read=False).exclude(sender=request.user).count(),
        },
    )


@login_required
def notifications(request):
    if request.method == 'POST':
        Notification.objects.filter(user=request.user, read=False).update(read=True)
        return redirect(request.POST.get('next') or 'notifications')
    items = list(Notification.objects.filter(user=request.user)[:500])
    counts = {'all': len(items), 'unread': 0}
    for n in items:
        n.kind = kind_of(n.url)
        counts[n.kind] = counts.get(n.kind, 0) + 1
        if not n.read:
            counts['unread'] += 1
    f = request.GET.get('f', 'all')
    if f == 'unread':
        items = [n for n in items if not n.read]
    elif f != 'all':
        items = [n for n in items if n.kind == f]
    tabs = [('all', 'All'), ('unread', 'Unread')]
    if request.user.is_staff_member:
        tabs += [('error', 'Errors'), ('report', 'Reports'), ('signup', 'Sign-ups')]
    tabs += [('message', 'Messages'), ('order', 'Orders'), ('pickup', 'Pickups'), ('payment', 'Payments')]
    tabs = [(k, label, counts.get(k, 0)) for k, label in tabs if k in ('all', 'unread') or counts.get(k, 0)]
    return render(
        request,
        'core/notifications.html',
        {'items': paginate(request, items, 25), 'tabs': tabs, 'f': f, 'unread': counts['unread']},
    )


@login_required
def notification_open(request, pk):
    """Mark one notification read and go to the page it is about (a system update stays on the list)."""
    n = get_object_or_404(Notification, pk=pk, user=request.user)
    if not n.read:
        n.read = True
        n.save(update_fields=['read'])
    if n.url.startswith('/') and not n.url.startswith('//'):
        return redirect(n.url)
    return redirect('notifications')


@role_required('admin')
def admin_announce(request):
    """Admin sends a system update to everyone or to one role: in-app list, web push, WhatsApp and phone alert."""
    roles = list(get_user_model()._meta.get_field('role').choices)
    if request.method == 'POST':
        title = request.POST.get('title', '').strip()[:120]
        body = request.POST.get('body', '').strip()[:300]
        link = request.POST.get('link', '').strip()[:200]
        who = request.POST.get('audience', 'all')
        if len(title) < 3 or not body:
            messages.error(request, 'Write a title and a short message.')
            return redirect('admin-announce')
        if link and (not link.startswith('/') or link.startswith('//')):
            messages.error(request, 'The link must be a page on this site, for example /marketplace/.')
            return redirect('admin-announce')
        users = get_user_model().objects.filter(is_active=True)
        if who != 'all':
            if who not in dict(roles):
                messages.error(request, 'Choose who should receive it.')
                return redirect('admin-announce')
            users = users.filter(role=who)
        n = broadcast(users, title, body, link)
        audit(request, 'admin.announcement', f'{who}: {title} ({n} people)')
        messages.success(request, f'Update sent to {n} people.')
        return redirect('admin-announce')
    sent = AuditLog.objects.filter(action='admin.announcement').order_by('-id')[:15]
    return render(request, 'console/announce.html', {'roles': roles, 'sent': sent})


@login_required
def unread_api(request):
    return JsonResponse({'n': Notification.objects.filter(user=request.user, read=False).count()})


# ------------------------------ admin console ------------------------------
@role_required('admin')
def admin_overview(request):
    since = timezone.now() - timezone.timedelta(hours=12)
    per_hour = [0] * 12
    for a in AuditLog.objects.filter(created__gte=since).values_list('created', flat=True):
        per_hour[11 - min(11, int((timezone.now() - a).total_seconds() // 3600))] += 1
    mv = ModelVersion.objects.filter(active=True).first()
    recent = AuditLog.objects.all()[:6]
    ctx = {
        'users': U.objects.count(),
        'open_listings': Listing.objects.filter(status='open').count(),
        'open_errors': ErrorEvent.objects.filter(status='open').count(),
        'audits': AuditLog.objects.count(),
        'per_hour': per_hour,
        'max_hour': max(per_hour) or 1,
        'recent': recent,
        'model': mv,
        'scans': ScanRecord.objects.count(),
        'pickups': Pickup.objects.exclude(status__in=['delivered', 'cancelled']).count(),
        'tickets': Ticket.objects.exclude(status='solved').count(),
    }
    return render(request, 'console/overview.html', ctx)


@role_required('admin')
def admin_users(request):
    if request.method == 'POST':
        if request.POST.get('bulk'):
            ids = [
                int(i)
                for i in request.POST.getlist('sel')
                if i.isdigit() and int(i) != request.user.pk
            ]
            qs = U.objects.filter(pk__in=ids)
            act = request.POST['bulk']
            if act == 'suspend':
                n = qs.update(is_active=False)
            elif act == 'reinstate':
                n = qs.update(is_active=True)
            elif act == 'verify':
                n = qs.update(email_verified=True)
            else:
                n = 0
            audit(request, f'admin.bulk_{act}', f'{n} users: {ids[:30]}')
            messages.success(request, f'{n} user{"s" if n != 1 else ""} updated.')
            return redirect('admin-users')
        if request.POST.get('invite'):
            from apps.accounts.recovery import send_invite

            em = request.POST.get('email', '').strip().lower()
            nm = request.POST.get('name', '').strip()[:120]
            role = request.POST.get('role', 'support')
            if '@' not in em or not nm or role not in dict(U._meta.get_field('role').choices):
                messages.error(request, 'Enter a name, a valid email and a role.')
            elif U.objects.filter(email=em).exists():
                messages.error(
                    request,
                    'An account with that email already exists. Use "Send reset link" on its row.',
                )
            else:
                u = U.objects.create_user(
                    em, None, name=nm, role=role, is_staff=(role == 'admin'), email_verified=True
                )
                u.set_unusable_password()
                u.save()
                audit(request, 'admin.staff_invited', f'{em} as {role}')
                messages.success(
                    request,
                    (
                        f'Invitation sent to {em}.'
                        if send_invite(u, request.user.name)
                        else f'Account created, but the email could not be sent. Use "Send reset link" to retry once email is configured.'
                    ),
                )
            return redirect('admin-users')
        if request.POST.get('resetlink'):
            from apps.accounts.recovery import send_invite

            t = get_object_or_404(U, pk=request.POST['resetlink'])
            audit(request, 'admin.reset_link_sent', t.email)
            (
                messages.success(request, f'Password link sent to {t.email}.')
                if send_invite(t, request.user.name)
                else messages.error(request, 'Could not send the email. Check the email settings.')
            )
            return redirect('admin-users')
        u = get_object_or_404(U, pk=request.POST.get('uid'))
        if u.pk != request.user.pk:
            if request.POST.get('role') in dict(U._meta.get_field('role').choices):
                audit(
                    request, 'admin.role_changed', f'{u.email}: {u.role} -> {request.POST["role"]}'
                )
                u.role = request.POST['role']
                u.is_staff = u.role == 'admin'
                u.save()
            if 'toggle' in request.POST:
                u.is_active = not u.is_active
                u.save()
                audit(
                    request, 'admin.suspended' if not u.is_active else 'admin.reinstated', u.email
                )
        return redirect('admin-users')
    q = request.GET.get('q', '').strip()
    qs = U.objects.order_by('-date_joined')
    if q:
        qs = qs.filter(Q(email__icontains=q) | Q(name__icontains=q) | Q(phone__icontains=q))
    if request.GET.get('role'):
        qs = qs.filter(role=request.GET['role'])
    app = request.GET.get('app', '')
    if app in ('yes', 'no'):
        from apps.api.models import AppInstall

        has = AppInstall.objects.values('user_id')
        qs = qs.filter(pk__in=has) if app == 'yes' else qs.exclude(pk__in=has).filter(role__in=MEMBER_ROLES)
    users_page = paginate(request, qs, 25, 'page')
    users = list(users_page)
    from .adoption import install_map

    apps_by_user = install_map(users)
    for u in users:
        u.app = apps_by_user.get(u.pk, '')
    return render(
        request,
        'console/users.html',
        {
            'app': app,
            'users': users,
            'users_page': users_page,
            'roles': U._meta.get_field('role').choices,
            'q': q,
            'role': request.GET.get('role', ''),
        },
    )


@role_required('admin')
def admin_system(request):
    """Health snapshot and a full data backup (JSON, gzip)."""
    if request.GET.get('backup'):
        import gzip, io
        from django.core.management import call_command

        buf = io.StringIO()
        call_command(
            'dumpdata',
            'accounts',
            'marketplace',
            'logistics',
            'firms',
            'payments',
            'trust',
            'chat',
            'core',
            'ml',
            natural_foreign=True,
            indent=1,
            stdout=buf,
        )
        audit(request, 'admin.backup_downloaded', f'{len(buf.getvalue())} bytes')
        r = HttpResponse(gzip.compress(buf.getvalue().encode()), content_type='application/gzip')
        r['Content-Disposition'] = (
            f'attachment; filename="circularai-backup-{timezone.now():%Y%m%d-%H%M}.json.gz"'
        )
        return r
    from apps.payments import daraja
    from apps.core import sms
    from django.conf import settings

    chain_ok = verify_chain_cached()[0]
    checks = [
        ('Database', connection.vendor, True),
        (
            'M-Pesa STK push',
            'configured' if daraja.configured() else 'not configured',
            daraja.configured(),
        ),
        (
            'M-Pesa payouts (B2C)',
            'configured' if daraja.b2c_configured() else 'not configured',
            daraja.b2c_configured(),
        ),
        (
            'SMS (Africa\'s Talking)',
            'configured' if sms.configured() else 'not configured',
            sms.configured(),
        ),
        (
            'Google sign-in',
            'configured' if settings.OAUTH['google']['id'] else 'not configured',
            bool(settings.OAUTH['google']['id']),
        ),
        (
            'Facebook sign-in',
            'configured' if settings.OAUTH['facebook']['id'] else 'not configured',
            bool(settings.OAUTH['facebook']['id']),
        ),
        (
            'Debug mode',
            'ON (turn off in production)' if settings.DEBUG else 'off',
            not settings.DEBUG,
        ),
        ('Audit chain', 'intact' if chain_ok else 'BROKEN', chain_ok),
        (
            'Open errors',
            str(ErrorEvent.objects.filter(status='open').count()),
            not ErrorEvent.objects.filter(status='open').exists(),
        ),
    ]
    return render(request, 'console/system.html', {'checks': checks})


def _day(value):
    """Parse a YYYY-MM-DD value from the filter form. Returns None when empty or invalid."""
    try:
        return date.fromisoformat(value or '')
    except ValueError:
        return None


@role_required('admin')
def admin_audit(request):
    ok, bad = verify_chain_cached()
    q = request.GET.get('q', '').strip()
    day_from = _day(request.GET.get('from'))
    day_to = _day(request.GET.get('to'))

    qs = AuditLog.objects.all()
    if q:
        qs = qs.filter(Q(action__icontains=q) | Q(actor__icontains=q) | Q(detail__icontains=q))
    if day_from:
        qs = qs.filter(created__date__gte=day_from)
    if day_to:
        qs = qs.filter(created__date__lte=day_to)

    # Current filters as a query string, so the page links and CSV keep the same search.
    params = request.GET.copy()
    params.pop('page', None)
    params.pop('csv', None)
    qstr = params.urlencode()

    if request.GET.get('csv'):
        r = HttpResponse(content_type='text/csv')
        r['Content-Disposition'] = 'attachment; filename=audit.csv'
        w = csv.writer(r)
        w.writerow(['id', 'time', 'actor', 'role', 'action', 'detail', 'ip', 'hash'])
        for a in qs[:5000]:
            w.writerow(
                [a.id, a.created.isoformat(), a.actor, a.role, a.action, a.detail, a.ip, a.hash]
            )
        return r

    paginator = Paginator(qs, PAGE_SIZE)
    page = paginator.get_page(request.GET.get('page'))
    today = timezone.localdate()
    return render(
        request,
        'console/audit.html',
        {
            'page': page,
            'rows': page.object_list,
            'ok': ok,
            'bad': bad,
            'q': q,
            'total': AuditLog.objects.count(),
            'matched': paginator.count,
            'filtered': bool(q or day_from or day_to),
            'date_from': day_from.isoformat() if day_from else '',
            'date_to': day_to.isoformat() if day_to else '',
            'today': today.isoformat(),
            'week_ago': (today - timedelta(days=6)).isoformat(),
            'month_ago': (today - timedelta(days=29)).isoformat(),
            'qstr': qstr,
        },
    )


@role_required('admin', 'developer')
def admin_errors(request):
    if request.method == 'POST':
        e = get_object_or_404(ErrorEvent, pk=request.POST.get('id'))
        e.status = 'resolved' if e.status == 'open' else 'open'
        e.save()
        audit(request, 'error.' + e.status, f'#{e.pk}')
        return redirect('admin-errors')
    qs = ErrorEvent.objects.all()
    show = request.GET.get('show', 'all')
    if show == 'open':
        qs = qs.filter(status='open')
    elif show == 'critical':
        qs = qs.filter(severity='critical', status='open')
    return render(
        request,
        'console/errors.html',
        {
            'rows': paginate(request, qs.order_by('-last_seen', '-created'), 20),
            'show': show,
            'n_open': ErrorEvent.objects.filter(status='open').count(),
            'n_critical': ErrorEvent.objects.filter(severity='critical', status='open').count(),
        },
    )


@role_required('admin', 'developer')
def admin_error_detail(request, pk):
    """One grouped error. Notifications about it open this page."""
    e = get_object_or_404(ErrorEvent, pk=pk)
    if request.method == 'POST':
        e.status = 'resolved' if e.status == 'open' else 'open'
        e.save()
        audit(request, 'error.' + e.status, f'#{e.pk}')
        return redirect('admin-error', pk=e.pk)
    return render(request, 'console/error_detail.html', {'e': e})


@role_required('admin', 'developer', 'maintenance')
def admin_health(request):
    checks = []
    t = time.time()
    try:
        with connection.cursor() as c:
            c.execute('SELECT 1')
        checks.append(('Database', 'ok', f'{connection.vendor}, {(time.time() - t) * 1000:.0f} ms'))
    except Exception as e:
        checks.append(('Database', 'bad', str(e)[:80]))
    try:
        from asgiref.sync import async_to_sync
        from channels.layers import get_channel_layer

        cl = get_channel_layer()
        async_to_sync(cl.group_send)('health', {'type': 'noop'})
        checks.append(('Realtime layer', 'ok', type(cl).__name__))
    except Exception as e:
        checks.append(('Realtime layer', 'bad', str(e)[:80]))
    mv = ModelVersion.objects.filter(active=True, status='ready').first()
    checks.append(
        (
            'Waste classifier',
            'ok' if mv else 'warn',
            f'{mv.name}, val acc {mv.val_acc:.1%}' if mv else 'No active model: train one',
        )
    )
    from apps.payments import daraja

    checks.append(
        (
            'M-Pesa (Daraja)',
            'ok' if daraja.configured() else 'warn',
            'Configured' if daraja.configured() else 'Set MPESA_* in .env',
        )
    )
    d = shutil.disk_usage('/')
    checks.append(
        ('Disk', 'ok' if d.free / d.total > 0.1 else 'warn', f'{d.free / 1e9:.1f} GB free')
    )
    ok, bad = verify_chain_cached()
    checks.append(('Audit chain', 'ok' if ok else 'bad', 'Intact' if ok else f'Broken at #{bad}'))
    n = ErrorEvent.objects.filter(status='open').count()
    checks.append(('Open errors', 'ok' if n == 0 else 'warn', f'{n} unresolved'))
    return render(request, 'console/health.html', {'checks': checks})


@role_required('admin', 'analyst')
def admin_app_users(request):
    from . import adoption

    status = request.GET.get('status', '')
    platform = request.GET.get('platform', '')
    outdated = request.GET.get('outdated', '')
    summary, rows = adoption.app_users(status, platform, outdated)
    return render(
        request,
        'console/app_users.html',
        {
            's': summary,
            'rows': paginate(request, rows, 25),
            'status': status,
            'platform': platform,
            'outdated': outdated,
            'tiles': [
                ('Installs', summary['installs'], '?'),
                ('Online now', summary['online'], '?status=online'),
                ('Used this week', summary['week'], '?'),
                ('Need to update', summary['outdated'], '?outdated=yes'),
                ('Never opened the app', summary['never'], '/console/users/?app=no'),
            ],
        },
    )


@role_required('admin', 'analyst')
def admin_analytics(request):
    from . import adoption

    if request.method == 'POST' and request.POST.get('remind'):
        if request.user.role != 'admin':
            return HttpResponse(status=403)
        sent = adoption.send_reminders()
        audit(request, 'adoption.reminders', f"install {sent['install']}, scan {sent['scan']}")
        messages.success(
            request,
            f"Reminders sent: {sent['install']} to install the app, {sent['scan']} to scan a first item.",
        )
        return redirect('admin-analytics')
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
    fc = analytics.forecast()
    return render(
        request,
        'console/analytics.html',
        {
            'mats': mats,
            'areas': areas,
            'daily': daily,
            'fc': fc,
            'fc_json': json.dumps(fc),
            'by_mat': analytics.forecast_by('material'),
            'by_area': analytics.forecast_by('area'),
            'max_m': max([m['kg'] for m in mats] or [1]),
            'max_a': max([a['kg'] for a in areas] or [1]),
            'adoption': adoption.stats(),
            'to_remind': adoption.send_reminders(dry_run=True),
        },
    )


@role_required('admin', 'analyst')
def admin_warehouse(request):
    if request.method == 'POST':
        n = analytics.run_etl()
        audit(request, 'warehouse.etl', f'{n} facts')
        messages.success(request, f'ETL loaded {n} rows.')
        return redirect('admin-warehouse')
    r, c, data, (rf, cf, mf) = analytics.pivot(
        request.GET.get('rows', 'material'),
        request.GET.get('cols', 'area'),
        request.GET.get('measure', 'kg'),
    )
    if request.GET.get('csv'):
        resp = HttpResponse(content_type='text/csv')
        resp['Content-Disposition'] = 'attachment; filename=pivot.csv'
        w = csv.writer(resp)
        w.writerow([rf + '\\' + cf] + c)
        for x in r:
            w.writerow([x] + [round(data[x].get(y, 0), 1) for y in c])
        return resp
    table = [(x, [round(data[x].get(y, 0), 1) for y in c]) for x in r]
    return render(
        request,
        'console/warehouse.html',
        {
            'rows': r,
            'cols': c,
            'table': table,
            'facts': WarehouseFact.objects.count(),
            'rf': rf,
            'cf': cf,
            'mf': mf,
            'dims': ['material', 'area', 'status', 'owner_role'],
            'measures': ['kg', 'recoverable_kg', 'value_kes', 'co2_kg'],
        },
    )


@role_required('admin', 'analyst')
def admin_mining(request):
    try:
        k = min(max(int(request.GET.get('k', 3)), 2), 6)
    except ValueError:
        k = 3
    return render(
        request,
        'console/mining.html',
        {
            'clusters': analytics.kmeans(k),
            'rules': paginate(request, analytics.association_rules(), 8, 'rp'),
            'anoms': paginate(request, analytics.anomalies(), 8, 'ap'),
            'k': k,
        },
    )

def cron_reminders(request):
    """Called once a day by Vercel Cron (it sends 'Authorization: Bearer <CRON_SECRET>'). Sends the adoption reminders."""
    from django.conf import settings
    from . import adoption

    secret = getattr(settings, 'CRON_SECRET', '')
    import hmac

    if not secret or not hmac.compare_digest(request.headers.get('Authorization', ''), f'Bearer {secret}'):
        return HttpResponse(status=403)
    return JsonResponse(adoption.send_reminders())


@login_required
@require_POST
def web_app_ping(request):
    """The website, opened from the home-screen icon, tells us this member has installed it."""
    from apps.api.models import AppInstall

    if request.user.role in MEMBER_ROLES:
        AppInstall.objects.update_or_create(
            user=request.user, platform='web', defaults={'app_version': 'web'}
        )
    return JsonResponse({'ok': True})


def app_qr(request):
    """QR code (SVG) of the Android download link, shown on the landing page."""
    import io
    from django.conf import settings

    url = settings.APP_DOWNLOAD_URL
    if not url:
        return HttpResponse(status=404)
    try:
        import segno
    except ImportError:
        return HttpResponse(status=404)
    buf = io.BytesIO()
    segno.make(url, error='m').save(buf, kind='svg', scale=6, border=1, dark='#0b1b33', light='#ffffff')
    r = HttpResponse(buf.getvalue(), content_type='image/svg+xml')
    r['Cache-Control'] = 'public, max-age=86400'
    return r
