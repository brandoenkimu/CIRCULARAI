"""Scan, listings, orders, M-Pesa payment and manufacturer products."""

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404
from apps.accounts.models import AREAS, normalise_phone
from apps.core.audit import audit, notify
from apps.marketplace.forms import ListingForm
from apps.marketplace.matching import km, point, score
from apps.marketplace.models import Listing, Order
from apps.ml import service
from apps.ml.models import ScanRecord
from . import ser
from .core import data, endpoint, err

BUYERS = ('buyer', 'manufacturer')


# --------------------------------------------------------------------------- scan
@endpoint('POST', rate=('scan', 20, 60))
def scan(request):
    """multipart: image (jpeg/png/webp, up to 6 MB), optional kg and quality."""
    f = request.FILES.get('image')
    if not f:
        return err('Attach a photo in the "image" field.')
    if f.size > 6 * 1024 * 1024:
        return err('Photo is larger than 6 MB.', 413)
    raw = f.read()
    try:
        r = service.classify(raw)
    except ValueError as e:
        return err(str(e))
    except RuntimeError as e:
        return err(str(e), 503)
    try:
        kg = min(max(float(request.POST.get('kg', 1)), 0.1), 50000)
        q = min(max(float(request.POST.get('quality', 0.8)), 0.3), 1)
    except ValueError:
        kg, q = 1.0, 0.8
    rec = ScanRecord(
        user=request.user,
        predicted=r['label'],
        confidence=r['confidence'],
        probs=r['probs'],
        est_kg=kg,
        model_id=r['model_id'],
    )
    rec.image.save(f'{request.user.pk}.jpg', ContentFile(raw), save=True)
    audit(request, 'scan.classified', f"{r['label']} {r['confidence']:.2f} (app)")
    mv = service.active_model()
    return JsonResponse(
        {
            **r,
            'scan_id': rec.pk,
            'estimate': service.estimate(r['label'], kg, q),
            'low_confidence': r['confidence'] < 0.55,
            'classes': (mv.meta or {}).get('classes', []) if mv else [],
        }
    )


@endpoint('POST')
def scan_feedback(request, pk):
    from django.conf import settings

    s = get_object_or_404(ScanRecord, pk=pk, user=request.user)
    label = str(data(request).get('label', ''))
    mv = service.active_model()
    if label not in ((mv.meta or {}).get('classes', []) if mv else []):
        return err('Unknown class.')
    s.corrected = label
    s.save()
    try:  # best effort: a read-only host (Vercel) cannot keep the file, the corrected label is still saved
        d = settings.ML_FEEDBACK / label
        d.mkdir(parents=True, exist_ok=True)
        (d / f'scan{s.pk}.jpg').write_bytes(s.image.read())
    except OSError:
        pass
    audit(request, 'scan.feedback', f'#{s.pk}: {s.predicted} -> {label} (app)')
    return JsonResponse({'ok': True})


@endpoint('GET')
def scan_history(request):
    rows = request.user.scans.all()[:30]
    return JsonResponse(
        {
            'items': [
                {
                    'id': s.pk,
                    'label': s.corrected or s.predicted,
                    'confidence': s.confidence,
                    'kg': s.est_kg,
                    'photo': ser.photo(request, s.image),
                    'created': s.created.isoformat(),
                }
                for s in rows
            ]
        }
    )


# ----------------------------------------------------------------------- listings
def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


@endpoint('GET', auth=False)
def listings(request):
    """Open listings with the same filters as the website. Pass a token to get distance and match score."""
    from .core import _bearer

    t = _bearer(request)
    if t:
        request.user = t.user
    else:
        from django.contrib.auth.models import AnonymousUser

        request.user = AnonymousUser()
    g = request.GET
    qs = Listing.objects.filter(status='open').select_related('material', 'owner')
    if g.get('material'):
        qs = qs.filter(material__slug=g['material'])
    if g.get('area') in AREAS:
        qs = qs.filter(area=g['area'])
    q = g.get('q', '').strip()[:60]
    if q:
        qs = qs.filter(Q(note__icontains=q) | Q(material__name__icontains=q) | Q(area__icontains=q))
    if _num(g.get('min_kg')) is not None:
        qs = qs.filter(kg__gte=_num(g['min_kg']))
    items = list(qs[:300])
    me = point(request.user) if request.user.is_authenticated else None
    rows = []
    for l in items:
        extra = {}
        if me:
            extra['dist_km'] = round(km(point(l), me), 1)
        if request.user.is_authenticated and request.user.role in BUYERS:
            extra['match'], _ = score(l, request.user)
        rows.append((l, extra))
    sort = g.get('sort', 'new')
    if sort == 'near' and me:
        rows.sort(key=lambda r: r[1]['dist_km'])
    elif sort == 'value':
        rows.sort(key=lambda r: -r[0].value)
    elif sort == 'match':
        rows.sort(key=lambda r: -r[1].get('match', 0))
    page = max(int(g['page']) if g.get('page', '').isdigit() else 1, 1)
    size = 20
    part = rows[(page - 1) * size : page * size]
    return JsonResponse(
        {
            'items': [ser.listing(request, l, e) for l, e in part],
            'total': len(rows),
            'page': page,
            'has_more': page * size < len(rows),
        }
    )


