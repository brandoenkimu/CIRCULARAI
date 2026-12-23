"""What goes into each downloadable report (Excel, PDF or CSV). One builder per report key."""

from collections import Counter, defaultdict
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Count, Sum
from django.db.models.functions import TruncDate, TruncMonth

from .reports import Chart, Report, Table

TEXT, STATUS = 'text', 'status'


def _by(user):
    return getattr(user, 'name', '') or getattr(user, 'email', '')


def _sum(qs, field='amount'):
    return qs.aggregate(t=Sum(field))['t'] or 0


def ledger(user):
    from apps.payments.models import Transaction

    tx = Transaction.objects.select_related('payer', 'payee')
    rows = [
        (t.pk, t.created, t.get_kind_display(), t.status, t.payer.email if t.payer else 'Platform',
         t.payee.email if t.payee else 'Platform', t.amount, t.order_id or '', t.product_order_id or '', t.reference)
        for t in tx
    ]
    kind = Counter()
    kind_kes = Counter()
    month = defaultdict(int)
    for r in rows:
        kind[r[2]] += 1
        kind_kes[r[2]] += r[6]
        month[r[1].strftime('%Y-%m')] += r[6]
    q = Transaction.objects
    return Report(
        'ledger', 'Payment ledger', 'Every movement of money on the platform', by=_by(user),
        kpis=[
            ('Money received', _sum(q.filter(kind='payment_in')), 'money', 'M-Pesa payments in'),
            ('Collector fees', _sum(q.filter(kind='collection_fee')), 'money', 'earned by collectors'),
            ('Platform fees', _sum(q.filter(kind='platform_fee')), 'money', 'kept by CircularAI'),
            ('Owed / paid out', f"{_sum(q.filter(status='owed')):,} / {_sum(q.filter(status='paid')):,}", 'text', 'KES'),
        ],
        tables=[
            Table('Payment ledger', [('ID', 'int', 7), ('Date', 'datetime', 19), ('Type', TEXT, 18), ('Status', STATUS, 12), ('Payer', TEXT, 28),
                                     ('Payee', TEXT, 28), ('Amount', 'money', 14), ('Order', 'int', 8), ('Product order', 'int', 14), ('Reference', TEXT, 20)], rows, totals=(6,), sheet='Ledger'),
            Table('Amount by type', [('Type', TEXT, 24), ('Transactions', 'int', 14), ('Total', 'money', 16)], [(k, kind[k], kind_kes[k]) for k in sorted(kind, key=lambda k: -kind_kes[k])], totals=(1, 2), sheet='By type'),
            Table('Amount by month', [('Month', TEXT, 14), ('Total', 'money', 16)], sorted(month.items()), totals=(1,), sheet='By month'),
        ],
        charts=[Chart('donut', 'Amount by type', 1, 0, 2, 6), Chart('line', 'Amount by month', 2, 0, 1, 24)],
        notes=['Amounts are in Kenya shillings (KES). Owed means the platform still owes the payee; paid means it has been paid out.'],
    )


def earnings(user):
    from apps.payments.models import Transaction

    rows = []
    for u in get_user_model().objects.filter(role__in=['collector', 'manufacturer', 'generator']):
        q = Transaction.objects.filter(payee=u)
        if not q.exists():
            continue
        rows.append((u.name, u.email, u.get_role_display(), q.count(), _sum(q.filter(status='owed')), _sum(q.filter(status='paid')), q.filter(kind='collection_fee').count()))
    rows.sort(key=lambda r: -(r[4] + r[5]))
    return Report(
        'earnings', 'Earnings per user', 'What each member has earned, owed and been paid', by=_by(user),
        kpis=[('Members earning', len(rows), 'int', ''), ('Owed', sum(r[4] for r in rows), 'money', 'not yet paid out'),
              ('Paid out', sum(r[5] for r in rows), 'money', ''), ('Collection jobs', sum(r[6] for r in rows), 'int', '')],
        tables=[Table('Earnings per user', [('Name', TEXT, 24), ('Email', TEXT, 30), ('Role', TEXT, 14), ('Items', 'int', 9), ('Owed', 'money', 14), ('Paid', 'money', 14), ('Collection jobs', 'int', 16)], rows, totals=(3, 4, 5, 6), sheet='Earnings')],
        charts=[Chart('hbar', 'Top earners (owed)', 0, 0, 4, 10)],
    )


