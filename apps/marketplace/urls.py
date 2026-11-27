from django.urls import path
from . import views

urlpatterns = [
    path('marketplace/', views.browse, name='marketplace'),
    path('marketplace/<int:pk>/', views.detail, name='listing'),
    path('listings/new/', views.create, name='listing-new'),
    path('listings/mine/', views.mine, name='my-listings'),
    path('listings/<int:pk>/cancel/', views.cancel, name='listing-cancel'),
    path('listings/<int:pk>/buy/', views.buy, name='buy'),
    path('orders/', views.orders, name='orders'),
    path('orders/<int:pk>/', views.order_detail, name='order-detail'),
]
