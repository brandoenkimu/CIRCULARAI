from django.contrib import admin
from .models import Pickup, CollectorProfile, Route

admin.site.register([Pickup, CollectorProfile, Route])
