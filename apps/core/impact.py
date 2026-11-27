"""Public impact page and personal recycling certificates."""

from datetime import timedelta
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.core.cache import cache
from django.db.models import Sum
from django.http import Http404
from django.shortcuts import render
from django.utils import timezone
from apps.marketplace.models import Listing
from apps.payments.models import Transaction
from .series import weekly

U = get_user_model()
SALT = 'ca.certificate'


def _totals(listings):
    items = list(listings.select_related('material'))
    return {
        'kg': round(sum(float(l.kg) for l in items), 1),
        'recovered_kg': round(sum(l.recoverable_kg for l in items), 1),
        'co2': round(sum(l.co2 for l in items), 1),
        'count': len(items),
    }


def impact(request):
    """Totals for everyone. No personal data, cached for five minutes."""
    data = cache.get('impact')
    if data is None:
        sold = Listing.objects.filter(status='sold')
        totals = _totals(sold)
        paid = (
            lambda kind: Transaction.objects.filter(kind=kind).aggregate(t=Sum('amount'))['t'] or 0
        )
        data = {
            **totals,
            'listed_kg': _totals(Listing.objects.all())['kg'],
            'to_collectors': paid('collection_fee'),
            'material_sales': paid('material_sale') + paid('product_sale'),
            'members': {
                'generators': U.objects.filter(role='generator').count(),
                'collectors': U.objects.filter(role='collector').count(),
                'recyclers': U.objects.filter(role__in=['buyer', 'manufacturer']).count(),
            },
            'chart': weekly((l.created, float(l.kg)) for l in Listing.objects.all()),
        }
        cache.set('impact', data, 300)
    return render(request, 'core/impact.html', data)


@login_required
def certificate(request):
    """A shareable certificate of the user's sold material. The link is signed, so it cannot be edited."""
    totals = _totals(Listing.objects.filter(owner=request.user, status='sold'))
    token = signing.dumps(
        {
            'n': request.user.name,
            'kg': totals['recovered_kg'],
            'co2': totals['co2'],
            'd': timezone.localdate().isoformat(),
        },
        salt=SALT,
    )
    return render(
        request,
        'core/certificate.html',
        {**totals, 'who': request.user.name, 'date': timezone.localdate(), 'token': token},
    )


def certificate_verify(request, token):
    try:
        data = signing.loads(token, salt=SALT, max_age=int(timedelta(days=365).total_seconds()))
    except signing.BadSignature:
        raise Http404
    return render(
        request,
        'core/certificate.html',
        {
            'who': data['n'],
            'recovered_kg': data['kg'],
            'co2': data['co2'],
            'date': data['d'],
            'verified': True,
        },
    )
