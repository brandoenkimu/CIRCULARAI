import json
from apps.core.paging import paginate
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from apps.core.ratelimit import limit
from apps.core.audit import audit, notify
from apps.core.permissions import role_required
from .forms import ListingForm
from .matching import km, score, point
from .models import Listing, Material, Order


def _num(v, cast=float):
    try:
        return cast(v)
    except (TypeError, ValueError):
        return None


def browse(request):
    g = request.GET
    qs = Listing.objects.filter(status='open').select_related('material', 'owner')
    if g.get('material'):
        qs = qs.filter(material__slug=g['material'])
    if g.get('area'):
        qs = qs.filter(area=g['area'])
    q = g.get('q', '').strip()
    if q:
        qs = qs.filter(Q(note__icontains=q) | Q(material__name__icontains=q) | Q(area__icontains=q))
    mn_kg = _num(g.get('min_kg'))
    if mn_kg is not None:
        qs = qs.filter(kg__gte=mn_kg)
    items = list(qs)
    me = point(request.user) if request.user.is_authenticated else None
    for l in items:
        l.dist = round(km(point(l), me), 1) if me else None
    lo, hi, mx = _num(g.get('min_price')), _num(g.get('max_price')), _num(g.get('max_km'))
    if lo is not None:
        items = [l for l in items if l.value >= lo]
    if hi is not None:
        items = [l for l in items if l.value <= hi]
    if mx is not None and me:
        items = [l for l in items if l.dist <= mx]
    sort = g.get('sort', 'new')
    if sort == 'near' and me:
        items.sort(key=lambda l: l.dist)
    elif sort == 'value':
        items.sort(key=lambda l: -l.value)
    elif sort == 'kg':
        items.sort(key=lambda l: -float(l.kg))
    if request.user.is_authenticated and request.user.role in ('buyer', 'manufacturer'):
        for l in items:
            l.match, l.parts = score(l, request.user)
        if sort == 'match':
            items.sort(key=lambda l: -l.match)
    view = 'map' if g.get('view') == 'map' else 'list'
    page = Paginator(items, 12 if view == 'list' else 200).get_page(g.get('page'))
    mapdata = (
        json.dumps(
            {
                'me': me,
                'pins': [
                    {
                        'id': l.pk,
                        # rounded to ~1 km so a pin never reveals a home address
                        'lat': round(point(l)[0], 2),
                        'lon': round(point(l)[1], 2),
                        'label': f'{l.material.name} {l.kg} kg',
                        'value': l.value,
                        'area': l.area,
                    }
                    for l in page
                ],
            }
        )
        if view == 'map'
        else '{}'
    )
    from apps.accounts.models import AREAS

    qd = g.copy()
    qd.pop('page', None)
    qd.pop('view', None)
    return render(
        request,
        'marketplace/browse.html',
        {
            'page': page,
            'total': len(items),
            'materials': Material.objects.all(),
            'areas': AREAS,
            'f': g,
            'view': view,
            'map': mapdata,
            'qs': qd.urlencode(),
            'has_loc': me is not None,
            'filtered': any(
                g.get(k)
                for k in ('q', 'material', 'area', 'min_kg', 'min_price', 'max_price', 'max_km')
            ),
        },
    )


def detail(request, pk):
    l = get_object_or_404(Listing.objects.select_related('material', 'owner'), pk=pk)
    ctx = {'l': l}
    if request.user.is_authenticated and request.user.role in ('buyer', 'manufacturer'):
        ctx['match'], ctx['parts'] = score(l, request.user)
    return render(request, 'marketplace/detail.html', ctx)


@role_required('generator', 'admin')
def create(request):
    initial = {k: request.GET[k] for k in ('material', 'kg', 'quality') if k in request.GET}
    f = ListingForm(
        request.POST or None,
        request.FILES or None,
        initial=initial
        | {'area': request.user.area, 'lat': request.user.lat, 'lon': request.user.lon},
    )
    if request.method == 'POST' and f.is_valid():
        l = f.save(commit=False)
        l.owner = request.user
        l.save()
        sid = request.POST.get('scan_id')
        if sid and sid.isdigit():
            from apps.ml.models import ScanRecord

            s = ScanRecord.objects.filter(pk=sid, user=request.user).first()
            if s:
                l.scan = s
                l.save(update_fields=['scan'])
        audit(request, 'listing.created', f'#{l.pk} {l.material.name} {l.kg} kg')
        messages.success(request, 'Listing published.')
        return redirect('listing', pk=l.pk)
    return render(
        request, 'marketplace/form.html', {'form': f, 'scan_id': request.GET.get('scan', '')}
    )


@role_required('generator', 'admin')
def mine(request):
    return render(
        request,
        'marketplace/mine.html',
        {'items': Listing.objects.filter(owner=request.user).select_related('material')},
    )


@role_required('generator', 'admin')
@require_POST
def cancel(request, pk):
    l = get_object_or_404(Listing, pk=pk, owner=request.user, status='open')
    l.status = 'cancelled'
    l.save()
    audit(request, 'listing.cancelled', f'#{l.pk}')
    return redirect('my-listings')


@role_required('buyer', 'manufacturer')
@require_POST
@limit('buy', 10, 60)
def buy(request, pk):
    """Create an order (price = recoverable kg x material price). Payment happens via M-Pesa on the order page."""
    l = get_object_or_404(Listing, pk=pk, status='open')
    if Order.objects.filter(listing=l, status='pending').exists() or l.owner_id == request.user.pk:
        messages.error(request, 'This listing is not available to you.')
        return redirect('listing', pk=pk)
    from apps.payments import ledger

    dest = point(request.user)
    if (
        request.user.role == 'manufacturer'
    ):  # firms only buy inside their serving range, so nobody travels far
        firm = getattr(request.user, 'firm', None)
        if not firm or not firm.verified or not firm.serves(point(l)):
            messages.error(
                request,
                'This listing is outside your firm\'s serving range, or your firm is not verified yet.',
            )
            return redirect('listing', pk=pk)
        dest = firm.point
    fee = ledger.delivery_fee(l, dest)
    o = Order.objects.create(
        listing=l, buyer=request.user, amount=max(10, l.value) + fee, delivery_fee=fee
    )
    l.status = 'reserved'
    l.save()
    audit(request, 'order.created', f'#{o.pk} listing {l.pk} KES {o.amount}')
    notify(l.owner, 'New order', f'{request.user.name} wants your {l.material.name}', '/orders/')
    return redirect('order-detail', pk=o.pk)


@login_required
def orders(request):
    u = request.user
    qs = Order.objects.select_related('listing__material', 'listing__owner', 'buyer')
    qs = (
        qs.filter(buyer=u)
        if u.role in ('buyer', 'manufacturer')
        else (
            qs.filter(listing__owner=u)
            if u.role == 'generator'
            else qs if u.role in ('admin', 'support') else qs.filter(listing__pickups__collector=u)
        )
    )
    return render(request, 'marketplace/orders.html', {'orders': paginate(request, qs.distinct(), 20)})


@login_required
def order_detail(request, pk):
    o = get_object_or_404(
        Order.objects.select_related('listing__material', 'listing__owner', 'buyer'), pk=pk
    )
    u = request.user
    if (
        u.role not in ('admin', 'support')
        and u.pk not in (o.buyer_id, o.listing.owner_id)
        and not o.listing.pickups.filter(collector=u).exists()
    ):
        from django.core.exceptions import PermissionDenied

        raise PermissionDenied
    return render(request, 'marketplace/order.html', {'o': o, 'payments': o.payments.all()[:5]})
