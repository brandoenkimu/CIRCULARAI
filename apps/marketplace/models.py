from django.conf import settings
from django.db import models


class Material(models.Model):
    """Material classes. recovery_rate / price / co2 are indicative defaults an admin can tune."""

    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=40)
    price_per_kg = models.DecimalField(max_digits=7, decimal_places=2)  # KES
    recovery_rate = models.FloatField()  # 0..1 share that can be recovered when clean
    co2_per_kg = models.FloatField()  # kg CO2e avoided per kg recycled (indicative)
    scan_label = models.CharField(
        max_length=20, blank=True
    )  # label the CNN predicts for this material

    def __str__(self):
        return self.name


class Listing(models.Model):
    STATUS = [
        ('open', 'Open'),
        ('reserved', 'Reserved'),
        ('sold', 'Sold'),
        ('cancelled', 'Cancelled'),
    ]
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='listings'
    )
    material = models.ForeignKey(Material, on_delete=models.PROTECT)
    kg = models.DecimalField(max_digits=8, decimal_places=1)
    quality = models.FloatField(default=0.8)  # 0..1
    area = models.CharField(max_length=40)
    lat = models.FloatField(null=True, blank=True)
    lon = models.FloatField(null=True, blank=True)
    note = models.CharField(max_length=300, blank=True)
    photo = models.ImageField(upload_to='listings/', blank=True)
    scan = models.ForeignKey('ml.ScanRecord', null=True, blank=True, on_delete=models.SET_NULL)
    status = models.CharField(max_length=10, choices=STATUS, default='open')
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created']

    @property
    def recoverable_kg(self):
        return round(float(self.kg) * self.material.recovery_rate * self.quality, 1)

    @property
    def value(self):
        return round(self.recoverable_kg * float(self.material.price_per_kg))

    @property
    def co2(self):
        return round(self.recoverable_kg * self.material.co2_per_kg, 1)


class Order(models.Model):
    STATUS = [
        ('pending', 'Awaiting payment'),
        ('paid', 'Paid'),
        ('collected', 'Collected'),
        ('delivered', 'Delivered'),
        ('cancelled', 'Cancelled'),
    ]
    listing = models.ForeignKey(Listing, on_delete=models.PROTECT, related_name='orders')
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='purchases'
    )
    amount = (
        models.PositiveIntegerField()
    )  # KES total payable = material value + delivery fee (whole shillings: Daraja needs integers)
    delivery_fee = models.PositiveIntegerField(
        default=0
    )  # paid to the collector; same published tariff for everyone
    status = models.CharField(max_length=10, choices=STATUS, default='pending')
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created']

    @property
    def seller(self):
        return self.listing.owner

    @property
    def value(self):
        return self.amount - self.delivery_fee
