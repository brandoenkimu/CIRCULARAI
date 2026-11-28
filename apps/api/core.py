"""Shared plumbing for the mobile API: bearer-token sign-in, JSON in/out, roles and rate limits."""

import json
from functools import wraps
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.http import Http404, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from apps.accounts.models import STAFF_ROLES
from .models import ApiToken, hash_key


def err(message, status=400, **extra):
    return JsonResponse({'error': message, **extra}, status=status)


def data(request):
    """Request fields as a plain dict, from a JSON body or a form / multipart upload."""
    if request.content_type == 'application/json':
        try:
            body = json.loads(request.body or b'{}')
        except ValueError:
            return {}
        return body if isinstance(body, dict) else {}
    return {k: v for k, v in request.POST.items()}


def _ip(request):
    return (
        request.META.get('HTTP_X_FORWARDED_FOR', request.META.get('REMOTE_ADDR', '?'))
        .split(',')[0]
        .strip()
    )


def throttle(name, who, n, seconds):
    """True when `who` has made more than n calls to `name` in the last `seconds`."""
    key = f'api:{name}:{who}'
    cache.add(key, 0, seconds)
    try:
        return cache.incr(key) > n
    except ValueError:
        cache.set(key, 1, seconds)
        return False


def _bearer(request, staff=False):
    """staff=False: members only. staff=True: staff only. staff='any': either.
    Keeping the two apart means a stolen member token can never reach staff data, and the reverse.
    """
    h = request.META.get('HTTP_AUTHORIZATION', '')
    if not h.lower().startswith('bearer '):
        return None
    t = ApiToken.objects.select_related('user').filter(key_hash=hash_key(h[7:].strip())).first()
    if not t or t.expires < timezone.now() or not t.user.is_active:
        return None
    is_staff = t.user.role in STAFF_ROLES
    if staff != 'any' and is_staff != bool(staff):
        return None  # also covers a member promoted to staff (or the reverse) after the token was issued
    if not t.last_used or (timezone.now() - t.last_used).total_seconds() > 300:
        ApiToken.objects.filter(pk=t.pk).update(last_used=timezone.now())
    return t


def endpoint(*methods, auth=True, roles=None, rate=None, staff=False):
    """Mark a view as an API endpoint.
    methods  allowed HTTP methods        auth   require a valid bearer token
    roles    allowed user roles          rate   (name, calls, seconds) limit per user (or per IP when signed out)
    staff    False members only, True staff only, 'any' both
    """

    def deco(fn):
        @csrf_exempt
        @wraps(fn)
        def inner(request, *a, **kw):
            if request.method not in methods:
                return err('Method not allowed.', 405)
            if auth:
                t = _bearer(request, staff)
                if not t:
                    return err('Please sign in again.', 401, code='auth')
                request.user, request.token = t.user, t
                if roles and t.user.role not in roles:
                    return err('Your account type cannot do this.', 403)
                from django.core.cache import cache as c

                if c.add(f'seen:{t.user.pk}', 1, 60):  # online / last seen, at most once a minute
                    type(t.user).objects.filter(pk=t.user.pk).update(last_seen=timezone.now())
            if rate:
                who = request.user.pk if auth else _ip(request)
                if throttle(rate[0], who, rate[1], rate[2]):
                    return err('Too many requests. Please wait a minute and try again.', 429)
            try:
                return fn(request, *a, **kw)
            except Http404:
                return err('Not found.', 404)
            except PermissionDenied:
                return err('You are not allowed to do that.', 403)

        return inner

    return deco
