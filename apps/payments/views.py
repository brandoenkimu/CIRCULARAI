"""Pay an order with M-Pesa STK Push. Flow:
buyer clicks Pay -> /payments/pay/<order>/ -> Daraja prompts phone -> buyer enters PIN ->
Daraja POSTs result to /payments/mpesa/callback/<secret>/ -> Payment + Order updated -> buyer page polls /payments/status/<id>/
"""

import json
from apps.core.paging import paginate
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
import hmac
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from apps.accounts.models import normalise_phone
from apps.core.ratelimit import limit
from apps.core.audit import audit, notify
from apps.marketplace.models import Order
from . import daraja, ledger
from .models import Payment


def _start(request, target, ref, back):
    if not request.user.email_verified:
        messages.error(
            request, 'Confirm your email first (check your inbox or press Resend link), then pay.'
        )
        return redirect(*back)
    if target.status != 'pending':
        messages.info(request, 'This order is already paid.')
        return redirect(*back)
    phone = normalise_phone(request.POST.get('phone') or request.user.phone)
    if not phone:
        messages.error(request, 'Enter a valid Safaricom number, e.g. 0712 345 678.')
        return redirect(*back)
    if not daraja.configured():
        messages.error(
            request, 'M-Pesa is not configured on this server (set MPESA_* variables in .env).'
        )
        return redirect(*back)
    kw = {'order': target} if isinstance(target, Order) else {'product_order': target}
    p = Payment.objects.create(phone=phone, amount=target.amount, **kw)
    try:
        j = daraja.stk_push(phone, target.amount, ref)
    except daraja.DarajaError as e:
        p.status = 'failed'
        p.result_desc = str(e)[:200]
        p.save()
        audit(request, 'payment.error', f'{ref}: {e}')
        messages.error(request, f'Could not start payment: {e}')
        return redirect(*back)
    p.merchant_request_id, p.checkout_request_id, p.status = (
        j['MerchantRequestID'],
        j['CheckoutRequestID'],
        'pending',
    )
    p.save()
    audit(request, 'payment.stk_sent', f'{ref} KES {target.amount} to {phone[:6]}***{phone[-3:]}')
    return redirect('payment-wait', pk=p.pk)


@login_required
@require_POST
@limit('pay', 10, 60)
def pay(request, order_id):
    o = get_object_or_404(Order, pk=order_id, buyer=request.user)
    return _start(request, o, f'ORDER{o.pk}', ('order-detail', o.pk))


@login_required
@require_POST
@limit('pay_product', 10, 60)
def pay_product(request, order_id):
    from apps.firms.models import ProductOrder

    o = get_object_or_404(ProductOrder, pk=order_id, buyer=request.user)
    return _start(request, o, f'PROD{o.pk}', ('product-order', o.pk))


@login_required
def wait(request, pk):
    p = get_object_or_404(Payment, pk=pk)
    if p.buyer != request.user:
        raise PermissionDenied
    return render(request, 'payments/wait.html', {'p': p})


@login_required
def status(request, pk):
    p = get_object_or_404(Payment, pk=pk)
    if p.buyer != request.user:
        raise PermissionDenied
    if (
        p.status == 'pending' and daraja.configured()
    ):  # fall back to polling Daraja if the callback is slow/lost
        from django.utils import timezone

        if (timezone.now() - p.updated).total_seconds() > 25:
            try:
                j = daraja.stk_query(p.checkout_request_id)
                if 'ResultCode' in j:
                    _apply(p, int(j['ResultCode']), j.get('ResultDesc', ''), None)
            except daraja.DarajaError:
                pass
            p.refresh_from_db()
    return JsonResponse({'status': p.status, 'receipt': p.receipt, 'desc': p.result_desc})


def _apply(p, code, desc, items):
    """Idempotently record the result of an STK push."""
    with transaction.atomic():
        p = Payment.objects.select_for_update().get(pk=p.pk)
        if p.status in ('success', 'failed', 'cancelled', 'timeout'):
            return p
        p.result_code, p.result_desc = code, desc[:200]
        if code == 0:
            meta = {i.get('Name'): i.get('Value') for i in (items or [])}
            if (
                meta and int(float(meta.get('Amount', p.amount))) != p.amount
            ):  # amount must match the order
                p.status = 'failed'
                p.result_desc = 'Amount mismatch'
                p.save()
                return p
            p.status = 'success'
            p.receipt = str(meta.get('MpesaReceiptNumber', ''))[:20]
            if p.order:
                o = p.order
                o.status = 'paid'
                o.save()
                o.listing.status = 'sold'
                o.listing.save()
                notify(
                    o.listing.owner,
                    'Payment received',
                    f'Order #{o.pk}: KES {p.amount} paid ({p.receipt})',
                    '/orders/',
                )
            else:
                po = p.product_order
                po.status = 'paid'
                po.save()
                pr = po.product
                pr.stock = max(0, pr.stock - po.qty)
                pr.save(update_fields=['stock'])
                if po.delivery_fee:
                    from apps.firms.models import Delivery

                    Delivery.objects.get_or_create(product_order=po)
                notify(
                    po.seller,
                    'New paid product order',
                    f'{po.qty} x {pr.name}: KES {p.amount} paid. Hand it over to release your payment.',
                    '/product-orders/',
                )
            ledger.record_payment_in(p)
        else:
            p.status = {1032: 'cancelled', 1037: 'timeout'}.get(code, 'failed')
        p.save()
    return p


