from django.contrib import admin
from .models import Comment, Follow, Post, Report, SocialProfile

admin.site.register([SocialProfile, Follow])


@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = ('id', 'author', 'official', 'pinned', 'views', 'removed', 'created')
    list_filter = ('official', 'removed', 'pinned')


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'post', 'removed', 'created')


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ('id', 'reporter', 'post', 'comment', 'user', 'reason', 'handled', 'created')
    list_filter = ('handled',)