def recovered(user):
    from apps.marketplace.models import Listing

    rows = list(Listing.objects.annotate(m=TruncMonth('created')).values('m', 'material__name').annotate(kg=Sum('kg'), n=Count('id')).order_by('m', 'material__name'))
    table = [(r['m'].strftime('%Y-%m'), r['material__name'], r['n'], float(r['kg'])) for r in rows]
    mat, mon = defaultdict(float), defaultdict(float)
    for m, name, n, kg in table:
        mat[name] += kg
        mon[m] += kg
    total = sum(mat.values())
    return Report(
        'recovered', 'Recovered material', 'Material listed for recovery, by month and material', by=_by(user),
        kpis=[('Total listed', total, 'kg', 'kg'), ('Materials', len(mat), 'int', ''), ('Months covered', len(mon), 'int', ''), ('Listings', sum(t[2] for t in table), 'int', '')],
        tables=[
            Table('Recovered material by month', [('Month', TEXT, 12), ('Material', TEXT, 24), ('Listings', 'int', 12), ('Kg', 'kg', 12)], table, totals=(2, 3), sheet='Monthly'),
            Table('By material', [('Material', TEXT, 24), ('Kg', 'kg', 14)], sorted(mat.items(), key=lambda x: -x[1]), totals=(1,), sheet='By material'),
            Table('By month', [('Month', TEXT, 12), ('Kg', 'kg', 14)], sorted(mon.items()), totals=(1,), sheet='By month'),
        ],
        charts=[Chart('donut', 'Kg by material', 1, 0, 1, 8), Chart('line', 'Kg by month', 2, 0, 1, 24)],
    )


def orders(user):
    from apps.marketplace.models import Order

    qs = Order.objects.select_related('listing__material', 'listing__owner', 'buyer')
    rows = [(o.pk, o.created, o.listing.material.name, float(o.listing.kg), o.listing.owner.email, o.buyer.email, o.value, o.delivery_fee, o.status) for o in qs]
    st = Counter(r[8] for r in rows)
    return Report(
        'orders', 'Material orders', 'Orders placed by buyers', by=_by(user),
        kpis=[('Orders', len(rows), 'int', ''), ('Order value', sum(r[6] for r in rows), 'money', 'excluding delivery'), ('Delivery fees', sum(r[7] for r in rows), 'money', ''), ('Material', sum(r[3] for r in rows), 'kg', 'kg ordered')],
        tables=[Table('Material orders', [('Order', 'int', 8), ('Date', 'datetime', 19), ('Material', TEXT, 18), ('Kg', 'kg', 9), ('Seller', TEXT, 28), ('Buyer', TEXT, 28), ('Value', 'money', 14), ('Delivery', 'money', 12), ('Status', STATUS, 13)], rows, totals=(3, 6, 7), sheet='Orders'),
                Table('Orders by status', [('Status', TEXT, 18), ('Orders', 'int', 10)], st.most_common(), totals=(1,), sheet='By status')],
        charts=[Chart('donut', 'Orders by status', 1, 0, 1, 8)],
    )


