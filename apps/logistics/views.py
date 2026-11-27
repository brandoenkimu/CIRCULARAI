import json
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.utils import timezone
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.contrib.auth import get_user_model
from apps.core.audit import audit, notify
from apps.core.permissions import role_required
from apps.marketplace.matching import km, point
from apps.marketplace.models import Listing
from . import dispatch
from .models import CollectorProfile, Pickup, Route

U = get_user_model()


def _profile(user):
    cp, _ = CollectorProfile.objects.get_or_create(user=user)
    return cp


@role_required('generator', 'collector', 'admin')
def pickups(request):
    u = request.user
    qs = Pickup.objects.select_related('listing__material', 'generator', 'collector')
    mine = (
        qs.filter(generator=u)
        if u.role == 'generator'
        else qs.filter(collector=u) if u.role == 'collector' else qs
    )
    open_ = []
    if u.role == 'collector':  # open requests inside this collector's radius, nearest first
        cp = _profile(u)
        here = dispatch.collector_point(cp)
        for p in qs.filter(status='requested', collector=None):
            d = km(here, dispatch.pickup_point(p))
            if d <= cp.radius_km:
                p.dist = round(d, 1)
                open_.append(p)
        open_.sort(key=lambda p: p.dist)
    deliveries = []
    if u.role == 'collector':
        from apps.firms.models import Delivery

        cp = _profile(u)
        here = dispatch.collector_point(cp)
        for d in Delivery.objects.filter(
            Q(status='open') | Q(collector=u, status='assigned')
        ).select_related('product_order__product__firm', 'product_order__buyer'):
            d.dist = round(km(here, d.product_order.product.firm.point), 1)
            if d.collector_id == u.pk or d.dist <= cp.radius_km:
                deliveries.append(d)
        deliveries.sort(key=lambda d: d.dist)
    return render(
        request,
        'logistics/pickups.html',
        {'mine': mine[:100], 'open': open_, 'deliveries': deliveries},
    )


@role_required('generator')
@require_POST
def request_pickup(request, listing_id):
    l = get_object_or_404(Listing, pk=listing_id, owner=request.user)
    p, created = Pickup.objects.get_or_create(
        listing=l,
        generator=request.user,
        status='requested',
        defaults={'window': request.POST.get('window', 'Morning')[:40]},
    )
    if created:
        audit(request, 'pickup.requested', f'listing {l.pk}')
        n, _ = (
            dispatch.assign_pending(request, by='auto', only=[p])
            if settings.AUTO_DISPATCH
            else (0, [])
        )
        messages.success(
            request,
            (
                'Pickup requested and a nearby collector was assigned.'
                if n
                else 'Pickup requested. Collectors in range and the dispatcher have been notified.'
            ),
        )
        if not n:
            for cp in CollectorProfile.objects.filter(on_duty=True).select_related('user'):
                if km(dispatch.collector_point(cp), dispatch.pickup_point(p)) <= cp.radius_km:
                    notify(
                        cp.user,
                        'New pickup nearby',
                        f'{l.material.name}, {l.kg} kg in {l.area}',
                        '/pickups/',
                    )
    return redirect('pickups')


@role_required('collector')
@require_POST
def accept(request, pk):
    """A collector claims an open request, only if it is inside their radius and fits their capacity."""
    p = get_object_or_404(Pickup, pk=pk, status='requested', collector=None)
    cp = _profile(request.user)
    held = dispatch.loads().get(request.user.pk, (0, 0.0))
    if km(dispatch.collector_point(cp), dispatch.pickup_point(p)) > cp.radius_km:
        messages.error(request, 'That pickup is outside your service radius.')
        return redirect('pickups')
    if held[1] + p.kg > cp.capacity_kg:
        messages.error(request, 'That load would exceed your vehicle capacity.')
        return redirect('pickups')
    p.collector = request.user
    p.status = 'scheduled'
    p.assigned_by = 'self'
    p.save()
    dispatch.plan_routes(request.user.pk, request)
    audit(request, 'pickup.accepted', f'#{p.pk}')
    notify(
        p.generator,
        'Pickup accepted',
        f'{request.user.name} will collect your {p.listing.material.name}',
        '/pickups/',
    )
    return redirect('pickups')


