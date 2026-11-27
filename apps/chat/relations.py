"""Who may talk to whom. Chat follows real relationships on the platform:
generator <-> collector   share a pickup
generator <-> buyer       share an order
collector <-> buyer       the collector is assigned to a pickup of the buyer's order
anyone    <-> support     support agents (and admins) can always be reached / reach back
staff     <-> staff       every staff role can message the rest of the team
"""

from django.contrib.auth import get_user_model
from django.db.models import Q
from apps.accounts.models import STAFF_ROLES
from apps.logistics.models import Pickup
from apps.marketplace.models import Order
from .models import Conversation

U = get_user_model()


def relations(user):
    """Returns {other_user_id: reason} for everyone the user may message."""
    r = {}
    if user.role in ('support', 'admin'):
        for u in U.objects.exclude(pk=user.pk).filter(is_active=True):
            r[u.pk] = 'Support'
        return r
    for p in Pickup.objects.filter(Q(generator=user) | Q(collector=user)).select_related(
        'generator', 'collector'
    ):
        o = p.collector if p.generator_id == user.pk else p.generator
        if o:
            r[o.pk] = f'Pickup #{p.pk}'
    for o in Order.objects.filter(Q(buyer=user) | Q(listing__owner=user)).select_related(
        'buyer', 'listing__owner'
    ):
        other = o.listing.owner if o.buyer_id == user.pk else o.buyer
        r[other.pk] = f'Order #{o.pk}'
        for p in o.listing.pickups.exclude(
            collector=None
        ):  # collector <-> buyer through the order's pickup
            if user.pk == o.buyer_id and p.collector_id:
                r[p.collector_id] = f'Order #{o.pk} pickup'
            if user.pk == p.collector_id:
                r[o.buyer_id] = f'Order #{o.pk} pickup'
    from apps.firms.models import ProductOrder

    for po in ProductOrder.objects.filter(
        Q(buyer=user) | Q(product__firm__owner=user)
    ).select_related('buyer', 'product__firm__owner'):
        other = po.product.firm.owner if po.buyer_id == user.pk else po.buyer
        r.setdefault(other.pk, f'Product order #{po.pk}')
    for u in U.objects.filter(role__in=['support', 'admin'], is_active=True):
        r.setdefault(u.pk, 'Support')
    if (
        user.role in STAFF_ROLES
    ):  # developers, analysts, HR and maintenance can reach the whole team
        for u in U.objects.filter(role__in=STAFF_ROLES, is_active=True):
            r.setdefault(u.pk, 'Staff team')
    r.pop(user.pk, None)
    return r


def can_chat(a, b):
    return b.pk in relations(a)


def get_conversation(a, b):
    lo, hi = (a, b) if a.pk < b.pk else (b, a)
    c, _ = Conversation.objects.get_or_create(
        user_a=lo, user_b=hi, defaults={'context': relations(a).get(b.pk, '')}
    )
    return c
