"""Everything else the website offers: ratings and disputes, firms and products, deliveries,
live pickup tracking, receipts, impact, surveys, help and phone push registration."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from apps.accounts.models import AREAS, normalise_phone
from apps.core.audit import audit, notify
from apps.logistics import dispatch
from apps.logistics.models import CollectorProfile, Pickup
from apps.marketplace.matching import km, point
from apps.marketplace.models import Listing, Material, Order
from apps.payments import ledger
from . import ser
from .core import data, endpoint, err
from .models import DeviceToken

U = get_user_model()
MEMBERS = ('generator', 'collector', 'buyer', 'manufacturer')


# --------------------------------------------------------------------- push devices
@endpoint('POST', rate=('device', 20, 3600), staff='any')
def device(request):
    """Register (or with {"remove": true} forget) this phone's Firebase token."""
    d = data(request)
    token = str(d.get('token', '')).strip()
    if not 20 <= len(token) <= 300:
        return err('Bad device token.')
    if d.get('remove') in (True, 'true', '1', 1):
        DeviceToken.objects.filter(token=token, user=request.user).delete()
        return JsonResponse({'ok': True})
    DeviceToken.objects.update_or_create(
        token=token,
        defaults={'user': request.user, 'platform': str(d.get('platform', ''))[:10]},
    )
    return JsonResponse({'ok': True})


def _vt(v):
    """'1.2.3' -> (1, 2, 3); anything unreadable -> (0,)."""
    try:
        return tuple(int(x) for x in str(v).strip().split('+')[0].split('.')[:3])
    except ValueError:
        return (0,)


@endpoint('POST', rate=('appping', 120, 3600), staff='any')
def app_ping(request):
    """The app calls this when it opens. It records that this member has the app (platform + version) and answers
    whether a newer version exists: {update: bool, required: bool, latest, url, notes}."""
    from django.conf import settings
    from .models import AppInstall, AppRelease

    d = data(request)
    platform = str(d.get('platform', '')).lower()[:10]
    platform = platform if platform in ('android', 'ios') else 'android'
    version = str(d.get('version', '')).strip()[:20]
    if request.user.role in MEMBERS and version:
        AppInstall.objects.update_or_create(
            user=request.user, platform=platform, defaults={'app_version': version}
        )
    rel = AppRelease.objects.filter(platform=platform).first()
    latest = (rel.version if rel else settings.APP_VERSION) or ''
    floor = (rel.min_version if rel else settings.APP_MIN_VERSION) or ''
    url = (rel.url if rel and rel.url else settings.APP_DOWNLOAD_URL) or ''
    mine = _vt(version)
    return JsonResponse(
        {
            'update': bool(latest and url and version and mine < _vt(latest)),
            'required': bool(floor and url and version and mine < _vt(floor)),
            'latest': latest,
            'url': url,
            'notes': rel.notes if rel else '',
        }
    )


# ----------------------------------------------------------------- reviews, disputes
def _parties(user, kind, ref):
    """The other person in a finished job the user took part in (same rules as the website)."""
    from apps.firms.models import ProductOrder

    if kind == 'pickup':
        p = get_object_or_404(Pickup, pk=ref, status='delivered')
        if user == p.generator and p.collector:
            return p.collector
        if user == p.collector:
            return p.generator
    elif kind == 'product':
        o = get_object_or_404(
            ProductOrder.objects.select_related('product__firm__owner'), pk=ref, status='fulfilled'
        )
        if user == o.buyer:
            return o.product.firm.owner
        if user == o.product.firm.owner:
            return o.buyer
    elif kind == 'order':
        o = get_object_or_404(Order, pk=ref, status='delivered')
        if user == o.buyer:
            return o.listing.owner
        if user == o.listing.owner:
            return o.buyer
    from django.core.exceptions import PermissionDenied

    raise PermissionDenied


@endpoint('GET', 'POST', roles=MEMBERS, rate=('review', 20, 60))
def review(request, kind, ref):
    from apps.trust.models import Review, rating

    other = _parties(request.user, kind, ref)
    mine = Review.objects.filter(rater=request.user, kind=kind, ref=ref).first()
    if request.method == 'POST':
        if mine:
            return err('You already reviewed this.', 409)
        try:
            stars = int(data(request).get('stars', 0))
        except (TypeError, ValueError):
            stars = 0
        if not 1 <= stars <= 5:
            return err('Choose 1 to 5 stars.')
        mine = Review.objects.create(
            rater=request.user,
            ratee=other,
            kind=kind,
            ref=ref,
            stars=stars,
            comment=str(data(request).get('comment', ''))[:300],
        )
        audit(request, 'review.created', f'{kind} #{ref} -> {other.email} {stars}* (app)')
        notify(
            other, 'You received a review', f'{stars} stars from {request.user.name}', '/profile/'
        )
    return JsonResponse(
        {
            'other': {**ser.person(other), 'rating': rating(other)},
            'mine': {'stars': mine.stars, 'comment': mine.comment} if mine else None,
        }
    )


