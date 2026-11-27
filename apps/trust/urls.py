from django.urls import path
from . import views as v

urlpatterns = [
    path('review/<str:kind>/<int:ref>/', v.review, name='review'),
    path('dispute/<str:kind>/<int:ref>/', v.dispute, name='dispute'),
    path('console/disputes/', v.admin_disputes, name='admin-disputes'),
]
