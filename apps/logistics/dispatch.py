"""Dispatch: who collects what, and in which order.

Design goals (from the brief): no single collector becomes the bottleneck, jobs go to nearby collectors, and each collector gets
an efficient route.

assign_pending():  every unassigned pickup is offered to on-duty collectors who (a) are inside their service radius and (b) still have
                   capacity. Cost = distance_km + LOAD_PENALTY_KM * (jobs already held) + 0.02 * (kg already held). The lowest cost wins, so a
                   slightly farther but idle collector beats a close but busy one. Pickups are handled farthest-from-any-collector first so
                   hard-to-reach jobs are not left over.
plan_routes():     for each collector, orders their open pickups (nearest-neighbour + 2-opt from their position) and stores a Route.
"""

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from apps.core.audit import audit, notify
from apps.marketplace.matching import km, point
from .models import CollectorProfile, Pickup, Route
from .routing import optimise

LOAD_PENALTY_KM = 6.0  # one extra job held is "worth" 6 km of extra driving
OPEN = ('scheduled', 'collected')


def collector_point(cp):
    if cp.lat is not None and cp.lon is not None:
        return (cp.lat, cp.lon)
    return point(cp.user)


def pickup_point(p):
    return point(p.listing)


def loads():
    """{collector_user_id: (jobs, kg)} for scheduled/collected pickups."""
    out = {}
    for p in Pickup.objects.filter(status__in=OPEN, collector__isnull=False).select_related(
        'listing'
    ):
        j, k = out.get(p.collector_id, (0, 0.0))
        out[p.collector_id] = (j + 1, k + p.kg)
    return out


def candidates(p, profiles, held):
    """Eligible collectors for pickup p, best first: list of (cost, km, profile)."""
    here = pickup_point(p)
    res = []
    for cp in profiles:
        if not cp.on_duty or not cp.user.is_active:
            continue
        d = km(collector_point(cp), here)
        jobs, kg = held.get(cp.user_id, (0, 0.0))
        if d > cp.radius_km or kg + p.kg > cp.capacity_kg:
            continue
        res.append((d + LOAD_PENALTY_KM * jobs + 0.02 * kg, d, cp))
    return sorted(res, key=lambda r: r[0])


def preview(pending=None):
    """What assign_pending() would do, without saving: list of (pickup, profile, km)."""
    profiles = list(CollectorProfile.objects.select_related('user'))
    held = dict(loads())
    pend = list(
        pending
        if pending is not None
        else Pickup.objects.filter(status='requested', collector__isnull=True).select_related(
            'listing', 'generator'
        )
    )
    pend.sort(
        key=lambda p: -min([km(collector_point(c), pickup_point(p)) for c in profiles] or [0])
    )
    plan = []
    for p in pend:
        c = candidates(p, profiles, held)
        if not c:
            plan.append((p, None, None))
            continue
        _, d, cp = c[0]
        j, k = held.get(cp.user_id, (0, 0.0))
        held[cp.user_id] = (j + 1, k + p.kg)
        plan.append((p, cp, round(d, 1)))
    return plan


@transaction.atomic
def assign_pending(request=None, by='auto', only=None):
    """Assign every pending pickup it can. Returns (assigned_count, unassigned_pickups)."""
    plan = preview(only)
    n = 0
    left = []
    touched = set()
    for p, cp, d in plan:
        if cp is None:
            left.append(p)
            continue
        p.collector = cp.user
        p.status = 'scheduled'
        p.assigned_by = by
        p.save()
        n += 1
        touched.add(cp.user_id)
        notify(
            cp.user,
            'New pickup assigned',
            f'{p.listing.material.name}, {p.listing.kg} kg in {p.listing.area} ({d} km away)',
            '/routes/',
        )
        notify(
            p.generator,
            'Collector assigned',
            f'{cp.user.name} will collect your {p.listing.material.name}',
            '/pickups/',
        )
        audit(request, f'dispatch.{by}', f'pickup #{p.pk} -> {cp.user.email} ({d} km)')
    for uid in touched:
        plan_routes(uid)
    return n, left


def plan_routes(collector_id, request=None):
    """(Re)order this collector's open pickups and store them as one Route. Returns the Route or None."""
    cp = CollectorProfile.objects.filter(user_id=collector_id).select_related('user').first()
    ps = list(
        Pickup.objects.filter(collector_id=collector_id, status__in=OPEN).select_related(
            'listing__material'
        )
    )
    if not cp or not ps:
        return None
    base = collector_point(cp)
    order, before, after = optimise(base, [(p.pk, pickup_point(p)) for p in ps])
    r = Route.objects.filter(
        collector_id=collector_id, status__in=['planned', 'active']
    ).first() or Route(collector_id=collector_id, created_by=request.user if request else None)
    r.km = after
    r.save()
    by = {p.pk: p for p in ps}
    for i, pid in enumerate(order, 1):
        q = by[pid]
        q.route = r
        q.stop_order = i
        q.save(update_fields=['route', 'stop_order'])
    return r


@transaction.atomic
def move(pickup, collector_user, request=None, by='admin'):
    """Admin (re)assigns one pickup to a chosen collector, or back to the pool when collector_user is None."""
    old = pickup.collector_id
    pickup.collector = collector_user
    pickup.assigned_by = by if collector_user else ''
    pickup.status = 'scheduled' if collector_user else 'requested'
    if not collector_user:
        pickup.route = None
        pickup.stop_order = 0
    pickup.save()
    if collector_user:
        notify(
            collector_user,
            'Pickup assigned to you',
            f'{pickup.listing.material.name}, {pickup.listing.kg} kg in {pickup.listing.area}',
            '/routes/',
        )
        notify(
            pickup.generator,
            'Collector assigned',
            f'{collector_user.name} will collect your {pickup.listing.material.name}',
            '/pickups/',
        )
    audit(
        request,
        'dispatch.manual',
        f'pickup #{pickup.pk}: {old} -> {collector_user.email if collector_user else "pool"}',
    )
    for uid in {old, collector_user.pk if collector_user else None} - {None}:
        plan_routes(uid, request)


def workload():
    """Rows for the admin dashboard: every collector with jobs, kg, utilisation and distance."""
    held = loads()
    rows = []
    for cp in CollectorProfile.objects.select_related('user').order_by('user__name'):
        j, k = held.get(cp.user_id, (0, 0.0))
        rows.append(
            {
                'cp': cp,
                'jobs': j,
                'kg': round(k),
                'util': round(100 * k / cp.capacity_kg) if cp.capacity_kg else 0,
            }
        )
    return rows
