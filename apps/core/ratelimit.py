"""Tiny per-user (or per-IP) rate limiter on Django's cache. Use on money and form endpoints:  @limit('pay', 8, 60)"""

from functools import wraps
from django.core.cache import cache
from django.http import HttpResponse


def limit(name, n, seconds):
    def deco(view):
        @wraps(view)
        def inner(request, *a, **kw):
            who = (
                request.user.pk
                if request.user.is_authenticated
                else request.META.get('REMOTE_ADDR', '?')
            )
            key = f'rl:{name}:{who}'
            cache.add(key, 0, seconds)
            try:
                c = cache.incr(key)
            except ValueError:
                cache.set(key, 1, seconds)
                c = 1
            if c > n:
                return HttpResponse(
                    'Too many requests. Please wait a minute and try again.', status=429
                )
            return view(request, *a, **kw)

        return inner

    return deco
