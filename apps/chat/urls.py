from django.urls import path
from . import views

urlpatterns = [
    path('chat/', views.inbox, name='chat'),
    path('chat/<int:cid>/', views.inbox, name='chat-room'),
    path('chat/start/<int:uid>/', views.start, name='chat-start'),
    path('chat/<int:cid>/send/', views.send, name='chat-send'),
    path('chat/<int:cid>/poll/', views.poll, name='chat-poll'),
    path('chat/<int:cid>/typing/', views.typing, name='chat-typing'),
    path('chat/message/<int:pk>/delete/', views.delete_message, name='chat-delete'),
    path('chat/message/<int:pk>/react/', views.react, name='chat-react'),
    path('tickets/', views.tickets, name='tickets'),
    path('tickets/<int:pk>/status/', views.ticket_status, name='ticket-status'),
]
