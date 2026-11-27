import json
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from apps.core.ratelimit import limit
from apps.core.series import weekly
from apps.core.audit import audit, notify
from apps.core.permissions import role_required
from apps.marketplace.matching import km, point
from apps.marketplace.models import Listing
from apps.payments import ledger
from .forms import FirmForm, ProductForm
from .models import Delivery, Firm, Product, ProductOrder


def _me(request):
    return point(request.user) if request.user.is_authenticated else None


def _firm(request):
    return getattr(request.user, 'firm', None)


@role_required('manufacturer')
def firm_setup(request):
    firm = _firm(request)
    new = firm is None
    f = FirmForm(
        request.POST or None,
        instance=firm,
        initial=(
            {
                'area': request.user.area,
                'phone': request.user.phone,
                'lat': request.user.lat,
                'lon': request.user.lon,
                'name': request.user.name,
            }
            if new
            else None
        ),
    )
    if request.method == 'POST' and f.is_valid():
        firm = f.save(commit=False)
        firm.owner = request.user
        firm.save()
        f.save_m2m()
        audit(request, 'firm.registered' if new else 'firm.updated', firm.name)
        if new:
            messages.success(
                request,
                'Firm registered. An administrator will verify it before it appears in the directory.',
            )
        else:
            messages.success(request, 'Firm details saved.')
        return redirect('dash-manufacturer')
    return render(request, 'firms/setup.html', {'form': f, 'firm': firm})


@role_required('manufacturer')
def dash(request):
    firm = _firm(request)
    if not firm:
        return redirect('firm-setup')
    supply = []
    for l in Listing.objects.filter(
        status='open', material__in=firm.materials.all()
    ).select_related('material', 'owner'):
        d = firm.distance(point(l))
        if d <= firm.radius_km:
            l.dist = d
            supply.append(l)
    supply.sort(key=lambda l: l.dist)
    inc = ProductOrder.objects.filter(product__firm=firm)
    return render(
        request,
        'firms/dash.html',
        {
            'firm': firm,
            'supply': supply[:8],
            'products': firm.products.all()[:6],
            'incoming': inc[:6],
            'waiting': inc.filter(status='paid').count(),
            'bal': ledger.balances(request.user),
            'chart1': weekly(
                (o.created, o.amount) for o in inc.filter(status__in=['paid', 'fulfilled'])
            ),
        },
    )


def firms(request):
    me = _me(request)
    rows = []
    for f in Firm.objects.filter(verified=True).prefetch_related('materials'):
        f.dist = f.distance(me) if me else None
        f.in_range = f.serves(me) if me else None
        rows.append(f)
    rows.sort(key=lambda f: (f.dist is None, f.dist or 0))
    near_only = request.GET.get('all') != '1' and me and any(f.in_range for f in rows)
    shown = [f for f in rows if f.in_range] if near_only else rows
    mp = {
        'me': me,
        'firms': [
            {
                'id': f.pk,
                'name': f.name,
                'lat': f.point[0],
                'lon': f.point[1],
                'radius': f.radius_km,
                'in': bool(f.in_range),
            }
            for f in shown
        ],
    }
    return render(
        request,
        'firms/list.html',
        {'firms': shown, 'map': json.dumps(mp), 'near_only': near_only, 'total': len(rows)},
    )


def firm_detail(request, pk):
    f = get_object_or_404(Firm, pk=pk)
    if not f.verified and not (
        request.user.is_authenticated
        and (request.user == f.owner or request.user.role in ('admin', 'support'))
    ):
        raise PermissionDenied
    me = _me(request)
    return render(
        request,
        'firms/detail.html',
        {
            'f': f,
            'products': f.products.filter(active=True, stock__gt=0),
            'dist': f.distance(me) if me else None,
            'in_range': f.serves(me) if me else None,
            'map': json.dumps(
                {'lat': f.point[0], 'lon': f.point[1], 'radius': f.radius_km, 'me': me}
            ),
        },
    )


def products(request):
    me = _me(request)
    rows = []
    for p in Product.objects.filter(active=True, stock__gt=0, firm__verified=True).select_related(
        'firm', 'made_from'
    ):
        p.dist = p.firm.distance(me) if me else None
        p.in_range = p.firm.serves(me) if me else None
        rows.append(p)
    rows.sort(key=lambda p: (p.dist is None, p.dist or 0))
    near_only = request.GET.get('all') != '1' and me and any(p.in_range for p in rows)
    return render(
        request,
        'firms/products.html',
        {
            'products': [p for p in rows if p.in_range] if near_only else rows,
            'near_only': near_only,
        },
    )


def product_detail(request, pk):
    p = get_object_or_404(
        Product.objects.select_related('firm'), pk=pk, active=True, firm__verified=True
    )
    me = _me(request)
    return render(
        request,
        'firms/product.html',
        {
            'p': p,
            'dist': p.firm.distance(me) if me else None,
            'in_range': p.firm.serves(me) if me else None,
        },
    )