@role_required('collector')
@require_POST
def advance(request, pk):
    p = get_object_or_404(Pickup, pk=pk, collector=request.user)
    nxt = {'scheduled': 'collected', 'collected': 'delivered'}.get(p.status)
    if nxt:
        p.status = nxt
        p.save()
        audit(request, 'pickup.' + nxt, f'#{p.pk}')
        notify(p.generator, f'Pickup {nxt}', f'Listing #{p.listing_id}', '/pickups/')
        if nxt == 'collected':
            for o in p.listing.orders.filter(status='paid'):
                o.status = 'collected'
                o.save()
        if nxt == 'delivered':
            from apps.payments import ledger

            for o in p.listing.orders.filter(status__in=['paid', 'collected']):
                o.status = 'delivered'
                o.save()
                ledger.settle_order(o, request.user, request)
        dispatch.plan_routes(request.user.pk, request)
    return redirect('routes' if request.POST.get('back') == 'routes' else 'pickups')


@role_required('collector')
def routes(request):
    """Collector's day: optimised stop order on a real map, road geometry from OSRM in the browser."""
    u = request.user
    cp = _profile(u)
    r = dispatch.plan_routes(u.pk, request)
    stops = list(
        Pickup.objects.filter(collector=u, status__in=dispatch.OPEN)
        .select_related('listing__material')
        .order_by('stop_order')
    )
    base = dispatch.collector_point(cp)
    data = {
        'base': base,
        'radius': cp.radius_km,
        'stops': [
            {
                'id': p.pk,
                'n': i,
                'lat': dispatch.pickup_point(p)[0],
                'lon': dispatch.pickup_point(p)[1],
                'label': f'{p.listing.material.name} · {p.listing.kg} kg',
                'area': p.listing.area,
                'status': p.status,
            }
            for i, p in enumerate(stops, 1)
        ],
    }
    return render(
        request,
        'logistics/routes.html',
        {
            'stops': stops,
            'route': r,
            'cp': cp,
            'data': json.dumps(data),
            'kg': round(sum(p.kg for p in stops)),
            'located': cp.lat is not None,
        },
    )


@role_required('collector')
@require_POST
def collector_settings(request):
    """AJAX/POST: duty switch, vehicle, capacity, radius and position (from GPS or a map click)."""
    cp = _profile(request.user)
    try:
        d = json.loads(request.body) if request.content_type == 'application/json' else request.POST
    except ValueError:
        return JsonResponse({'error': 'bad json'}, status=400)
    from django.utils import timezone

    try:
        if 'on_duty' in d:
            cp.on_duty = d['on_duty'] in (True, 'true', 'on', '1', 1)
        if 'capacity_kg' in d:
            cp.capacity_kg = min(max(int(d['capacity_kg']), 50), 20000)
        if 'radius_km' in d:
            cp.radius_km = min(max(int(d['radius_km']), 2), 200)
        if 'vehicle' in d:
            cp.vehicle = str(d['vehicle'])[:20]
        if 'lat' in d and 'lon' in d:
            la, lo = float(d['lat']), float(d['lon'])
            if not (-5 <= la <= 6 and 33 <= lo <= 43):
                return JsonResponse({'error': 'Location must be inside Kenya.'}, status=400)
            cp.lat, cp.lon, cp.located = la, lo, timezone.now()
    except (ValueError, TypeError):
        return JsonResponse({'error': 'Invalid value'}, status=400)
    cp.save()
    if not d.get('live'):
        audit(
            request,
            'collector.settings',
            f'duty={cp.on_duty} cap={cp.capacity_kg} radius={cp.radius_km}',
        )
    if request.headers.get('x-requested-with') == 'fetch':
        return JsonResponse({'ok': True, 'on_duty': cp.on_duty})
    return redirect('routes')


