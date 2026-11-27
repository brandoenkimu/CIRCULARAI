from functools import wraps
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied


def role_required(*roles):
    """Decorator: user must be signed in and have one of the roles."""

    def deco(fn):
        @wraps(fn)
        def inner(request, *a, **kw):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if request.user.role not in roles:
                raise PermissionDenied
            return fn(request, *a, **kw)

        return inner

    return deco
