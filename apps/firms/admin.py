from django.contrib import admin
from .models import Delivery, Firm, Product, ProductOrder

admin.site.register(Firm)
admin.site.register(Product)
admin.site.register(ProductOrder)
admin.site.register(Delivery)