def analytics_report(user):
    from apps.marketplace.models import Listing, Order

    from . import analytics

    mats = list(Listing.objects.values('material__name').annotate(kg=Sum('kg'), n=Count('id')).order_by('-kg'))
    areas = list(Listing.objects.values('area').annotate(kg=Sum('kg'), n=Count('id')).order_by('-kg'))
    daily = list(Order.objects.filter(status__in=['paid', 'collected', 'delivered']).annotate(d=TruncDate('created')).values('d').annotate(v=Sum('amount')).order_by('d'))
    fc = analytics.forecast()
    fc_rows = [(l, v, None, None, 'History') for l, v in fc['history']] + [(l, v, fc['lower'][i], fc['upper'][i], 'Forecast') for i, (l, v) in enumerate(fc['forecast'])]
    nxt = analytics.forecast_by('material')
    total = sum(float(m['kg']) for m in mats)
    return Report(
        'analytics', 'Analytics report', 'Material, areas, sales and forecast', by=_by(user),
        kpis=[('Total listed', total, 'kg', 'kg'), ('Materials', len(mats), 'int', ''), ('Areas', len(areas), 'int', ''), ('Paid order value', sum(d['v'] for d in daily), 'money', 'all time')],
        tables=[
            Table('Material listed', [('Material', TEXT, 24), ('Listings', 'int', 11), ('Kg', 'kg', 12)], [(m['material__name'], m['n'], float(m['kg'])) for m in mats], totals=(1, 2), sheet='Materials'),
            Table('Listed by area', [('Area', TEXT, 24), ('Listings', 'int', 11), ('Kg', 'kg', 12)], [(a['area'], a['n'], float(a['kg'])) for a in areas], totals=(1, 2), sheet='Areas'),
            Table('Paid orders per day', [('Day', 'date', 14), ('Value', 'money', 14)], [(d['d'], d['v']) for d in daily], totals=(1,), sheet='Daily orders'),
            Table('Forecast: kg listed per month', [('Month', TEXT, 12), ('Kg', 'kg', 12), ('Low (80%)', 'kg', 12), ('High (80%)', 'kg', 12), ('Type', TEXT, 12)], fc_rows, sheet='Forecast'),
            Table('Next month by material', [('Material', TEXT, 22), ('Expected kg', 'kg', 13), ('Low', 'kg', 10), ('High', 'kg', 10), ('Change %', 'pct', 11)], [(n['name'], n['next'], n['low'], n['high'], n['change_pct']) for n in nxt], sheet='Next month'),
        ],
        charts=[Chart('hbar', 'Kg listed by material', 0, 0, 2, 10), Chart('donut', 'Share by area', 1, 0, 2, 8), Chart('line', 'Paid orders per day', 2, 0, 1, 30), Chart('bar', 'Forecast (kg per month)', 3, 0, 1, 12)],
        notes=[fc.get('note', '')] if fc.get('note') else [],
    )


def adoption_report(user):
    from . import adoption

    s = adoption.stats()
    total = s['members'] or 1
    return Report(
        'adoption', 'Adoption report', 'Sign-ups, installs and active members', by=_by(user),
        kpis=[('Members', s['members'], 'int', f"+{s['signups_7d']} this week"), ('Installed the app', s['installed'], 'int', f"{s['installed_pct']}% of members"),
              ('Active this week', s['active_7d'], 'int', f"{s['active_7d_pct']}% of members"), ('Scanned once', s['scanned'], 'int', f"{s['scanned_pct']}% of members")],
        tables=[
            Table('From sign-up to first listing', [('Stage', TEXT, 28), ('Members', 'int', 12), ('Share of members', 'pct', 18)], [(l, n, round(100 * n / total, 1)) for l, n in s['funnel']], sheet='Funnel'),
            Table('Where members installed', [('Platform', TEXT, 20), ('Members', 'int', 12)], [('Android', s['android']), ('iPhone', s['ios']), ('Web app', s['web_app']), ('Not installed', s['not_installed'])], totals=(1,), sheet='Platforms'),
            Table('Sign-ups, last 30 days', [('Day', TEXT, 14), ('New members', 'int', 14)], [(d['day'], d['n']) for d in s['daily']], totals=(1,), sheet='Sign-ups'),
        ],
        charts=[Chart('hbar', 'Sign-up to first listing', 0, 0, 1, 6), Chart('donut', 'Where members installed', 1, 0, 1, 4), Chart('line', 'Sign-ups per day', 2, 0, 1, 30)],
        notes=['An install is counted when the member opens the app after signing in.'],
    )


