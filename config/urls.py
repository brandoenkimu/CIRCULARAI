from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth.views import redirect_to_login
from django.urls import include, path

def admin_login(request, extra_context=None):
    """Django's own admin login would skip the emailed sign-in code, so send everyone through the normal login."""
    return redirect_to_login(request.get_full_path(), '/login/')


admin.site.login = admin_login

urlpatterns = [
    path('django-admin/', admin.site.urls),
    path('', include('apps.accounts.urls')),
    path('', include('apps.marketplace.urls')),
    path('', include('apps.logistics.urls')),
    path('', include('apps.chat.urls')),
    path('', include('apps.payments.urls')),
    path('', include('apps.ml.urls')),
    path('', include('apps.firms.urls')),
    path('', include('apps.trust.urls')),
    path('', include('apps.staff.urls')),
    path('', include('apps.social.urls')),
    path('api/v1/', include('apps.api.urls')),
    path('', include('apps.core.urls')),
]
if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL, document_root=settings.MEDIA_ROOT
    )  # in production serve media from object storage / nginx
