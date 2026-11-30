from django.conf import settings
from django.db import models


class Conversation(models.Model):
    """A one-to-one conversation. user_a.pk < user_b.pk always, so each pair has exactly one."""

    user_a = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='+')
    user_b = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='+')
    context = models.CharField(
        max_length=120, blank=True
    )  # why they may talk: "Pickup #3", "Order #2", "Support"
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('user_a', 'user_b')
        ordering = ['-updated']

    def other(self, u):
        return self.user_b if u.pk == self.user_a_id else self.user_a

    def has(self, u):
        return u.pk in (self.user_a_id, self.user_b_id)


class Message(models.Model):
    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name='messages'
    )
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='+')
    body = models.TextField(max_length=2000)
    created = models.DateTimeField(auto_now_add=True)
    read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)  # when the recipient opened the chat
    delivered = models.BooleanField(default=False)  # the recipient's app has fetched it
    reply_to = models.ForeignKey(
        'self', null=True, blank=True, on_delete=models.SET_NULL, related_name='replies'
    )
    deleted = models.BooleanField(default=False)  # soft delete: the row stays, the text is cleared
    reactions = models.JSONField(default=dict, blank=True)  # {"👍": [user_id, ...]}

    class Meta:
        ordering = ['created']


class Ticket(models.Model):
    STATUS = [('open', 'Open'), ('pending', 'Pending'), ('solved', 'Solved')]
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='tickets'
    )
    agent = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='assigned_tickets',
    )
    subject = models.CharField(max_length=120)
    status = models.CharField(max_length=8, choices=STATUS, default='open')
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created']