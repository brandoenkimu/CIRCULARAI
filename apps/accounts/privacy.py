"""Privacy rights: download everything we hold about you, or delete your account."""

import json
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from apps.core.audit import audit
from apps.core.ratelimit import limit
from .models import STAFF_ROLES


def _rows(queryset, fields):
    return list(queryset.values(*fields))


@login_required
@limit('export', 5, 3600)
def export_data(request):
    """A JSON file with the user's own records. Other people's messages and details are not included."""
    from apps.chat.models import Message
    from apps.marketplace.models import Listing, Order
    from apps.logistics.models import Pickup
    from apps.payments.models import Transaction
    from apps.ml.models import ScanRecord

    u = request.user
    data = {
        'exported_at': timezone.now().isoformat(),
        'profile': {
            'name': u.name,
            'email': u.email,
            'phone': u.phone,
            'role': u.role,
            'area': u.area,
            'joined': u.date_joined.isoformat(),
            'terms_accepted_at': u.terms_accepted_at,
        },
        'listings': _rows(
            Listing.objects.filter(owner=u),
            ['id', 'material__name', 'kg', 'area', 'status', 'created'],
        ),
        'orders': _rows(Order.objects.filter(buyer=u), ['id', 'listing_id', 'status', 'created']),
        'pickups': _rows(Pickup.objects.filter(generator=u), ['id', 'status', 'created']),
        'scans': _rows(
            ScanRecord.objects.filter(user=u), ['id', 'predicted', 'confidence', 'created']
        ),
        'messages_sent': _rows(Message.objects.filter(sender=u), ['id', 'body', 'created']),
        'money': _rows(
            Transaction.objects.filter(payer=u) | Transaction.objects.filter(payee=u),
            ['id', 'kind', 'status', 'amount', 'reference'],
        ),
    }
    audit(request, 'privacy.export', u.email)
    out = HttpResponse(json.dumps(data, indent=2, default=str), content_type='application/json')
    out['Content-Disposition'] = 'attachment; filename="my-circularai-data.json"'
    return out


@login_required
def delete_account(request):
    """Anonymise the account. Money records stay (the law requires it) but lose the personal link."""
    from apps.chat.models import Message
    from apps.payments import ledger

    u = request.user
    if u.role in STAFF_ROLES:
        messages.error(request, 'Staff accounts are closed by HR or an administrator.')
        return redirect('profile')
    owed = ledger.balances(u)['owed']
    if request.method == 'POST':
        if not u.check_password(request.POST.get('password', '')):
            messages.error(request, 'Wrong password.')
        elif owed:
            messages.error(request, f'KES {owed} is still owed to you. Withdraw it first.')
        else:
            audit(request, 'privacy.account_deleted', u.email)
            u.notifications.all().delete()
            u.push_subscriptions.all().delete()
            Message.objects.filter(sender=u).update(body='', deleted=True)
            u.name, u.phone, u.lat, u.lon = 'Deleted user', '', None, None
            u.email = f'deleted-{u.pk}@deleted.invalid'
            u.is_active, u.whatsapp_alerts, u.sms_alerts = False, False, False
            u.set_unusable_password()
            u.save()
            logout(request)
            messages.success(request, 'Your account was deleted.')
            return redirect('home')
    return render(request, 'accounts/delete.html', {'owed': owed})