@login_required
@require_POST
@limit('product_buy', 10, 60)
def product_buy(request, pk):
    p = get_object_or_404(Product, pk=pk, active=True, firm__verified=True)
    if request.user.role in ('support', 'admin') or p.firm.owner_id == request.user.pk:
        messages.error(request, 'This account cannot buy this product.')
        return redirect('product', pk=pk)
    try:
        qty = int(request.POST.get('qty', 1))
    except ValueError:
        qty = 0
    if not 1 <= qty <= p.stock:
        messages.error(request, f'Choose a quantity between 1 and {p.stock}.')
        return redirect('product', pk=pk)
    if not p.firm.serves(point(request.user)) and request.POST.get('far') != '1':
        messages.warning(
            request,
            f'{p.firm.name} serves {p.firm.radius_km} km around {p.firm.area} and you are further away. Tick the box to order anyway.',
        )
        return redirect('product', pk=pk)
    fee = (
        ledger.product_delivery_fee(p, qty, point(request.user))
        if request.POST.get('deliver') == '1'
        else 0
    )
    o = ProductOrder.objects.create(
        product=p, buyer=request.user, qty=qty, amount=qty * p.price + fee, delivery_fee=fee
    )
    audit(request, 'product.ordered', f'#{o.pk} {qty} x {p.name} KES {o.amount}')
    notify(
        p.firm.owner,
        'New product order',
        f'{request.user.name} ordered {qty} x {p.name}',
        '/product-orders/',
    )
    return redirect('product-order', pk=o.pk)


@login_required
def product_orders(request):
    u = request.user
    qs = ProductOrder.objects.select_related('product__firm', 'buyer')
    qs = qs if u.role in ('admin', 'support') else qs.filter(Q(buyer=u) | Q(product__firm__owner=u))
    return render(request, 'firms/orders.html', {'orders': qs[:100]})


@login_required
def product_order(request, pk):
    o = get_object_or_404(ProductOrder.objects.select_related('product__firm', 'buyer'), pk=pk)
    u = request.user
    if u.role not in ('admin', 'support') and u.pk not in (o.buyer_id, o.product.firm.owner_id):
        raise PermissionDenied
    return render(request, 'firms/order.html', {'o': o, 'payments': o.payments.all()[:5]})


@role_required('manufacturer')
@require_POST
def handover(request, pk):
    o = get_object_or_404(
        ProductOrder, pk=pk, product__firm__owner=request.user, status='paid', delivery_fee=0
    )  # delivery orders are completed by the collector
    o.status = 'fulfilled'
    o.save()
    ledger.settle_product(o, request)
    notify(
        o.buyer,
        'Order handed over',
        f'{o.qty} x {o.product.name} from {o.product.firm.name}',
        '/product-orders/',
    )
    messages.success(
        request,
        'Marked as handed over. Your payment is now owed to you and appears in your wallet.',
    )
    return redirect('product-orders')


@role_required('manufacturer')
def product_edit(request, pk=None):
    firm = _firm(request)
    if not firm:
        return redirect('firm-setup')
    p = get_object_or_404(Product, pk=pk, firm=firm) if pk else None
    f = ProductForm(request.POST or None, request.FILES or None, instance=p)
    if request.method == 'POST' and f.is_valid():
        o = f.save(commit=False)
        o.firm = firm
        o.save()
        audit(request, 'product.saved', o.name)
        messages.success(request, 'Product saved.')
        return redirect('dash-manufacturer')
    return render(request, 'firms/product_form.html', {'form': f, 'p': p})


@role_required('admin')
def admin_firms(request):
    if request.method == 'POST':
        f = get_object_or_404(Firm, pk=request.POST.get('firm'))
        f.verified = request.POST.get('action') == 'verify'
        f.save()
        audit(request, 'firm.verified' if f.verified else 'firm.unverified', f.name)
        notify(
            f.owner,
            'Firm ' + ('verified' if f.verified else 'unverified'),
            f.name,
            '/dashboard/manufacturer/',
        )
        return redirect('admin-firms')
    return render(
        request,
        'console/firms.html',
        {'firms': Firm.objects.select_related('owner').prefetch_related('materials')},
    )


@role_required('collector')
@require_POST
def delivery_accept(request, pk):
    from apps.logistics import dispatch
    from apps.logistics.models import CollectorProfile

    d = get_object_or_404(
        Delivery.objects.select_related('product_order__product__firm'), pk=pk, status='open'
    )
    cp, _ = CollectorProfile.objects.get_or_create(user=request.user)
    here = dispatch.collector_point(cp)
    firm_pt = d.product_order.product.firm.point
    if not cp.on_duty or km(here, firm_pt) > cp.radius_km:
        messages.error(
            request, 'This delivery starts outside your service radius, or you are off duty.'
        )
        return redirect('pickups')
    if Delivery.objects.filter(pk=pk, status='open').update(
        status='assigned', collector=request.user
    ):
        notify(
            d.product_order.buyer,
            'Delivery on the way',
            f'{request.user.name} will deliver your {d.product_order.product.name}',
            f'/product-orders/{d.product_order_id}/',
        )
        audit(request, 'delivery.accepted', f'#{d.pk}')
        messages.success(
            request, 'Delivery accepted. Collect it from the firm and mark delivered at the door.'
        )
    return redirect('pickups')


@role_required('collector')
@require_POST
def delivery_done(request, pk):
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
    messages.success(request, 'Delivered. Your fee is now owed to you.')
    return redirect('pickups')
