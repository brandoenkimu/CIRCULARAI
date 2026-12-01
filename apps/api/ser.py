"""Turn model objects into the small JSON shapes the mobile app reads."""

from django.utils import timezone
from apps.core.audit import kind_of
from apps.marketplace.matching import point


def photo(request, f):
    return request.build_absolute_uri(f.url) if f else None


def user(u):
    return {
        'id': u.pk,
        'name': u.name,
        'email': u.email,
        'phone': u.phone,
        'role': u.role,
        'area': u.area,
        'lat': u.lat,
        'lon': u.lon,
        'email_verified': u.email_verified,
        'sms_alerts': u.sms_alerts,
        'whatsapp_alerts': u.whatsapp_alerts,
    }


def person(u):
    """What another user may see about someone: no email, phone or exact position."""
    return {'id': u.pk, 'name': u.name, 'role': u.role, 'area': u.area}


def material(m):
    return {
        'id': m.pk,
        'slug': m.slug,
        'name': m.name,
        'price_per_kg': float(m.price_per_kg),
        'recovery_rate': m.recovery_rate,
        'co2_per_kg': m.co2_per_kg,
    }


def listing(request, l, extra=None):
    mine = request.user.is_authenticated and request.user.pk == l.owner_id
    lat, lon = point(l)
    out = {
        'id': l.pk,
        'material': material(l.material),
        'kg': float(l.kg),
        'quality': l.quality,
        'area': l.area,
        # only the owner sees the exact spot; everyone else gets ~1 km precision
        'lat': lat if mine else round(lat, 2),
        'lon': lon if mine else round(lon, 2),
        'note': l.note,
        'photo': photo(request, l.photo),
        'status': l.status,
        'value': l.value,
        'recoverable_kg': l.recoverable_kg,
        'co2': l.co2,
        'owner': person(l.owner),
        'mine': mine,
        'created': timezone.localtime(l.created).isoformat(),
    }
    out.update(extra or {})
    return out


def order(o, with_pay=False):
    out = {
        'id': o.pk,
        'status': o.status,
        'amount': o.amount,
        'delivery_fee': o.delivery_fee,
        'value': o.value,
        'listing_id': o.listing_id,
        'material': o.listing.material.name,
        'kg': float(o.listing.kg),
        'seller': person(o.listing.owner),
        'buyer': person(o.buyer),
        'created': timezone.localtime(o.created).isoformat(),
    }
    if with_pay:
        out['payments'] = [
            {'id': p.pk, 'status': p.status, 'receipt': p.receipt, 'amount': p.amount}
            for p in o.payments.all()[:5]
        ]
    return out


def pickup(p, dist=None):
    return {
        'id': p.pk,
        'status': p.status,
        'window': p.window,
        'stop_order': p.stop_order,
        'listing_id': p.listing_id,
        'material': p.listing.material.name,
        'kg': float(p.listing.kg),
        'area': p.listing.area,
        'lat': round(point(p.listing)[0], 4),
        'lon': round(point(p.listing)[1], 4),
        'generator': person(p.generator),
        'collector': person(p.collector) if p.collector else None,
        'dist_km': dist,
        'created': timezone.localtime(p.created).isoformat(),
    }


def product(request, p):
    return {
        'id': p.pk,
        'name': p.name,
        'about': p.about,
        'price': p.price,
        'stock': p.stock,
        'weight_kg': p.weight_kg,
        'photo': photo(request, p.photo),
        'firm': {'id': p.firm_id, 'name': p.firm.name, 'area': p.firm.area},
    }


def product_order(o):
    return {
        'id': o.pk,
        'status': o.status,
        'qty': o.qty,
        'amount': o.amount,
        'delivery_fee': o.delivery_fee,
        'product': o.product.name,
        'firm': o.product.firm.name,
        'created': timezone.localtime(o.created).isoformat(),
    }


def notification(n):
    return {
        'id': n.pk,
        'title': n.title,
        'body': n.body,
        'url': n.url,
        'kind': kind_of(n.url),
        'read': n.read,
        'created': timezone.localtime(n.created).isoformat(),
    }
