from django.urls import re_path
from . import consumers

websocket_urlpatterns = [
    re_path(r'^ws/chat/(?P<cid>\d+)/$', consumers.ChatConsumer.as_asgi()),
    re_path(r'^ws/me/$', consumers.UserConsumer.as_asgi()),
]