def mining_report(user):
    from . import analytics

    cl, rules, an = analytics.kmeans(3), analytics.association_rules(), analytics.anomalies()
    return Report(
        'mining', 'Data mining report', 'Clusters, association rules and weight anomalies', by=_by(user),
        kpis=[('Clusters', len(cl), 'int', 'k-means, k = 3'), ('Association rules', len(rules), 'int', ''), ('Weight anomalies', len(an), 'int', '|z| of 2 or more'), ('Listings clustered', sum(c['size'] for c in cl), 'int', '')],
        tables=[
            Table('k-means clusters of listings', [('Cluster', 'int', 9), ('Listings', 'int', 10), ('Average kg', 'kg', 12), ('Quality', 'kg', 10), ('Value (KES)', 'money', 14), ('Main materials', TEXT, 30)], [(c['id'], c['size'], c['kg'], c['quality'], c['value'], ', '.join(f'{m} ({n})' for m, n in c['materials'])) for c in cl], sheet='Clusters'),
            Table('Association rules', [('If seller sells', TEXT, 22), ('Also sells', TEXT, 22), ('Support', 'kg', 10), ('Confidence', 'kg', 11), ('Lift', 'kg', 9)], [(r['if'], r['then'], r['support'], r['confidence'], r['lift']) for r in rules], sheet='Rules'),
            Table('Weight anomalies', [('Listing', 'int', 9), ('Material', TEXT, 20), ('Kg', 'kg', 10), ('z-score', 'kg', 10)], [(a['id'], a['material'], a['kg'], a['z']) for a in an], sheet='Anomalies'),
        ],
        charts=[Chart('bar', 'Listings per cluster', 0, 0, 1, 6)],
        notes=['Anomalies are listings whose weight is far from the usual for their material: possible entry errors worth a check.'],
    )


def errors_report(user):
    from .models import ErrorEvent

    qs = list(ErrorEvent.objects.order_by('-last_seen', '-created')[:2000])
    kinds = Counter()
    for e in qs:
        kinds[e.kind] += e.count
    return Report(
        'errors', 'Error log', 'Failures recorded on the site, grouped by kind and page', by=_by(user),
        kpis=[('Open', sum(1 for e in qs if e.status == 'open'), 'int', ''), ('Critical open', sum(1 for e in qs if e.status == 'open' and e.severity == 'critical'), 'int', ''), ('Groups', len(qs), 'int', ''), ('Total occurrences', sum(e.count for e in qs), 'int', '')],
        tables=[
            Table('Errors', [('ID', 'int', 7), ('Severity', STATUS, 11), ('Status', STATUS, 11), ('Kind', TEXT, 22), ('Page', TEXT, 30), ('Times', 'int', 8), ('First seen', 'datetime', 19), ('Last seen', 'datetime', 19), ('Message', TEXT, 50)], [(e.pk, e.severity, e.status, e.kind, e.path, e.count, e.created, e.last_seen or e.created, e.message[:200]) for e in qs], sheet='Errors'),
            Table('Occurrences by kind', [('Kind', TEXT, 26), ('Times', 'int', 10)], kinds.most_common(12), sheet='By kind'),
        ],
        charts=[Chart('hbar', 'Occurrences by kind', 1, 0, 1, 10)],
    )


def audit_report(user):
    from .models import AuditLog
    from .audit import verify_chain

    ok, bad = verify_chain()
    qs = list(AuditLog.objects.all()[:5000])
    acts = Counter(a.action.split('.')[0] for a in qs)
    return Report(
        'audit', 'Audit log', 'Tamper-evident history of important actions (latest 5,000)', by=_by(user),
        kpis=[('Entries shown', len(qs), 'int', ''), ('Total entries', AuditLog.objects.count(), 'int', ''), ('Chain', 'Intact' if ok else f'BROKEN at #{bad}', 'text', 'hash check'), ('Actors', len({a.actor for a in qs}), 'int', '')],
        tables=[
            Table('Audit log', [('ID', 'int', 8), ('Time', 'datetime', 19), ('Actor', TEXT, 28), ('Role', TEXT, 12), ('Action', TEXT, 26), ('Detail', TEXT, 50), ('IP', TEXT, 16)], [(a.pk, a.created, a.actor, a.role, a.action, a.detail, a.ip or '') for a in qs], sheet='Audit'),
            Table('Entries by area', [('Area', TEXT, 20), ('Entries', 'int', 10)], acts.most_common(10), sheet='By area'),
        ],
        charts=[Chart('donut', 'Entries by area', 1, 0, 1, 8)],
    )


