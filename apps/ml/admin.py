from django.contrib import admin
from .models import ModelVersion, ScanRecord

admin.site.register([ModelVersion, ScanRecord])
