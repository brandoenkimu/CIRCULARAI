from django.contrib import admin
from .models import Material, Listing, Order

admin.site.register([Material, Listing, Order])