# ---------------------------- admin dispatch ----------------------------
@role_required('admin')
def admin_dispatch(request):
    if request.method == 'POST':
        a = request.POST.get('action')
        if a == 'auto':
            n, left = dispatch.assign_pending(request, by='admin')
            messages.success(
                request,
                f'Assigned {n} pickup(s). {len(left)} could not be placed (no collector in range with capacity).',
            )
        elif a == 'assign':
            p = get_object_or_404(Pickup, pk=request.POST.get('pickup'))
            cid = request.POST.get('collector')
            dispatch.move(
                p, get_object_or_404(U, pk=cid, role='collector') if cid else None, request
            )
            messages.success(request, f'Pickup #{p.pk} updated.')
        elif a == 'replan':
            for cp in CollectorProfile.objects.all():
                dispatch.plan_routes(cp.user_id, request)
            messages.success(request, 'All routes re-optimised.')
        return redirect('admin-dispatch')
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
    rows = dispatch.workload()
    plan = {p.pk: (cp, d) for p, cp, d in dispatch.preview(pending)}
    for p in pending:
        p.suggest = plan.get(p.pk, (None, None))
    colours = [
        '#17c3b2',
        '#e0a82e',
        '#a855f7',
        '#ec4899',
        '#2f8cff',
        '#f97316',
        '#19b97f',
        '#e5484d',
    ]
    cmap = {r['cp'].user_id: colours[i % len(colours)] for i, r in enumerate(rows)}
    mp = {
        'collectors': [
            {
                'id': r['cp'].user_id,
                'name': r['cp'].user.name,
                'lat': dispatch.collector_point(r['cp'])[0],
                'lon': dispatch.collector_point(r['cp'])[1],
                'duty': r['cp'].on_duty,
                'radius': r['cp'].radius_km,
                'color': cmap[r['cp'].user_id],
                'jobs': r['jobs'],
            }
            for r in rows
        ],
        'pending': [
            {
                'id': p.pk,
                'lat': dispatch.pickup_point(p)[0],
                'lon': dispatch.pickup_point(p)[1],
                'label': f'#{p.pk} {p.listing.material.name} {p.listing.kg} kg · {p.listing.area}',
            }
            for p in pending
        ],
        'active': [
            {
                'id': p.pk,
                'lat': dispatch.pickup_point(p)[0],
                'lon': dispatch.pickup_point(p)[1],
                'color': cmap.get(p.collector_id, '#888'),
                'label': f'#{p.pk} → {p.collector.name} (stop {p.stop_order})',
            }
            for p in active
        ],
    }
    for r in rows:
        r['color'] = cmap[r['cp'].user_id]
    collectors = U.objects.filter(role='collector', is_active=True)
    return render(
        request,
        'logistics/dispatch.html',
        {
            'pending': pending,
            'active': active,
            'rows': rows,
            'map': json.dumps(mp),
            'collectors': collectors,
            'auto': settings.AUTO_DISPATCH,
        },
    )


@login_required
def track(request, pk):
    """Live map for a generator following their collector."""
    p = get_object_or_404(Pickup.objects.select_related('listing__material', 'collector'), pk=pk)
    if request.user not in (p.generator, p.collector) and request.user.role not in (
        'admin',
        'support',
    ):
        raise PermissionDenied
    return render(
        request,
        'logistics/track.html',
        {'p': p, 'dest': json.dumps(list(dispatch.pickup_point(p)))},
    )


@login_required
def where(request, pk):
    p = get_object_or_404(Pickup.objects.select_related('collector__collector'), pk=pk)
    if request.user not in (p.generator, p.collector) and request.user.role not in (
        'admin',
        'support',
    ):
        raise PermissionDenied
    cp = getattr(p.collector, 'collector', None) if p.collector else None
    live = bool(
        cp
        and cp.located
        and cp.lat is not None
        and (timezone.now() - cp.located).total_seconds() < 180
    )
    return JsonResponse(
        {
            'status': p.status,
            'name': p.collector.name if p.collector else '',
            'live': live,
            'lat': cp.lat if cp else None,
            'lon': cp.lon if cp else None,
            'updated': cp.located.isoformat() if cp and cp.located else None,
            'dist': round(km((cp.lat, cp.lon), dispatch.pickup_point(p)), 1) if live else None,
        }
    )
