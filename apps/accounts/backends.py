from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from .models import normalise_phone


class EmailOrPhoneBackend(ModelBackend):
    """Authenticate with an email address or a Kenyan phone number."""

    def authenticate(self, request, username=None, password=None, **kw):
        U = get_user_model()
        ident = (username or kw.get('email') or '').strip()
        if not ident or not password:
            return None
        user = (
            U.objects.filter(email__iexact=ident).first()
            if '@' in ident
            else (
                U.objects.filter(phone=normalise_phone(ident)).first()
                if normalise_phone(ident)
                else None
            )
        )
        if user is None:
            U().set_password(password)  # equalise timing so unknown accounts are not detectable
            return None
        return user if user.check_password(password) and self.user_can_authenticate(user) else None