@endpoint('GET', auth=False)
def listing_detail(request, pk):
    from .core import _bearer

    t = _bearer(request)
    from django.contrib.auth.models import AnonymousUser

    request.user = t.user if t else AnonymousUser()
    l = get_object_or_404(Listing.objects.select_related('material', 'owner'), pk=pk)
    extra = {}
    if request.user.is_authenticated and request.user.role in BUYERS:
        extra['match'], parts = score(l, request.user)
        extra['match_parts'] = parts
    return JsonResponse({'listing': ser.listing(request, l, extra)})


@endpoint('POST', roles=('generator',), rate=('listing', 20, 3600))
def listing_create(request):
    initial = {'area': request.user.area}
    post = request.POST.copy()
    for k, v in initial.items():
        post.setdefault(k, v)
    f = ListingForm(post, request.FILES)
    if not f.is_valid():
        errors = {k: v[0] for k, v in f.errors.items()}
        return err(next(iter(errors.values())), 400, fields=errors)
    l = f.save(commit=False)
    l.owner = request.user
    l.save()
    sid = request.POST.get('scan_id', '')
    if sid.isdigit():
        s = ScanRecord.objects.filter(pk=int(sid), user=request.user).first()
        if s:
            l.scan = s
            l.save(update_fields=['scan'])
    audit(request, 'listing.created', f'#{l.pk} {l.material.name} {l.kg} kg (app)')
    return JsonResponse({'listing': ser.listing(request, l)}, status=201)


@endpoint('GET', roles=('generator',))
def listings_mine(request):
    rows = Listing.objects.filter(owner=request.user).select_related('material', 'owner')[:100]
    return JsonResponse({'items': [ser.listing(request, l) for l in rows]})


@endpoint('POST', roles=('generator',))
def listing_cancel(request, pk):
    l = get_object_or_404(Listing, pk=pk, owner=request.user, status='open')
    l.status = 'cancelled'
    l.save()
    audit(request, 'listing.cancelled', f'#{l.pk} (app)')
    return JsonResponse({'ok': True})


# -------------------------------------------------------------------------- orders
@endpoint('POST', roles=BUYERS, rate=('buy', 10, 60))
def buy(request, pk):
    from apps.payments import ledger

    with transaction.atomic():
        l = get_object_or_404(Listing.objects.select_for_update(), pk=pk, status='open')
        if (
            Order.objects.filter(listing=l, status='pending').exists()
            or l.owner_id == request.user.pk
        ):
            return err('This listing is not available to you.', 409)
        dest = point(request.user)
        if request.user.role == 'manufacturer':
            firm = getattr(request.user, 'firm', None)
            if not firm or not firm.verified or not firm.serves(point(l)):
                return err(
                    "This listing is outside your firm's serving range, or your firm is not verified yet.",
                    403,
                )
            dest = firm.point
        fee = ledger.delivery_fee(l, dest)
        o = Order.objects.create(
            listing=l, buyer=request.user, amount=max(10, l.value) + fee, delivery_fee=fee
        )
        l.status = 'reserved'
        l.save()
    audit(request, 'order.created', f'#{o.pk} listing {l.pk} KES {o.amount} (app)')
    notify(l.owner, 'New order', f'{request.user.name} wants your {l.material.name}', '/orders/')
    return JsonResponse({'order': ser.order(o)}, status=201)


@endpoint('GET')
def orders(request):
    u = request.user
    qs = Order.objects.select_related('listing__material', 'listing__owner', 'buyer')
    if u.role in BUYERS:
        qs = qs.filter(buyer=u)
    elif u.role == 'generator':
        qs = qs.filter(listing__owner=u)
    else:
        qs = qs.filter(listing__pickups__collector=u)
    return JsonResponse({'items': [ser.order(o) for o in qs.distinct()[:100]]})


def _order_for(u, pk):
    o = get_object_or_404(
        Order.objects.select_related('listing__material', 'listing__owner', 'buyer'), pk=pk
    )
    if (
        u.pk not in (o.buyer_id, o.listing.owner_id)
        and not o.listing.pickups.filter(collector=u).exists()
    ):
        raise Http404
    return o


@endpoint('GET')
def order_detail(request, pk):
    return JsonResponse({'order': ser.order(_order_for(request.user, pk), with_pay=True)})


