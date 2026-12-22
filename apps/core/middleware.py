"""Captures unhandled exceptions into ErrorEvent (grouped by kind+path) and lets Django render the 500 page."""

import traceback
from django.core.exceptions import PermissionDenied
from django.http import Http404
from .models import ErrorEvent


# Failures that need a person right now: the database or a payment is down, or the site is misconfigured.
CRITICAL_KINDS = {
    'OperationalError', 'DatabaseError', 'InterfaceError', 'InternalError', 'ImproperlyConfigured',
    'MemoryError', 'ConnectionError', 'SSLError',
}
CRITICAL_PATHS = ('/payments/', '/wallet/', '/api/v1/pay', '/api/v1/wallet', '/mpesa', '/api/v1/orders')
REPEAT_ALERTS = (10, 100, 1000)  # a known failure is announced again only when it has repeated this many times


def severity_of(kind, path):
    if kind in CRITICAL_KINDS or any(path.startswith(p) for p in CRITICAL_PATHS):
        return 'critical'
    return 'error'


def alert_error(e, came_back=False, repeat=False):
    """Tell admins and developers about one grouped failure. The link opens that exact error.
    Normal errors: in-app list and phone push only. Critical: also SMS and e-mail to the same people."""
    from django.contrib.auth import get_user_model
    from django.core.cache import cache
    from .audit import notify

    critical = e.severity == 'critical'
    if not critical:
        n = cache.get('err-alert-n', 0)
        if n >= 5:  # a burst of different failures: the error log has them all, do not flood phones
            return
        cache.set('err-alert-n', n + 1, 600)
    if critical:
        title = 'CRITICAL error on the site'
    elif came_back:
        title = 'An error came back'
    elif repeat:
        title = f'Error repeating ({e.count} times)'
    else:
        title = 'New error on the site'
    body = f'{e.kind} at {e.path}'
    url = f'/console/errors/{e.pk}/'
    people = list(get_user_model().objects.filter(role__in=('admin', 'developer'), is_active=True))
    for u in people:
        try:
            notify(u, title, body, url, sms=critical)
        except Exception:
            pass
    if critical:
        _email(people, title, f'{body}\n\n{e.message[:500]}\n\nOpen: /console/errors/{e.pk}/')


def _email(people, subject, body):
    from django.conf import settings
    from django.core.mail import send_mail

    to = [u.email for u in people if u.email]
    if not to:
        return
    try:
        send_mail(f'[CircularAI] {subject}', body, settings.DEFAULT_FROM_EMAIL, to, fail_silently=True)
    except Exception:
        pass


class ErrorTrackingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exc):
        if isinstance(exc, (PermissionDenied, Http404)):
            return None  # normal outcomes, not failures
        try:
            from django.utils import timezone

            kind = type(exc).__name__
            path = request.path[:200]
            e = ErrorEvent.objects.filter(kind=kind, path=path, status='open').first()
            if e:  # same failure again: count it, alert only at 10 / 100 / 1000 repeats
                e.count += 1
                e.message = str(exc)[:1000]
                e.last_seen = timezone.now()
                e.save()
                if e.count in REPEAT_ALERTS:
                    alert_error(e, repeat=True)
            else:
                came_back = ErrorEvent.objects.filter(kind=kind, path=path, status='resolved').exists()
                e = ErrorEvent.objects.create(
                    path=path,
                    kind=kind,
                    message=str(exc)[:1000],
                    trace=traceback.format_exc()[-4000:],
                    user=request.user.email if request.user.is_authenticated else '',
                    severity=severity_of(kind, path),
                    last_seen=timezone.now(),
                )
                alert_error(e, came_back=came_back)
        except Exception:
            pass
        return None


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
