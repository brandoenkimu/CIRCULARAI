"""Captures unhandled exceptions into ErrorEvent (grouped by kind+path) and lets Django render the 500 page."""

import traceback
from django.core.exceptions import PermissionDenied
from django.http import Http404
from .models import ErrorEvent


class ErrorTrackingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exc):
        if isinstance(exc, (PermissionDenied, Http404)):
            return None  # normal outcomes, not failures
        try:
            kind = type(exc).__name__
            e = ErrorEvent.objects.filter(kind=kind, path=request.path[:200], status='open').first()
            if e:
                e.count += 1
                e.message = str(exc)[:1000]
                e.save()
            else:
                self._alert(kind, request.path)
                ErrorEvent.objects.create(
                    path=request.path[:200],
                    kind=kind,
                    message=str(exc)[:1000],
                    trace=traceback.format_exc()[-4000:],
                    user=request.user.email if request.user.is_authenticated else '',
                )
        except Exception:
            pass
        return None

    @staticmethod
    def _alert(kind, path):
        """Tell the admins (in-app and SMS if configured) the first time a new failure appears; at most one alert every 10 minutes."""
        from django.core.cache import cache
        from django.contrib.auth import get_user_model
        from .audit import notify

        if not cache.add('err-alert', 1, 600):
            return
        for a in get_user_model().objects.filter(role='admin', is_active=True):
            notify(a, 'New error on the site', f'{kind} at {path}', '/console/errors/')


class LastSeenMiddleware:
    """Stamps User.last_seen at most once a minute per user (cache-guarded, so it costs almost nothing)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, 'user', None)
        if user is not None and user.is_authenticated:
            from django.core.cache import cache
            from django.utils import timezone

            if cache.add(f'seen-{user.pk}', 1, 60):
                from django.contrib.auth import get_user_model

                get_user_model().objects.filter(pk=user.pk).update(last_seen=timezone.now())
        return self.get_response(request)