@csrf_exempt
@require_POST
def callback(request, secret):
    """Daraja server-to-server callback. Public URL guarded by an unguessable path secret and by matching a known CheckoutRequestID."""
    if secret != settings.MPESA['CALLBACK_SECRET']:
        return HttpResponse(status=404)
    try:
        cb = json.loads(request.body)['Body']['stkCallback']
        cid = cb['CheckoutRequestID']
    except (ValueError, KeyError, TypeError):
        return JsonResponse({'ResultCode': 1, 'ResultDesc': 'Bad payload'}, status=400)
    p = Payment.objects.filter(checkout_request_id=cid).first()
    if p is None:
        return JsonResponse(
            {'ResultCode': 0, 'ResultDesc': 'Accepted'}
        )  # unknown id: ack so Daraja stops retrying, ignore
    p.callback_raw = cb
    p.save(update_fields=['callback_raw'])
    _apply(
        p,
        int(cb.get('ResultCode', 1)),
        cb.get('ResultDesc', ''),
        (cb.get('CallbackMetadata') or {}).get('Item'),
    )
    audit(None, 'payment.callback', f'pay {p.pk} code {cb.get("ResultCode")}')
    return JsonResponse({'ResultCode': 0, 'ResultDesc': 'Accepted'})


# ---------------------------- wallet and admin payouts ----------------------------
from django.db.models import Sum
from apps.core.permissions import role_required
from .models import Payout, Transaction


@login_required
def wallet(request):
    u = request.user
    rows = Transaction.objects.filter(payee=u).select_related(
        'order__listing__material', 'product_order__product', 'payer'
    )[:100]
    sent = (
        Transaction.objects.filter(payer=u, kind='payment_in').aggregate(t=Sum('amount'))['t'] or 0
    )
    return render(
        request,
        'payments/wallet.html',
        {
            'rows': rows,
            'bal': ledger.balances(u),
            'sent': sent,
            'tariff': settings.TARIFF,
            'fee': settings.PLATFORM_FEE * 100,
        },
    )


@role_required('admin')
def console(request):
    from django.contrib.auth import get_user_model

    U = get_user_model()
    if request.method == 'POST':
        u = get_object_or_404(U, pk=request.POST.get('user'))
        ref = request.POST.get('reference', '').strip()
        if request.POST.get('mode') == 'b2c':
            try:
                po = ledger.start_payout(u, request)
                messages.success(
                    request,
                    f'Payout of KES {po.amount} sent to {u.name}\'s M-Pesa. It is marked paid when Safaricom confirms.',
                )
            except daraja.DarajaError as e:
                messages.error(request, str(e))
        elif len(ref) < 6:
            messages.error(request, 'Enter the M-Pesa transaction code for this payout.')
        else:
            t = ledger.pay_out(u, ref, request)
            messages.success(request, f'Recorded payout of KES {t} to {u.name}.')
        return redirect('admin-payments')
    tot = lambda **kw: Transaction.objects.filter(**kw).aggregate(t=Sum('amount'))['t'] or 0
    owed = [
        (U.objects.get(pk=r['payee']), r['t'], r['n'])
        for r in Transaction.objects.filter(status='owed')
        .values('payee')
        .annotate(t=Sum('amount'), n=models_count())
        .order_by('-t')
    ]
    return render(
        request,
        'console/payments.html',
        {
            'received': tot(kind='payment_in'),
            'owed_total': tot(status='owed'),
            'paid_total': tot(status='paid'),
            'fees': tot(kind='platform_fee'),
            'owed': owed,
            'rows': paginate(request, Transaction.objects.select_related('payer', 'payee'), 25, 'page'),
            'tariff': settings.TARIFF,
            'b2c': daraja.b2c_configured(),
            'payouts': paginate(request, Payout.objects.select_related('user'), 10, 'pp'),
        },
    )


def models_count():
    from django.db.models import Count

    return Count('id')


