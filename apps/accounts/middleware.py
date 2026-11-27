"""Log users out after IDLE_TIMEOUT_SECONDS without a request."""

import time
from django.conf import settings
from django.contrib.auth import logout


class IdleTimeoutMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            now = time.time()
            last = request.session.get('last_seen', now)
            if now - last > settings.IDLE_TIMEOUT_SECONDS:
                logout(request)
            else:
                request.session['last_seen'] = now
        return self.get_response(request)
