"""Money rules in one place: tariff, settlement and payouts. All amounts are whole KES.
- A buyer pays the platform once (M-Pesa STK). Nothing reaches the seller or collector until the goods are delivered.
- Material order delivered  -> collector gets the delivery fee (fixed tariff), seller gets price minus platform fee.
- Product order handed over -> firm gets price minus platform fee.
- Payee balances are 'owed' until the admin pays out and records the M-Pesa reference (B2C automation can replace that step).
"""

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from apps.core.audit import audit, notify
from apps.marketplace.matching import km, point
from . import daraja
from .models import Payout, Transaction


def delivery_fee(listing, dest_point):
    """Same published formula for every collector: base + per kg + per km (listing -> destination)."""
    t = settings.TARIFF
    d = km(point(listing), dest_point)
    return int(round(t['BASE'] + t['PER_KG'] * float(listing.kg) + t['PER_KM'] * d))


def product_delivery_fee(product, qty, dest_point):
    t = settings.TARIFF
    d = km(product.firm.point, dest_point)
    return int(round(t['BASE'] + t['PER_KG'] * product.weight_kg * qty + t['PER_KM'] * d))


def fee_cut(amount):
    return int(round(amount * settings.PLATFORM_FEE))


def record_payment_in(payment):
    t = payment.target
    Transaction.objects.get_or_create(
        kind='payment_in',
        order=payment.order,
        product_order=payment.product_order,
        reference=payment.receipt,
        defaults=dict(
            status='received', payer=t.buyer, amount=payment.amount, note='M-Pesa STK push'
        ),
    )


@transaction.atomic
def settle_order(order, collector=None, request=None):
    """Called when the pickup of a paid order is delivered. Idempotent."""
    if (
        Transaction.objects.filter(order=order, kind='collection_fee').exists()
        or not order.payments.filter(status='success').exists()
    ):
        return
    now = timezone.now()
    fee = order.delivery_fee
    value = order.value
    cut = fee_cut(value)
    if collector and fee:
        Transaction.objects.create(
            kind='collection_fee',
            status='owed',
            payer=order.buyer,
            payee=collector,
            amount=fee,
            order=order,
            note='Fixed tariff',
        )
    else:
        cut += fee  # no collector involved: fee stays with the platform
    Transaction.objects.create(
        kind='material_sale',
        status='owed',
        payer=order.buyer,
        payee=order.listing.owner,
        amount=value - fee_cut(value),
        order=order,
        note=f'{order.listing.material.name} {order.listing.kg} kg',
    )
    Transaction.objects.create(
        kind='platform_fee',
        status='retained',
        payer=order.buyer,
        amount=cut,
        order=order,
        settled=now,
    )
    for u, a in ((collector, fee), (order.listing.owner, value - fee_cut(value))):
        if u and a:
            notify(
                u,
                'Payment owed to you',
                f'KES {a} for order #{order.pk} will be paid out by the platform',
                '/wallet/',
            )
    audit(request, 'ledger.order_settled', f'order #{order.pk} fee {fee} cut {cut}')


@transaction.atomic
def settle_product(po, request=None, collector=None):
    if Transaction.objects.filter(product_order=po, kind='product_sale').exists():
        return
    cut = fee_cut(po.value)
    if po.delivery_fee and collector:
        Transaction.objects.create(
            kind='collection_fee',
            status='owed',
            payer=po.buyer,
            payee=collector,
            amount=po.delivery_fee,
            product_order=po,
            note='Delivery, fixed tariff',
        )
        notify(
            collector,
            'Payment owed to you',
            f'KES {po.delivery_fee} for delivery of product order #{po.pk}',
            '/wallet/',
        )
    elif po.delivery_fee:
        cut += po.delivery_fee
    Transaction.objects.create(
        kind='product_sale',
        status='owed',
        payer=po.buyer,
        payee=po.seller,
        amount=po.value - fee_cut(po.value),
        product_order=po,
        note=f'{po.qty} x {po.product.name}',
    )
    Transaction.objects.create(
        kind='platform_fee',
        status='retained',
        payer=po.buyer,
        amount=cut,
        product_order=po,
        settled=timezone.now(),
    )
    notify(
        po.seller,
        'Payment owed to you',
        f'KES {po.value - fee_cut(po.value)} for product order #{po.pk}',
        '/wallet/',
    )
    audit(request, 'ledger.product_settled', f'product order #{po.pk} cut {cut}')


def balances(user):
    q = Transaction.objects.filter(payee=user)
    s = lambda st: q.filter(status=st).aggregate(t=Sum('amount'))['t'] or 0
    return {'owed': s('owed'), 'paid': s('paid')}


@transaction.atomic
def pay_out(user, reference, request=None):
    """Admin records that everything owed to `user` was paid via M-Pesa (reference required)."""
    rows = Transaction.objects.select_for_update().filter(
        payee=user, status='owed', payout__isnull=True
    )
    total = rows.aggregate(t=Sum('amount'))['t'] or 0
    if not total:
        return 0
    rows.update(status='paid', reference=reference[:30], settled=timezone.now())
    notify(user, 'Payout sent', f'KES {total} was sent to your M-Pesa ({reference})', '/wallet/')
    audit(request, 'ledger.payout', f'{user.email} KES {total} ref {reference}')
    return total


def start_payout(user, request=None):
    """Send everything owed to `user` by M-Pesa B2C. Rows stay 'owed' (attached to the payout) until Safaricom confirms."""
    from apps.accounts.models import normalise_phone

    phone = normalise_phone(user.phone or '')
    if not phone:
        raise daraja.DarajaError(f'{user.name} has no valid M-Pesa phone number.')
    with transaction.atomic():
        rows = Transaction.objects.select_for_update().filter(
            payee=user, status='owed', payout__isnull=True
        )
        total = rows.aggregate(t=Sum('amount'))['t'] or 0
        if total < 10:
            raise daraja.DarajaError('Nothing to pay out (M-Pesa minimum is KES 10).')
        po = Payout.objects.create(user=user, phone=phone, amount=total)
        rows.update(payout=po)
    try:
        j = daraja.b2c(phone, total, f'CircularAI payout {po.pk}')
    except daraja.DarajaError as e:
        finish_payout(po, False, '', str(e))
        raise
    po.conversation_id, po.originator_id = j.get('ConversationID', ''), j.get(
        'OriginatorConversationID', ''
    )
    po.save(update_fields=['conversation_id', 'originator_id'])
    audit(request, 'ledger.payout_sent', f'{user.email} KES {total} payout #{po.pk}')
    return po


@transaction.atomic
def finish_payout(po, ok, receipt='', desc=''):
    po = Payout.objects.select_for_update().get(pk=po.pk)
    if po.status != 'pending':
        return po  # callbacks can repeat
    po.status = 'success' if ok else 'failed'
    po.receipt = receipt[:20]
    po.result_desc = desc[:200]
    po.save()
    if ok:
        po.rows.update(status='paid', reference=receipt[:30], settled=timezone.now())
        notify(
            po.user,
            'Payout sent',
            f'KES {po.amount} was sent to your M-Pesa ({receipt})',
            '/wallet/',
        )
    else:
        po.rows.update(payout=None)  # money is still owed; admin can retry
    return po
