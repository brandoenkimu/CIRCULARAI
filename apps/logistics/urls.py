from django.urls import path
from . import views

urlpatterns = [
    path('pickups/', views.pickups, name='pickups'),
    path('pickups/request/<int:listing_id>/', views.request_pickup, name='pickup-request'),
    path('pickups/<int:pk>/accept/', views.accept, name='pickup-accept'),
    path('pickups/<int:pk>/advance/', views.advance, name='pickup-advance'),
    path('pickups/<int:pk>/track/', views.track, name='pickup-track'),
    path('pickups/<int:pk>/where/', views.where, name='pickup-where'),
    path('routes/', views.routes, name='routes'),
    path('collector/settings/', views.collector_settings, name='collector-settings'),
    path('console/dispatch/', views.admin_dispatch, name='admin-dispatch'),
]
