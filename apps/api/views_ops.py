"""Pickups and routes (generators and collectors), chat, wallet and payouts."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import transaction
from django.db.models import Q, Sum
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from apps.chat.models import Conversation, Message, Ticket
from apps.chat.relations import can_chat, get_conversation, relations
from apps.chat.views import REACTIONS, WINDOW, message_json, peer_json
from apps.core.audit import audit, notify
from apps.logistics import dispatch
from apps.logistics.models import CollectorProfile, Pickup
from apps.marketplace.matching import km
from apps.marketplace.models import Listing
from . import ser
from .core import data, endpoint, err

U = get_user_model()


# ---------------------------------------------------------------------- pickups
def _cp(user):
    cp, _ = CollectorProfile.objects.get_or_create(user=user)
    return cp


def _profile_json(cp):
    return {
        'vehicle': cp.vehicle,
        'capacity_kg': cp.capacity_kg,
        'radius_km': cp.radius_km,
        'on_duty': cp.on_duty,
        'lat': cp.lat,
        'lon': cp.lon,
    }


@endpoint('GET', roles=('generator', 'collector'))
def pickups(request):
    u = request.user
    qs = Pickup.objects.select_related('listing__material', 'generator', 'collector')
    mine = qs.filter(generator=u) if u.role == 'generator' else qs.filter(collector=u)
    out = {'mine': [ser.pickup(p) for p in mine[:100]], 'open': []}
    if u.role == 'collector':
        cp = _cp(u)
        here = dispatch.collector_point(cp)
        for p in qs.filter(status='requested', collector=None):
            d = km(here, dispatch.pickup_point(p))
            if d <= cp.radius_km:
                out['open'].append(ser.pickup(p, round(d, 1)))
        out['open'].sort(key=lambda p: p['dist_km'])
        out['profile'] = _profile_json(cp)
    return JsonResponse(out)


@endpoint('POST', roles=('generator',), rate=('pickup', 15, 60))
def pickup_request(request, listing_id):
    l = get_object_or_404(Listing, pk=listing_id, owner=request.user)
    p, created = Pickup.objects.get_or_create(
        listing=l,
        generator=request.user,
        status='requested',
        defaults={'window': str(data(request).get('window', 'Morning'))[:40]},
    )
    assigned = False
    if created:
        audit(request, 'pickup.requested', f'listing {l.pk} (app)')
        if settings.AUTO_DISPATCH:
            n, _ = dispatch.assign_pending(request, by='auto', only=[p])
            assigned = bool(n)
        if not assigned:
            for cp in CollectorProfile.objects.filter(on_duty=True).select_related('user'):
                if km(dispatch.collector_point(cp), dispatch.pickup_point(p)) <= cp.radius_km:
                    notify(
                        cp.user,
                        'New pickup nearby',
                        f'{l.material.name}, {l.kg} kg in {l.area}',
                        '/pickups/',
                    )
    p.refresh_from_db()
    return JsonResponse(
        {'pickup': ser.pickup(p), 'assigned': assigned}, status=201 if created else 200
    )


@endpoint('POST', roles=('collector',))
def pickup_accept(request, pk):
    with transaction.atomic():
        p = get_object_or_404(
            Pickup.objects.select_for_update(), pk=pk, status='requested', collector=None
        )
        cp = _cp(request.user)
        held = dispatch.loads().get(request.user.pk, (0, 0.0))
        if km(dispatch.collector_point(cp), dispatch.pickup_point(p)) > cp.radius_km:
            return err('That pickup is outside your service radius.', 409)
        if held[1] + p.kg > cp.capacity_kg:
            return err('That load would exceed your vehicle capacity.', 409)
        p.collector, p.status, p.assigned_by = request.user, 'scheduled', 'self'
        p.save()
    dispatch.plan_routes(request.user.pk, request)
    audit(request, 'pickup.accepted', f'#{p.pk} (app)')
    notify(
        p.generator,
        'Pickup accepted',
        f'{request.user.name} will collect your {p.listing.material.name}',
        '/pickups/',
    )
    return JsonResponse({'pickup': ser.pickup(p)})


@endpoint('POST', roles=('collector',))
def pickup_advance(request, pk):
    from apps.payments import ledger

    p = get_object_or_404(Pickup, pk=pk, collector=request.user)
    nxt = {'scheduled': 'collected', 'collected': 'delivered'}.get(p.status)
    if not nxt:
        return err('Nothing to update on this pickup.', 409)
    p.status = nxt
    p.save()
    audit(request, 'pickup.' + nxt, f'#{p.pk} (app)')
    notify(p.generator, f'Pickup {nxt}', f'Listing #{p.listing_id}', '/pickups/')
    if nxt == 'collected':
        for o in p.listing.orders.filter(status='paid'):
            o.status = 'collected'
            o.save()
    if nxt == 'delivered':
        for o in p.listing.orders.filter(status__in=['paid', 'collected']):
            o.status = 'delivered'
            o.save()
            ledger.settle_order(o, request.user, request)
    dispatch.plan_routes(request.user.pk, request)
    return JsonResponse({'pickup': ser.pickup(p)})


@endpoint('GET', roles=('collector',))
def routes(request):
    u = request.user
    cp = _cp(u)
    r = dispatch.plan_routes(u.pk, request)
    stops = (
        Pickup.objects.filter(collector=u, status__in=dispatch.OPEN)
        .select_related('listing__material', 'generator')
        .order_by('stop_order')
    )
    base = dispatch.collector_point(cp)
    return JsonResponse(
        {
            'base': {'lat': base[0], 'lon': base[1]},
            'km': round(r.km, 1) if r else 0,
            'stops': [ser.pickup(p) for p in stops],
            'profile': _profile_json(cp),
        }
    )


@endpoint('PATCH', 'POST', roles=('collector',))
def collector_settings(request):
    cp = _cp(request.user)
    d = data(request)
    try:
        if 'on_duty' in d:
            cp.on_duty = d['on_duty'] in (True, 'true', '1', 1, 'on')
        if 'capacity_kg' in d:
            cp.capacity_kg = min(max(int(d['capacity_kg']), 50), 20000)
        if 'radius_km' in d:
            cp.radius_km = min(max(int(d['radius_km']), 2), 200)
        if 'vehicle' in d:
            cp.vehicle = str(d['vehicle'])[:20]
        if 'lat' in d and 'lon' in d:
            la, lo = float(d['lat']), float(d['lon'])
            if -90 <= la <= 90 and -180 <= lo <= 180:
                cp.lat, cp.lon, cp.located = la, lo, timezone.now()
    except (TypeError, ValueError):
        return err('Bad value.')
    cp.save()
    return JsonResponse({'profile': _profile_json(cp)})


# -------------------------------------------------------------------------- chat
def _conv(request, cid):
    c = get_object_or_404(Conversation, pk=cid)
    if not c.has(request.user):
        raise Http404
    return c


@endpoint('GET', staff='any')
def conversations(request):
    me = request.user
    rel = relations(me)
    convs = Conversation.objects.filter(Q(user_a=me) | Q(user_b=me)).select_related(
        'user_a', 'user_b'
    )
    items, started = [], set()
    for c in convs:
        peer = c.other(me)
        started.add(peer.pk)
        last = c.messages.last()
        items.append(
            {
                'id': c.pk,
                'peer': {**ser.person(peer), **peer_json(peer, c, me)},
                'context': c.context,
                'unread': c.messages.filter(read=False).exclude(sender=me).count(),
                'allowed': peer.pk in rel,
                'last': (
                    {
                        'body': '' if last.deleted else last.body[:80],
                        'at': timezone.localtime(last.created).isoformat(),
                        'mine': last.sender_id == me.pk,
                    }
                    if last
                    else None
                ),
            }
        )
    people = [
        {**ser.person(u), 'reason': rel[u.pk]}
        for u in U.objects.filter(pk__in=rel.keys()).exclude(pk__in=started)[:40]
    ]
    return JsonResponse({'items': items, 'people': people, 'reactions': REACTIONS})


@endpoint('POST', rate=('chat-start', 30, 60), staff='any')
def chat_start(request, uid):
    other = get_object_or_404(U, pk=uid)
    if not can_chat(request.user, other):
        audit(request, 'chat.denied', f'to {other.email} (app)')
        raise Http404
    return JsonResponse({'id': get_conversation(request.user, other).pk})


@endpoint('GET', rate=('chat-poll', 90, 60), staff='any')
def chat_messages(request, cid):
    """First call: latest messages. Then pass ?after=<last id> every few seconds for new ones and state changes."""
    conv = _conv(request, cid)
    me = request.user
    after = int(request.GET['after']) if request.GET.get('after', '').isdigit() else 0
    conv.messages.filter(read=False).exclude(sender=me).update(read=True)
    base = conv.messages.select_related('sender', 'reply_to__sender')
    new = base.filter(pk__gt=after) if after else base.order_by('-pk')[:100]
    new = list(new)
    if not after:
        new.reverse()
    recent = conv.messages.order_by('-pk')[:WINDOW].values('pk', 'deleted', 'read', 'reactions')
    state = {
        r['pk']: {
            'deleted': r['deleted'],
            'read': r['read'],
            'reactions': {e: len(u) for e, u in (r['reactions'] or {}).items() if u},
            'mine': [e for e, u in (r['reactions'] or {}).items() if me.pk in u],
        }
        for r in recent
    }
    peer = conv.other(me)
    return JsonResponse(
        {
            'messages': [message_json(m, me.pk) for m in new],
            'state': state,
            'peer': {**ser.person(peer), **peer_json(peer, conv, me)},
            'allowed': can_chat(me, peer),
        }
    )


@endpoint('POST', rate=('chat-send', 40, 60), staff='any')
def chat_send(request, cid):
    conv = _conv(request, cid)
    me = request.user
    if not can_chat(me, conv.other(me)):
        return err('You can no longer message this person.', 403)
    d = data(request)
    body = str(d.get('body', '')).strip()[:2000]
    if not body:
        return err('Empty message.')
    parent = None
    if str(d.get('reply_to', '')).isdigit():
        parent = conv.messages.filter(pk=int(d['reply_to'])).first()
    m = Message.objects.create(conversation=conv, sender=me, body=body, reply_to=parent)
    conv.save()
    cache.delete(f'typing:{conv.pk}:{me.pk}')
    notify(conv.other(me), me.name, body[:80], f'/chat/{conv.pk}/')
    return JsonResponse(message_json(m, me.pk), status=201)


@endpoint('POST', rate=('chat-typing', 60, 60), staff='any')
def chat_typing(request, cid):
    conv = _conv(request, cid)
    cache.set(f'typing:{conv.pk}:{request.user.pk}', 1, 4)
    return JsonResponse({'ok': True})


@endpoint('POST', staff='any')
def chat_delete(request, pk):
    m = get_object_or_404(Message, pk=pk, sender=request.user)
    m.deleted, m.body, m.reactions = True, '', {}
    m.save(update_fields=['deleted', 'body', 'reactions'])
    audit(request, 'chat.message_deleted', f'message {m.pk} (app)')
    return JsonResponse({'ok': True})


@endpoint('POST', staff='any')
def chat_react(request, pk):
    m = get_object_or_404(Message, pk=pk)
    if not m.conversation.has(request.user) or m.deleted:
        raise Http404
    emoji = str(data(request).get('emoji', ''))
    if emoji not in REACTIONS:
        return err('Unknown reaction.')
    users = set((m.reactions or {}).get(emoji, []))
    users ^= {request.user.pk}
    reactions = dict(m.reactions or {})
    reactions[emoji] = sorted(users)
    m.reactions = reactions
    m.save(update_fields=['reactions'])
    return JsonResponse({'ok': True})


@endpoint('GET', 'POST')
def tickets(request):
    """Ask support for help. Opens a ticket and a chat with an agent."""
    if request.method == 'POST':
        subj = str(data(request).get('subject', '')).strip()[:120]
        if len(subj) < 4:
            return err('Please describe the problem.')
        agent = (
            U.objects.filter(role='support', is_active=True).order_by('assigned_tickets').first()
            or U.objects.filter(role='admin', is_active=True).first()
        )
        t = Ticket.objects.create(user=request.user, subject=subj, agent=agent)
        cid = None
        if agent:
            c = get_conversation(request.user, agent)
            cid = c.pk
            Message.objects.create(
                conversation=c, sender=request.user, body=f'Ticket #{t.pk}: {subj}'
            )
            notify(agent, f'New ticket #{t.pk}', subj, f'/chat/{c.pk}/')
        audit(request, 'ticket.created', f'#{t.pk} (app)')
        return JsonResponse({'id': t.pk, 'conversation': cid}, status=201)
    rows = Ticket.objects.filter(user=request.user)[:50]
    return JsonResponse(
        {
            'items': [
                {
                    'id': t.pk,
                    'subject': t.subject,
                    'status': t.status,
                    'created': t.created.isoformat(),
                }
                for t in rows
            ]
        }
    )


# ------------------------------------------------------------------------ wallet
@endpoint('GET')
def wallet(request):
    from apps.payments import ledger
    from apps.payments.models import Transaction

    u = request.user
    rows = Transaction.objects.filter(payee=u).select_related('order__listing__material')[:100]
    sent = (
        Transaction.objects.filter(payer=u, kind='payment_in').aggregate(t=Sum('amount'))['t'] or 0
    )
    return JsonResponse(
        {
            'balance': ledger.balances(u),
            'sent': sent,
            'tariff': settings.TARIFF,
            'fee_percent': settings.PLATFORM_FEE * 100,
            'items': [
                {
                    'id': t.pk,
                    'kind': t.kind,
                    'kind_label': t.get_kind_display(),
                    'status': t.status,
                    'amount': t.amount,
                    'reference': t.reference,
                    'note': t.note,
                    'created': timezone.localtime(t.created).isoformat(),
                }
                for t in rows
            ],
        }
    )
