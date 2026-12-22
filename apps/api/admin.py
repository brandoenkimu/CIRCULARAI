from django.contrib import admin

from .models import AppInstall, AppRelease

admin.site.register(AppRelease)


@admin.register(AppInstall)
class AppInstallAdmin(admin.ModelAdmin):
    list_display = ('user', 'platform', 'app_version', 'first_seen', 'last_seen')
    list_filter = ('platform',)
