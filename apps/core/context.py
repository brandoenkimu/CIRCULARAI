from datetime import timedelta
from django.core.cache import cache
from django.utils import timezone
from .models import Notification, SurveyResponse


def _sus_due(user):
    """True for customers who joined 3+ days ago and have not filled the usability survey yet (cached 1 hour)."""
    if not user.is_authenticated or user.is_staff_member:
        return False
    if user.date_joined > timezone.now() - timedelta(days=3):
        return False
    key = f'sus-due-{user.pk}'
    due = cache.get(key)
    if due is None:
        due = not SurveyResponse.objects.filter(kind='sus', user=user).exists()
        cache.set(key, due, 3600)
    return due


def globals(request):
    u = request.user
    lang = request.COOKIES.get('lang', 'en')
    lang = lang if lang in ('en', 'sw') else 'en'
    return {
        'LANG': lang,
        'sus_due': _sus_due(u),
        'unread_notes': (
            Notification.objects.filter(user=u, read=False).count() if u.is_authenticated else 0
        ),
    }
