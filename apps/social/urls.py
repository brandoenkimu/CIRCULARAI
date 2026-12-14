from django.urls import path
from . import views as v

urlpatterns = [
    path('social/', v.home, name='social'),
    path('social/feed/', v.feed_json, name='social-feed'),
    path('social/circularai/', v.official, name='social-official'),
    path('social/search/', v.search, name='social-search'),
    path('social/me/', v.me, name='social-me'),
    path('social/u/<int:uid>/', v.profile, name='social-profile'),
    path('social/post/<int:pk>/', v.post_page, name='social-post'),
    path('social/new/', v.new_post, name='social-new'),
    path('social/post/<int:pk>/delete/', v.delete_post, name='social-delete'),
    path('social/post/<int:pk>/like/', v.like, name='social-like'),
    path('social/post/<int:pk>/comment/', v.comment, name='social-comment'),
    path('social/comment/<int:pk>/like/', v.like_comment, name='social-comment-like'),
    path('social/comment/<int:pk>/delete/', v.delete_comment, name='social-comment-delete'),
    path('social/u/<int:uid>/follow/', v.follow, name='social-follow'),
    path('social/u/<int:uid>/block/', v.block, name='social-block'),
    path('social/report/', v.report, name='social-report'),
    path('social/post/<int:pk>/review/', v.review, name='social-review'),
    path('social/circularai/follow/', v.follow_official, name='social-official-follow'),
    path('social/official/settings/', v.official_settings, name='social-official-settings'),
    path('social/settings/', v.settings_update, name='social-settings'),
]
