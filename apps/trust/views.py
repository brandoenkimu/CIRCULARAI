from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from apps.core.ratelimit import limit
from apps.core.audit import audit, notify
from apps.core.permissions import role_required
from .models import Dispute, Review


def _parties(user, kind, ref):
    """Return (other_party, back_url) if `user` took part in this finished job, else raise 403."""
    from apps.logistics.models import Pickup
    from apps.marketplace.models import Order
    from apps.firms.models import ProductOrder

    if kind == 'pickup':
        p = get_object_or_404(Pickup, pk=ref, status='delivered')
        if user == p.generator and p.collector:
            return p.collector, '/pickups/'
        if user == p.collector:
            return p.generator, '/pickups/'
    elif kind == 'product':
        o = get_object_or_404(
            ProductOrder.objects.select_related('product__firm__owner'), pk=ref, status='fulfilled'
        )
        if user == o.buyer:
            return o.product.firm.owner, f'/product-orders/{o.pk}/'
        if user == o.product.firm.owner:
            return o.buyer, f'/product-orders/{o.pk}/'
    elif kind == 'order':
        o = get_object_or_404(Order, pk=ref, status='delivered')
        if user == o.buyer:
            return o.listing.owner, f'/orders/{o.pk}/'
        if user == o.listing.owner:
            return o.buyer, f'/orders/{o.pk}/'
    raise PermissionDenied


@login_required
@limit('review', 10, 60)
def review(request, kind, ref):
    other, back = _parties(request.user, kind, ref)
    mine = Review.objects.filter(rater=request.user, kind=kind, ref=ref).first()
    if request.method == 'POST' and not mine:
        try:
            stars = int(request.POST.get('stars', 0))
        except ValueError:
            stars = 0
        if not 1 <= stars <= 5:
            messages.error(request, 'Choose 1 to 5 stars.')
        else:
            Review.objects.create(
                rater=request.user,
                ratee=other,
                kind=kind,
                ref=ref,
                stars=stars,
                comment=request.POST.get('comment', '')[:300],
            )
            audit(request, 'review.created', f'{kind} #{ref} -> {other.email} {stars}*')
            notify(
                other,
                'You received a review',
                f'{stars} stars from {request.user.name}',
                '/profile/',
            )
            messages.success(request, 'Thanks for your review.')
            return redirect(back)
    return render(
        request,
        'trust/review.html',
        {'other': other, 'mine': mine, 'kind': kind, 'ref': ref, 'back': back},
    )


@login_required
@limit('dispute', 10, 60)
def dispute(request, kind, ref):
    from apps.logistics.models import Pickup
    from apps.marketplace.models import Order
    from apps.firms.models import ProductOrder

    u = request.user
    against = None
    try:
        if kind == 'pickup':
            p = get_object_or_404(Pickup, pk=ref)
            if u not in (p.generator, p.collector):
                raise PermissionDenied
            against = p.collector if u == p.generator else p.generator
        elif kind == 'product':
            o = get_object_or_404(
                ProductOrder.objects.select_related('product__firm__owner'), pk=ref
            )
            if u not in (o.buyer, o.product.firm.owner):
                raise PermissionDenied
            against = o.product.firm.owner if u == o.buyer else o.buyer
        elif kind == 'order':
            o = get_object_or_404(Order, pk=ref)
            if u not in (o.buyer, o.listing.owner):
                raise PermissionDenied
            against = o.listing.owner if u == o.buyer else o.buyer
        else:
            raise PermissionDenied
    except PermissionDenied:
        raise
    if request.method == 'POST':
        reason = request.POST.get('reason', '').strip()
        if len(reason) < 10:
            messages.error(request, 'Please describe the problem in a sentence or two.')
        else:
            d = Dispute.objects.create(
                raised_by=u, against=against, kind=kind, ref=ref, reason=reason[:400]
            )
            audit(request, 'dispute.raised', f'{kind} #{ref}')
            from django.contrib.auth import get_user_model

            for a in get_user_model().objects.filter(role__in=['admin', 'support'], is_active=True):
                notify(a, 'New dispute', f'{kind} #{ref}: {reason[:60]}', '/console/disputes/')
            messages.success(request, 'Your report was sent to the support team.')
            return redirect('dashboard')
    return render(request, 'trust/dispute.html', {'kind': kind, 'ref': ref, 'against': against})


@role_required('admin', 'support')
def admin_disputes(request):
    if request.method == 'POST':
        d = get_object_or_404(Dispute, pk=request.POST.get('dispute'))
        d.status = 'resolved'
        d.resolution = request.POST.get('resolution', '')[:300]
        d.save()
        audit(request, 'dispute.resolved', f'#{d.pk}')
        for u in (d.raised_by, d.against):
            if u:
                notify(
                    u,
                    'Dispute resolved',
                    d.resolution or 'The support team closed this report.',
                    '/dashboard/',
                )
        return redirect('admin-disputes')
    return render(
        request,
        'trust/disputes.html',
        {'rows': Dispute.objects.select_related('raised_by', 'against')[:100]},
    )