def members_report(user):
    from apps.api.models import AppInstall

    from .adoption import install_map

    us = list(get_user_model().objects.all().order_by('-date_joined')[:5000])
    apps_ = install_map(us)
    roles = Counter(u.get_role_display() for u in us)
    return Report(
        'members', 'Members and staff', 'Everyone with an account', by=_by(user),
        kpis=[('Accounts', len(us), 'int', ''), ('Active', sum(1 for u in us if u.is_active), 'int', ''), ('Have the app', sum(1 for u in us if u.pk in apps_), 'int', ''), ('Roles', len(roles), 'int', '')],
        tables=[
            Table('Members and staff', [('Name', TEXT, 24), ('Email', TEXT, 30), ('Role', TEXT, 14), ('Status', STATUS, 11), ('Joined', 'date', 14), ('Last seen', 'datetime', 19), ('Mobile app', TEXT, 18)],
                  [(u.name, u.email, u.get_role_display(), 'active' if u.is_active else 'suspended', u.date_joined, u.last_seen, apps_.get(u.pk, 'Not installed')) for u in us], sheet='Members'),
            Table('Accounts by role', [('Role', TEXT, 20), ('Accounts', 'int', 10)], roles.most_common(), totals=(1,), sheet='By role'),
        ],
        charts=[Chart('donut', 'Accounts by role', 1, 0, 1, 10)],
    )


def app_users_report(user):
    from . import adoption

    s, rows = adoption.app_users()
    names = {'online': 'Online now', 'today': 'Used today', 'week': 'Used this week', 'idle': 'Inactive 7+ days'}
    return Report(
        'appusers', 'App users', 'Who installed the app, who is using it now, and who needs to update', by=_by(user),
        kpis=[('Installs', s['installs'], 'int', f"{s['people']} people"), ('Online now', s['online'], 'int', 'in the last 6 minutes'),
              ('Used this week', s['week'], 'int', ''), ('Need to update', s['outdated'], 'int', 'on an old version')],
        tables=[
            Table('App users', [('Name', TEXT, 24), ('Email', TEXT, 30), ('Role', TEXT, 14), ('Installed on', TEXT, 20), ('Version', TEXT, 10), ('Newest', TEXT, 10), ('Update needed', TEXT, 14), ('Usage', TEXT, 18), ('First opened', 'datetime', 19), ('Last used', 'datetime', 19)],
                  [(r['name'], r['email'], r['role'], r['label'], r['version'], r['latest'], 'Yes' if r['outdated'] else 'No', names[r['status']], r['first_seen'], r['last_seen']) for r in rows], sheet='App users'),
            Table('Usage', [('Usage', TEXT, 22), ('People', 'int', 10)], [('Online now', s['online']), ('Used today', s['today'] - s['online']), ('Used this week', s['week'] - s['today']), ('Inactive 7+ days', s['idle'])], totals=(1,), sheet='Usage'),
            Table('Versions', [('Status', TEXT, 22), ('Installs', 'int', 10)], [('Up to date', s['current']), ('Need to update', s['outdated'])], sheet='Versions'),
        ],
        charts=[Chart('donut', 'Usage', 1, 0, 1, 4), Chart('donut', 'Up to date or old', 2, 0, 1, 2)],
        notes=[f"Members who never opened the app: {s['never']}. Newest versions: " + ', '.join(f'{k} {v}' for k, v in s['latest'].items() if v)],
    )


# key -> (roles allowed, builder, label)
REPORTS = {
    'ledger': (('admin',), ledger, 'Full payment ledger'),
    'earnings': (('admin',), earnings, 'Earnings per user'),
    'recovered': (('admin',), recovered, 'Recovered material'),
    'orders': (('admin',), orders, 'Material orders'),
    'analytics': (('admin', 'analyst'), analytics_report, 'Analytics report'),
    'adoption': (('admin', 'analyst'), adoption_report, 'Adoption report'),
    'mining': (('admin', 'analyst'), mining_report, 'Data mining report'),
    'errors': (('admin', 'developer'), errors_report, 'Error log'),
    'audit': (('admin',), audit_report, 'Audit log'),
    'members': (('admin',), members_report, 'Members and staff'),
    'appusers': (('admin', 'analyst'), app_users_report, 'App users'),
}
