"""Social tab: profiles, photo posts, likes, comments, follows, blocks and reports.

Kept in its own app. Nothing in accounts, chat or marketplace is changed: a profile is an extra row linked
to the user, and "official" posts are written by staff under one CircularAI page.
"""

from django.conf import settings
from django.db import models

U = settings.AUTH_USER_MODEL


class SocialProfile(models.Model):
    user = models.OneToOneField(U, on_delete=models.CASCADE, related_name='social')
    avatar = models.ImageField(upload_to='avatars/', blank=True)
    bio = models.CharField(max_length=160, blank=True)
    hidden = models.BooleanField(default=False)  # member chose to hide the profile from others
    created = models.DateTimeField(auto_now_add=True)


class Post(models.Model):
    author = models.ForeignKey(U, on_delete=models.CASCADE, related_name='social_posts')
    caption = models.CharField(max_length=500, blank=True)
    official = models.BooleanField(default=False)  # written by staff, shown as CircularAI
    pinned = models.BooleanField(default=False)  # official only
    cta_label = models.CharField(max_length=30, blank=True)  # official only: button text
    cta_url = models.CharField(max_length=200, blank=True)  # official only: a path on this site
    views = models.PositiveIntegerField(default=0)
    removed = models.BooleanField(default=False)  # hidden by the owner or by support
    # official posts by staff other than admins wait here until an admin approves them
    status = models.CharField(max_length=10, default='published',
                              choices=[('published', 'Published'), ('pending', 'Waiting for approval'), ('rejected', 'Rejected')])
    created = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created']


class PostPhoto(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='photos')
    image = models.ImageField(upload_to='posts/')
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['position', 'pk']


class Like(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='likes')
    user = models.ForeignKey(U, on_delete=models.CASCADE, related_name='social_likes')

    class Meta:
        unique_together = ('post', 'user')


class Comment(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='comments')
    user = models.ForeignKey(U, on_delete=models.CASCADE, related_name='social_comments')
    body = models.CharField(max_length=300)
    # one level of replies, like Facebook: a reply to a reply is attached to the same top comment
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.CASCADE, related_name='replies')
    reply_to = models.ForeignKey(U, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    removed = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created']


class Follow(models.Model):
    follower = models.ForeignKey(U, on_delete=models.CASCADE, related_name='following_set')
    following = models.ForeignKey(U, on_delete=models.CASCADE, related_name='follower_set')
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('follower', 'following')


class CommentLike(models.Model):
    comment = models.ForeignKey(Comment, on_delete=models.CASCADE, related_name='likes')
    user = models.ForeignKey(U, on_delete=models.CASCADE, related_name='comment_likes')
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('comment', 'user')


class OfficialFollow(models.Model):
    """A member who follows the official CircularAI page (the page is not a user, so it has its own table)."""
    user = models.OneToOneField(U, on_delete=models.CASCADE, related_name='follows_official')
    created = models.DateTimeField(auto_now_add=True)


class Block(models.Model):
    blocker = models.ForeignKey(U, on_delete=models.CASCADE, related_name='blocks_made')
    blocked = models.ForeignKey(U, on_delete=models.CASCADE, related_name='blocks_received')

    class Meta:
        unique_together = ('blocker', 'blocked')


class Report(models.Model):
    reporter = models.ForeignKey(U, on_delete=models.CASCADE, related_name='social_reports')
    post = models.ForeignKey(Post, null=True, blank=True, on_delete=models.CASCADE)
    comment = models.ForeignKey(Comment, null=True, blank=True, on_delete=models.CASCADE)
    user = models.ForeignKey(
        U, null=True, blank=True, on_delete=models.CASCADE, related_name='social_reported'
    )
    reason = models.CharField(max_length=200)
    handled = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created']


class OfficialPage(models.Model):
    """The single CircularAI page: its picture and description, edited by admins."""
    avatar = models.ImageField(upload_to='avatars/', blank=True)
    bio = models.CharField(max_length=300, blank=True)
    updated = models.DateTimeField(auto_now=True)
