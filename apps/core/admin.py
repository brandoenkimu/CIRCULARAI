from django.contrib import admin
from .models import AuditLog, ErrorEvent, Notification, WarehouseFact

admin.site.register([AuditLog, ErrorEvent, Notification, WarehouseFact])