@csrf_exempt
@require_POST
def b2c_result(request, secret):
    """Safaricom posts the B2C outcome here."""
    if not hmac.compare_digest(secret, settings.MPESA['CALLBACK_SECRET']):
        raise Http404
    try:
        r = json.loads(request.body)['Result']
    except (ValueError, KeyError):
        return JsonResponse({'ResultCode': 1, 'ResultDesc': 'bad payload'}, status=400)
    po = (
        Payout.objects.filter(conversation_id=r.get('ConversationID')).first()
        or Payout.objects.filter(originator_id=r.get('OriginatorConversationID')).first()
    )
    if po:
        items = (
            {
                i.get('Key'): i.get('Value')
                for i in (r.get('ResultParameters') or {}).get('ResultParameter', [])
            }
            if isinstance(r.get('ResultParameters'), dict)
            else {}
        )
        ledger.finish_payout(
            po,
            r.get('ResultCode') == 0,
            str(items.get('TransactionReceipt') or r.get('TransactionID', '')),
            r.get('ResultDesc', ''),
        )
    return JsonResponse({'ResultCode': 0, 'ResultDesc': 'Accepted'})


@csrf_exempt
@require_POST
def b2c_timeout(request, secret):
    if not hmac.compare_digest(secret, settings.MPESA['CALLBACK_SECRET']):
        raise Http404
    return JsonResponse(
        {'ResultCode': 0, 'ResultDesc': 'Accepted'}
    )  # outcome still arrives on the result URL or stays pending for the admin


# ---------------------------- reports (CSV) ----------------------------
import csv
from django.db.models import Count, Q
from django.db.models.functions import TruncMonth


def _csv(name, header, rows):
    r = HttpResponse(content_type='text/csv')
    r['Content-Disposition'] = f'attachment; filename="{name}.csv"'
    w = csv.writer(r)
    w.writerow(header)
    w.writerows(rows)
    return r


@role_required('admin')
def reports(request):
    from apps.marketplace.models import Listing
    from django.contrib.auth import get_user_model

    kind = request.GET.get('file')
    if kind == 'ledger':
        return _csv(
            'ledger',
            [
                'id',
                'date',
                'type',
                'status',
                'payer',
                'payee',
                'amount_kes',
                'order',
                'product_order',
                'reference',
            ],
            [
                (
                    t.pk,
                    t.created.isoformat(timespec='seconds'),
                    t.kind,
                    t.status,
                    t.payer.email if t.payer else 'platform',
                    t.payee.email if t.payee else 'platform',
                    t.amount,
                    t.order_id or '',
                    t.product_order_id or '',
                    t.reference,
                )
                for t in Transaction.objects.select_related('payer', 'payee')
            ],
        )
    if kind == 'earnings':
        out = []
        for u in get_user_model().objects.filter(
            role__in=['collector', 'manufacturer', 'generator']
        ):
            q = Transaction.objects.filter(payee=u)
            a = lambda st: q.filter(status=st).aggregate(t=Sum('amount'))['t'] or 0
            if q.exists():
                out.append(
                    (
                        u.email,
                        u.role,
                        q.count(),
                        a('owed'),
                        a('paid'),
                        q.filter(kind='collection_fee').count(),
                    )
                )
        return _csv(
            'earnings', ['user', 'role', 'items', 'owed_kes', 'paid_kes', 'collection_jobs'], out
        )
    if kind == 'recovered':
        rows = (
            Listing.objects.annotate(m=TruncMonth('created'))
            .values('m', 'material__name')
            .annotate(kg=Sum('kg'), n=Count('id'))
            .order_by('m', 'material__name')
        )
        return _csv(
            'recovered_material',
            ['month', 'material', 'listings', 'kg'],
            [(r['m'].strftime('%Y-%m'), r['material__name'], r['n'], r['kg']) for r in rows],
        )
    if kind == 'orders':
        from apps.marketplace.models import Order

        return _csv(
            'orders',
            [
                'id',
                'date',
                'material',
                'kg',
                'seller',
                'buyer',
                'value_kes',
                'delivery_fee_kes',
                'status',
            ],
            [
                (
                    o.pk,
                    o.created.date(),
                    o.listing.material.name,
                    o.listing.kg,
                    o.listing.owner.email,
                    o.buyer.email,
                    o.value,
                    o.delivery_fee,
                    o.status,
                )
                for o in Order.objects.select_related(
                    'listing__material', 'listing__owner', 'buyer'
                )
            ],
        )
    tot = lambda **kw: Transaction.objects.filter(**kw).aggregate(t=Sum('amount'))['t'] or 0
    return render(
        request,
        'console/reports.html',
        {
            'received': tot(kind='payment_in'),
            'fees': tot(kind='platform_fee'),
            'collector_fees': tot(kind='collection_fee'),
            'owed': tot(status='owed'),
            'paid': tot(status='paid'),
        },
    )


@login_required
def receipt(request, pk):
    """Printable receipt for a successful payment. Only the payer, support and admins may open it."""
    payment = get_object_or_404(Payment.objects.select_related('order', 'product_order'), pk=pk)
    if payment.status != 'success':
        raise Http404
    if request.user.pk != payment.buyer.pk and request.user.role not in ('admin', 'support'):
        raise PermissionDenied
    return render(
        request,
        'payments/receipt.html',
        {'p': payment, 'phone_hint': f'{payment.phone[:5]}***{payment.phone[-3:]}'},
    )
