"""Help centre: FAQ for everyone plus a contact form that emails the owner."""

from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect, render
from apps.accounts.recovery import mail_ok
from .ratelimit import limit

FAQ = [
    (
        'Getting started',
        [
            (
                'How do I create a listing?',
                'Open AI Scan, take a photo, enter the weight and press "List this". The estimated recovery and price are filled in for you.',
            ),
            (
                'Who can see my location?',
                'Only people you work with on a pickup or order. Collectors see the pickup point; nobody sees your home address on public pages.',
            ),
            (
                'Is it available in Swahili?',
                'Yes. Use the language switch in the top bar. Menus and key buttons are translated.',
            ),
        ],
    ),
    (
        'Payments',
        [
            (
                'How do I pay?',
                'Pay by M-Pesa on the order page. You receive a prompt on your phone; enter your PIN. A receipt is available once it succeeds.',
            ),
            (
                'When do collectors and sellers get paid?',
                'The platform records every payment, deducts a small fee, and sends the rest to the collector, seller or firm by M-Pesa. See Wallet for what is owed and paid.',
            ),
            (
                'My M-Pesa prompt did not appear',
                'Check the number is a Safaricom line, wait a minute and try again. If money left your account but the order shows unpaid, open a ticket with the M-Pesa code.',
            ),
        ],
    ),
    (
        'Account and privacy',
        [
            (
                'I forgot my password',
                'Use "Forgot password" on the sign-in page. A reset link is emailed to you.',
            ),
            (
                'Can I download or delete my data?',
                'Yes. Open Profile and use "Download my data" or "Delete my account". Payment records are kept as the law requires but are no longer linked to your name.',
            ),
            (
                'Why do staff sign in with a code?',
                'Staff accounts can see more data, so they confirm each sign-in with a one-time code sent to their email.',
            ),
        ],
    ),
]


@limit('contact', 5, 3600)
def help_page(request):
    if request.method == 'POST':
        if request.POST.get('website'):  # honeypot
            return redirect('help')
        name = request.POST.get('name', '').strip()[:80]
        email = request.POST.get('email', '').strip()[:120]
        text = request.POST.get('message', '').strip()[:2000]
        if not (name and '@' in email and len(text) >= 10):
            messages.error(
                request, 'Please fill in your name, email and a message of at least 10 characters.'
            )
            return redirect('help')
        mail_ok(
            settings.OWNER_EMAIL or settings.EMAIL_HOST_USER or settings.DEFAULT_FROM_EMAIL,
            f'CircularAI contact form: {name}',
            f'From: {name} <{email}>\n\n{text}',
        )
        messages.success(request, 'Message sent. We reply by email.')
        return redirect('help')
    return render(request, 'core/help.html', {'faq': FAQ})
