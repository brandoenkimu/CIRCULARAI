from django.apps import AppConfig


class Cfg(AppConfig):
    name = 'apps.core'

    def ready(self):
        from django.db.models.signals import post_save

        post_save.connect(_new_member, sender='accounts.User', dispatch_uid='ca-new-member')
        post_save.connect(_new_report, sender='social.Report', dispatch_uid='ca-new-report')


def _new_member(sender, instance, created, **kw):
    """Admins see every new member in their inbox (in-app, no SMS), at most one alert a minute."""
    if not created or instance.is_demo or instance.role in (
        'support', 'developer', 'maintenance', 'analyst', 'hr', 'admin'
    ):
        return
    from django.db import transaction
    from .audit import notify_admins

    transaction.on_commit(
        lambda: notify_admins(
            'New member', f'{instance.name} joined as {instance.get_role_display()}', '/console/users/', once='signup'
        )
    )


def _new_report(sender, instance, created, **kw):
    if not created:
        return
    from django.db import transaction
    from .audit import notify_admins

    what = 'post' if instance.post_id else 'comment' if instance.comment_id else 'account'
    transaction.on_commit(
        lambda: notify_admins(
            'Community report', f'A {what} was reported: {instance.reason[:80]}', '/django-admin/social/report/', once='report'
        )
    )
