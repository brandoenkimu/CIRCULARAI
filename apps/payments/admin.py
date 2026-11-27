from django.contrib import admin
from .models import Payment


@admin.register(Payment)
class PA(admin.ModelAdmin):
    list_display = ('id', 'order', 'phone', 'amount', 'status', 'receipt', 'created')
    readonly_fields = ('callback_raw',)
