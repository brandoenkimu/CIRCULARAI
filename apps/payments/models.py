from django.conf import settings
from django.db import models


class Payment(models.Model):
    STATUS = [
        ('initiated', 'Initiated'),
        ('pending', 'Awaiting PIN'),
        ('success', 'Paid'),
        ('failed', 'Failed'),
        ('cancelled', 'Cancelled'),
        ('timeout', 'Timed out'),
    ]
    order = models.ForeignKey(
        'marketplace.Order',
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='payments',
    )
    product_order = models.ForeignKey(
        'firms.ProductOrder',
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='payments',
    )
    phone = models.CharField(max_length=12)  # 2547XXXXXXXX
    amount = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=STATUS, default='initiated')
    merchant_request_id = models.CharField(max_length=64, blank=True)
    checkout_request_id = models.CharField(max_length=64, blank=True, db_index=True)
    receipt = models.CharField(max_length=20, blank=True)  # MpesaReceiptNumber
    result_code = models.IntegerField(null=True, blank=True)
    result_desc = models.CharField(max_length=200, blank=True)
    callback_raw = models.JSONField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created']

    @property
    def target(self):
        return self.order or self.product_order

    @property
    def buyer(self):
        return self.target.buyer


class Payout(models.Model):
    """One M-Pesa B2C transfer to a user, covering all their owed ledger rows at that moment."""

    STATUS = [('pending', 'Sending'), ('success', 'Paid'), ('failed', 'Failed')]
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='payouts'
    )
    phone = models.CharField(max_length=15)
    amount = models.PositiveIntegerField()
    status = models.CharField(max_length=8, choices=STATUS, default='pending')
    conversation_id = models.CharField(max_length=60, blank=True)
    originator_id = models.CharField(max_length=60, blank=True)
    receipt = models.CharField(max_length=20, blank=True)
    result_desc = models.CharField(max_length=200, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created']


class Transaction(models.Model):
    """Every movement of money on the platform. payer/payee of None means the platform itself.
    received = money in from M-Pesa, owed = platform owes the payee, paid = paid out, retained = platform's own fee.
    """

    KIND = [
        ('payment_in', 'Payment received'),
        ('collection_fee', 'Collection fee'),
        ('material_sale', 'Material sale'),
        ('product_sale', 'Product sale'),
        ('platform_fee', 'Platform fee'),
    ]
    STATUS = [
        ('received', 'Received'),
        ('owed', 'Owed'),
        ('paid', 'Paid out'),
        ('retained', 'Retained'),
    ]
    kind = models.CharField(max_length=16, choices=KIND)
    status = models.CharField(max_length=10, choices=STATUS)
    payer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='tx_out',
    )
    payee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='tx_in',
    )
    amount = models.PositiveIntegerField()
    order = models.ForeignKey(
        'marketplace.Order',
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='transactions',
    )
    product_order = models.ForeignKey(
        'firms.ProductOrder',
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='transactions',
    )
    pickup = models.ForeignKey(
        'logistics.Pickup', null=True, blank=True, on_delete=models.SET_NULL, related_name='+'
    )
    payout = models.ForeignKey(
        Payout, null=True, blank=True, on_delete=models.SET_NULL, related_name='rows'
    )
    reference = models.CharField(max_length=30, blank=True)  # M-Pesa receipt or payout reference
    note = models.CharField(max_length=120, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    settled = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created', '-id']