@endpoint('POST', roles=MEMBERS, rate=('dispute', 10, 60))
def dispute(request, kind, ref):
    from apps.firms.models import ProductOrder
    from apps.trust.models import Dispute

    u = request.user
    if kind == 'pickup':
        p = get_object_or_404(Pickup, pk=ref)
        if u not in (p.generator, p.collector):
            raise Http404
        against = p.collector if u == p.generator else p.generator
    elif kind == 'product':
        o = get_object_or_404(ProductOrder.objects.select_related('product__firm__owner'), pk=ref)
        if u not in (o.buyer, o.product.firm.owner):
            raise Http404
        against = o.product.firm.owner if u == o.buyer else o.buyer
    elif kind == 'order':
        o = get_object_or_404(Order, pk=ref)
        if u not in (o.buyer, o.listing.owner):
            raise Http404
        against = o.listing.owner if u == o.buyer else o.buyer
    else:
        raise Http404
    reason = str(data(request).get('reason', '')).strip()
    if len(reason) < 10:
        return err('Please describe the problem in a sentence or two.')
    Dispute.objects.create(raised_by=u, against=against, kind=kind, ref=ref, reason=reason[:400])
    audit(request, 'dispute.raised', f'{kind} #{ref} (app)')
    for a in U.objects.filter(role__in=['admin', 'support'], is_active=True):
        notify(a, 'New dispute', f'{kind} #{ref}: {reason[:60]}', '/console/disputes/')
    return JsonResponse({'ok': True}, status=201)


# ------------------------------------------------------------------ firms and products
def _firm_json(f, me=None):
    out = {
        'id': f.pk,
        'name': f.name,
        'area': f.area,
        'about': f.about,
        'radius_km': f.radius_km,
        'verified': f.verified,
        'lat': round(f.point[0], 3),
        'lon': round(f.point[1], 3),
        'materials': [{'id': m.pk, 'name': m.name} for m in f.materials.all()],
    }
    if me:
        out['dist_km'] = f.distance(me)
        out['in_range'] = f.serves(me)
    return out


@endpoint('GET', auth=False)
def firms(request):
    from apps.firms.models import Firm
    from .core import _bearer

    t = _bearer(request)
    me = point(t.user) if t else None
    rows = [
        _firm_json(f, me) for f in Firm.objects.filter(verified=True).prefetch_related('materials')
    ]
    if me:
        rows.sort(key=lambda r: r['dist_km'])
    return JsonResponse({'items': rows})


@endpoint('GET', auth=False)
def firm_detail(request, pk):
    from apps.firms.models import Firm
    from .core import _bearer

    f = get_object_or_404(Firm, pk=pk, verified=True)
    t = _bearer(request)
    out = _firm_json(f, point(t.user) if t else None)
    out['products'] = [
        ser.product(request, p)
        for p in f.products.filter(active=True, stock__gt=0).select_related('firm')
    ]
    return JsonResponse({'firm': out})


@endpoint('GET', 'POST', roles=('manufacturer',))
def my_firm(request):
    """The manufacturer's own firm. POST registers or updates it (an administrator verifies it)."""
    from apps.firms.forms import FirmForm

    firm = getattr(request.user, 'firm', None)
    if request.method == 'POST':
        d = data(request)
        ids = d.get('materials') or []
        post = {k: v for k, v in d.items() if k != 'materials'}
        from django.http import QueryDict

        q = QueryDict(mutable=True)
        q.update(post)
        q.setlist('materials', [str(i) for i in ids])
        f = FirmForm(q, instance=firm)
        if not f.is_valid():
            errors = {k: v[0] for k, v in f.errors.items()}
            return err(next(iter(errors.values())), 400, fields=errors)
        new = firm is None
        firm = f.save(commit=False)
        firm.owner = request.user
        firm.save()
        f.save_m2m()
        audit(request, 'firm.registered' if new else 'firm.updated', f'{firm.name} (app)')
    if not firm:
        return JsonResponse({'firm': None})
    out = _firm_json(firm)
    me = firm.point
    supply = []
    for l in Listing.objects.filter(
        status='open', material__in=firm.materials.all()
    ).select_related('material', 'owner'):
        dist = firm.distance(point(l))
        if dist <= firm.radius_km:
            supply.append(ser.listing(request, l, {'dist_km': dist}))
    supply.sort(key=lambda r: r['dist_km'])
    out['supply'] = supply[:10]
    out['products'] = [
        {**ser.product(request, p), 'active': p.active, 'made_from': p.made_from_id}
        for p in firm.products.select_related('firm')
    ]
    out['lat'], out['lon'] = me
    return JsonResponse({'firm': out})


