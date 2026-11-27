from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User


@admin.register(User)
class UA(UserAdmin):
    ordering = ('email',)
    list_display = ('email', 'name', 'role', 'area', 'is_active')
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        ('Profile', {'fields': ('name', 'phone', 'role', 'area', 'reliability', 'is_demo')}),
        ('Permissions', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups')}),
    )
    add_fieldsets = (
        (
            None,
            {'classes': ('wide',), 'fields': ('email', 'name', 'role', 'password1', 'password2')},
        ),
    )
    search_fields = ('email', 'name', 'phone')