# ------------------------------------------------------------------------- payment
def _start_payment(request, target, ref):
    from apps.payments import daraja
    from apps.payments.models import Payment

    u = request.user
    if not u.email_verified:
        return err('Confirm your email first (check your inbox), then pay.', 403, code='verify')
    if target.status != 'pending':
        return err('This order is already paid.', 409)
    phone = normalise_phone(data(request).get('phone') or u.phone)
    if not phone:
        return err('Enter a valid Safaricom number, e.g. 0712 345 678.')
    if not daraja.configured():
        return err('M-Pesa is not configured on this server yet.', 503)
    from apps.marketplace.models import Order as O

    kw = {'order': target} if isinstance(target, O) else {'product_order': target}
    p = Payment.objects.create(phone=phone, amount=target.amount, **kw)
    try:
        j = daraja.stk_push(phone, target.amount, ref)
    except daraja.DarajaError as e:
        p.status, p.result_desc = 'failed', str(e)[:200]
        p.save()
        audit(request, 'payment.error', f'{ref}: {e}')
        return err(f'Could not start payment: {e}', 502)
    p.merchant_request_id, p.checkout_request_id, p.status = (
        j['MerchantRequestID'],
        j['CheckoutRequestID'],
        'pending',
    )
    p.save()
    audit(request, 'payment.stk_sent', f'{ref} KES {target.amount} (app)')
    return JsonResponse({'payment_id': p.pk, 'status': p.status})


@endpoint('POST', roles=BUYERS, rate=('pay', 10, 60))
def pay(request, pk):
    o = get_object_or_404(Order, pk=pk, buyer=request.user)
    return _start_payment(request, o, f'ORDER{o.pk}')


@endpoint('POST', roles=BUYERS, rate=('pay', 10, 60))
def pay_product(request, pk):
    from apps.firms.models import ProductOrder

    o = get_object_or_404(ProductOrder, pk=pk, buyer=request.user)
    return _start_payment(request, o, f'PROD{o.pk}')


@endpoint('GET', rate=('paystatus', 60, 60))
def payment_status(request, pk):
    """The app polls this while the customer enters the M-Pesa PIN. Same rules as the website."""
    from apps.payments.models import Payment
    from apps.payments import views as pv, daraja
    from django.utils import timezone

    p = get_object_or_404(Payment, pk=pk)
    if p.buyer != request.user:
        return err('Not found.', 404)
    if p.status == 'pending' and daraja.configured():
        if (timezone.now() - p.updated).total_seconds() > 25:
            try:
                j = daraja.stk_query(p.checkout_request_id)
                if 'ResultCode' in j:
                    pv._apply(p, int(j['ResultCode']), j.get('ResultDesc', ''), None)
            except daraja.DarajaError:
                pass
            p.refresh_from_db()
    return JsonResponse({'status': p.status, 'receipt': p.receipt, 'desc': p.result_desc})


# ------------------------------------------------------------------------- products
@endpoint('GET', auth=False)
def products(request):
    from apps.firms.models import Product

    qs = Product.objects.filter(active=True, firm__verified=True).select_related('firm')[:100]
    return JsonResponse({'items': [ser.product(request, p) for p in qs]})


@endpoint('GET', auth=False)
def product_detail(request, pk):
    from apps.firms.models import Product

    p = get_object_or_404(Product, pk=pk, active=True, firm__verified=True)
    return JsonResponse({'product': ser.product(request, p)})


@endpoint('POST', roles=('generator', 'collector', 'buyer', 'manufacturer'), rate=('pbuy', 10, 60))
def product_buy(request, pk):
    from apps.firms.models import Product, ProductOrder
    from apps.payments import ledger

    p = get_object_or_404(Product, pk=pk, active=True, firm__verified=True)
    if p.firm.owner_id == request.user.pk:
        return err('This account cannot buy this product.', 403)
    d = data(request)
    try:
        qty = int(d.get('qty', 1))
    except (TypeError, ValueError):
        qty = 0
    if not 1 <= qty <= p.stock:
        return err(f'Choose a quantity between 1 and {p.stock}.')
    if not p.firm.serves(point(request.user)) and d.get('far') not in (True, 'true', '1', 1):
        return err(
            f'{p.firm.name} serves {p.firm.radius_km} km around {p.firm.area} and you are further away.',
            409,
            code='far',
        )
    fee = (
        ledger.product_delivery_fee(p, qty, point(request.user))
        if d.get('deliver') in (True, 'true', '1', 1)
        else 0
    )
    o = ProductOrder.objects.create(
        product=p, buyer=request.user, qty=qty, amount=qty * p.price + fee, delivery_fee=fee
    )
    audit(request, 'product.ordered', f'#{o.pk} {qty} x {p.name} KES {o.amount} (app)')
    notify(
        p.firm.owner,
        'New product order',
        f'{request.user.name} ordered {qty} x {p.name}',
        '/product-orders/',
    )
    return JsonResponse({'order': ser.product_order(o)}, status=201)


@endpoint('GET')
def product_orders(request):
    from apps.firms.models import ProductOrder

    qs = ProductOrder.objects.filter(buyer=request.user).select_related('product__firm')[:100]
    return JsonResponse({'items': [ser.product_order(o) for o in qs]})