@endpoint('POST', roles=('manufacturer',), rate=('product-edit', 30, 3600))
def product_save(request, pk=None):
    from apps.firms.forms import ProductForm
    from apps.firms.models import Product

    firm = getattr(request.user, 'firm', None)
    if not firm:
        return err('Register your firm first.', 409)
    p = get_object_or_404(Product, pk=pk, firm=firm) if pk else None
    post = request.POST.copy()
    if 'active' in post:
        post['active'] = '' if post['active'] in ('false', '0', 'off') else 'on'
    elif p:
        post['active'] = 'on' if p.active else ''
    else:
        post['active'] = 'on'
    f = ProductForm(post, request.FILES, instance=p)
    if not f.is_valid():
        errors = {k: v[0] for k, v in f.errors.items()}
        return err(next(iter(errors.values())), 400, fields=errors)
    o = f.save(commit=False)
    o.firm = firm
    o.save()
    audit(request, 'product.saved', f'{o.name} (app)')
    return JsonResponse({'product': ser.product(request, o)}, status=201 if not pk else 200)


@endpoint('GET', roles=MEMBERS)
def product_orders_all(request):
    """Orders you placed, plus (for firms) orders for your products."""
    from apps.firms.models import ProductOrder

    u = request.user
    rows = ProductOrder.objects.filter(Q(buyer=u) | Q(product__firm__owner=u)).select_related(
        'product__firm', 'buyer'
    )[:100]
    items = []
    for o in rows:
        j = ser.product_order(o)
        j['as_seller'] = o.product.firm.owner_id == u.pk
        j['buyer'] = ser.person(o.buyer)
        items.append(j)
    return JsonResponse({'items': items})


@endpoint('GET', roles=MEMBERS)
def product_order_detail(request, pk):
    from apps.firms.models import ProductOrder

    o = get_object_or_404(ProductOrder.objects.select_related('product__firm', 'buyer'), pk=pk)
    if request.user.pk not in (o.buyer_id, o.product.firm.owner_id):
        raise Http404
    j = ser.product_order(o)
    j['as_seller'] = o.product.firm.owner_id == request.user.pk
    j['buyer'] = ser.person(o.buyer)
    return JsonResponse({'order': j})


@endpoint('POST', roles=('manufacturer',))
def handover(request, pk):
    from apps.firms.models import ProductOrder

    o = get_object_or_404(
        ProductOrder, pk=pk, product__firm__owner=request.user, status='paid', delivery_fee=0
    )
    o.status = 'fulfilled'
    o.save()
    ledger.settle_product(o, request)
    notify(
        o.buyer,
        'Order handed over',
        f'{o.qty} x {o.product.name} from {o.product.firm.name}',
        '/product-orders/',
    )
    return JsonResponse({'ok': True})


# ---------------------------------------------------------------------- deliveries
@endpoint('POST', roles=('collector',))
def delivery_accept(request, pk):
    from apps.firms.models import Delivery

    d = get_object_or_404(
        Delivery.objects.select_related('product_order__product__firm'), pk=pk, status='open'
    )
    cp, _ = CollectorProfile.objects.get_or_create(user=request.user)
    if (
        not cp.on_duty
        or km(dispatch.collector_point(cp), d.product_order.product.firm.point) > cp.radius_km
    ):
        return err('This delivery starts outside your service radius, or you are off duty.', 409)
    if Delivery.objects.filter(pk=pk, status='open').update(
        status='assigned', collector=request.user
    ):
        notify(
            d.product_order.buyer,
            'Delivery on the way',
            f'{request.user.name} will deliver your {d.product_order.product.name}',
            f'/product-orders/{d.product_order_id}/',
        )
        audit(request, 'delivery.accepted', f'#{d.pk} (app)')
    return JsonResponse({'ok': True})


@endpoint('POST', roles=('collector',))
def delivery_done(request, pk):
    from apps.firms.models import Delivery

    d = get_object_or_404(
        Delivery.objects.select_related('product_order'),
        pk=pk,
        collector=request.user,
        status='assigned',
    )
    d.status = 'delivered'
    d.save()
    po = d.product_order
    po.status = 'fulfilled'
    po.save()
    ledger.settle_product(po, request, collector=request.user)
    notify(
        po.buyer, 'Order delivered', f'{po.qty} x {po.product.name}', f'/product-orders/{po.pk}/'
    )
    return JsonResponse({'ok': True})


