from django.conf import settings
from django.db import models
from apps.marketplace.matching import km, point


class Firm(models.Model):
    """A registered manufacturer that turns recovered material into reusable products. It serves buyers and supplies within radius_km."""

    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='firm'
    )
    name = models.CharField(max_length=80)
    area = models.CharField(max_length=40)
    lat = models.FloatField(null=True, blank=True)
    lon = models.FloatField(null=True, blank=True)
    radius_km = models.PositiveIntegerField(default=30)
    phone = models.CharField(max_length=14, blank=True)
    about = models.CharField(max_length=400, blank=True)
    materials = models.ManyToManyField(
        'marketplace.Material', blank=True, related_name='firms'
    )  # materials the firm buys
    verified = models.BooleanField(default=False)  # admin approves before the firm is public
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name

    @property
    def point(self):
        return point(self)

    def distance(self, pt):
        return round(km(self.point, pt), 1)

    def serves(self, pt):
        return km(self.point, pt) <= self.radius_km


class Product(models.Model):
    firm = models.ForeignKey(Firm, on_delete=models.CASCADE, related_name='products')
    name = models.CharField(max_length=80)
    about = models.CharField(max_length=300, blank=True)
    price = models.PositiveIntegerField()  # KES per unit
    stock = models.PositiveIntegerField(default=0)
    weight_kg = models.FloatField(default=1.0)  # per unit, used for the delivery fee
    made_from = models.ForeignKey(
        'marketplace.Material', null=True, blank=True, on_delete=models.SET_NULL
    )
    photo = models.ImageField(upload_to='products/', blank=True)
    active = models.BooleanField(default=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created']

    def __str__(self):
        return self.name


class ProductOrder(models.Model):
    STATUS = [
        ('pending', 'Awaiting payment'),
        ('paid', 'Paid'),
        ('fulfilled', 'Handed over'),
        ('cancelled', 'Cancelled'),
    ]
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name='orders')
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='product_orders'
    )
    qty = models.PositiveIntegerField(default=1)
    amount = models.PositiveIntegerField()
    delivery_fee = models.PositiveIntegerField(
        default=0
    )  # >0 means the buyer asked for delivery by a collector
    status = models.CharField(max_length=10, choices=STATUS, default='pending')
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created']

    @property
    def value(self):
        return self.amount - self.delivery_fee

    @property
    def seller(self):
        return self.product.firm.owner


class Delivery(models.Model):
    """Door delivery of a paid product order by a collector (same tariff as pickups)."""

    STATUS = [
        ('open', 'Waiting for a collector'),
        ('assigned', 'On the way'),
        ('delivered', 'Delivered'),
    ]
    product_order = models.OneToOneField(
        ProductOrder, on_delete=models.CASCADE, related_name='delivery'
    )
    collector = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='deliveries',
    )
    status = models.CharField(max_length=10, choices=STATUS, default='open')
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created']