@endpoint('GET', roles=('collector',))
def deliveries(request):
    from apps.firms.models import Delivery

    cp, _ = CollectorProfile.objects.get_or_create(user=request.user)
    here = dispatch.collector_point(cp)
    qs = Delivery.objects.select_related('product_order__product__firm', 'product_order__buyer')

    def row(d):
        po = d.product_order
        return {
            'id': d.pk,
            'status': d.status,
            'product': po.product.name,
            'qty': po.qty,
            'firm': po.product.firm.name,
            'firm_area': po.product.firm.area,
            'fee': po.delivery_fee,
            'dist_km': round(km(here, po.product.firm.point), 1),
            'buyer': ser.person(po.buyer),
        }

    open_rows = [row(d) for d in qs.filter(status='open') if row(d)['dist_km'] <= cp.radius_km]
    return JsonResponse(
        {
            'open': open_rows,
            'mine': [row(d) for d in qs.filter(collector=request.user, status='assigned')],
        }
    )


# --------------------------------------------------------------------- live tracking
@endpoint('GET', roles=MEMBERS, rate=('where', 120, 60))
def where(request, pk):
    p = get_object_or_404(Pickup.objects.select_related('collector__collector'), pk=pk)
    if request.user not in (p.generator, p.collector):
        raise Http404
    cp = getattr(p.collector, 'collector', None) if p.collector else None
    live = bool(
        cp
        and cp.located
        and cp.lat is not None
        and (timezone.now() - cp.located).total_seconds() < 180
    )
    dest = dispatch.pickup_point(p)
    return JsonResponse(
        {
            'status': p.status,
            'name': p.collector.name if p.collector else '',
            'live': live,
            'lat': cp.lat if cp else None,
            'lon': cp.lon if cp else None,
            'dest': {'lat': dest[0], 'lon': dest[1]},
            'dist': round(km((cp.lat, cp.lon), dest), 1) if live else None,
        }
    )


# ---------------------------------------------------------------- receipts, impact
@endpoint('GET', roles=MEMBERS)
def receipt(request, pk):
    from apps.payments.models import Payment

    p = get_object_or_404(Payment.objects.select_related('order', 'product_order'), pk=pk)
    if p.status != 'success' or request.user.pk != p.buyer.pk:
        raise Http404
    what = f'Order #{p.order_id}' if p.order_id else f'Product order #{p.product_order_id}'
    return JsonResponse(
        {
            'receipt': {
                'id': p.pk,
                'what': what,
                'amount': p.amount,
                'mpesa_code': p.receipt,
                'phone': f'{p.phone[:5]}***{p.phone[-3:]}',
                'paid_at': timezone.localtime(p.updated).isoformat(),
                'payer': request.user.name,
            }
        }
    )


@endpoint('GET', auth=False)
def impact(request):
    from apps.core.impact import _totals

    sold = _totals(Listing.objects.filter(status='sold'))
    return JsonResponse(
        {
            **sold,
            'members': {
                'generators': U.objects.filter(role='generator').count(),
                'collectors': U.objects.filter(role='collector').count(),
                'recyclers': U.objects.filter(role__in=['buyer', 'manufacturer']).count(),
            },
        }
    )


@endpoint('GET', roles=MEMBERS)
def certificate(request):
    """A signed link to the public certificate page for this member's sold material."""
    from apps.core.impact import SALT, _totals

    t = _totals(Listing.objects.filter(owner=request.user, status='sold'))
    token = signing.dumps(
        {
            'n': request.user.name,
            'kg': t['recovered_kg'],
            'co2': t['co2'],
            'd': timezone.localdate().isoformat(),
        },
        salt=SALT,
    )
    return JsonResponse({**t, 'path': f'/certificate/{token}/'})


# ------------------------------------------------------------------ survey and help
@endpoint('GET', 'POST', roles=MEMBERS, rate=('survey', 10, 3600))
def survey(request):
    """System Usability Scale: ten answers from 1 to 5."""
    from apps.core.models import SurveyResponse
    from apps.core.surveys import SUS_ITEMS, SUS_TASKS, sus_score

    if request.method == 'GET':
        return JsonResponse(
            {'items': SUS_ITEMS, 'tasks': [{'id': k, 'label': v} for k, v in SUS_TASKS]}
        )
    d = data(request)
    answers = {}
    try:
        for i in range(1, 11):
            v = int(d[f'q{i}'])
            if not 1 <= v <= 5:
                raise ValueError
            answers[f'q{i}'] = v
    except (KeyError, TypeError, ValueError):
        return err('Please answer every question.')
    answers['tasks'] = [t for t, _ in SUS_TASKS if t in (d.get('tasks') or [])]
    answers['comment'] = str(d.get('comment', ''))[:600]
    SurveyResponse.objects.create(
        kind='sus',
        user=request.user,
        role=request.user.role,
        answers=answers,
        score=sus_score(answers),
    )
    return JsonResponse({'ok': True}, status=201)


@endpoint('GET', auth=False)
def help_faq(request):
    from apps.core.helpdesk import FAQ

    return JsonResponse(
        {
            'sections': [
                {'title': t, 'items': [{'q': q, 'a': a} for q, a in rows]} for t, rows in FAQ
            ]
        }
    )
