from django.urls import path
from . import views

urlpatterns = [
    path('scan/', views.scan_page, name='scan'),
    path('api/scan/', views.scan_api, name='scan-api'),
    path('scan/<int:pk>/feedback/', views.scan_feedback, name='scan-feedback'),
    path('console/models/', views.models_page, name='models'),
    path('console/model-eval/', views.model_eval, name='model-eval'),
    path('console/models/train/', views.train_start, name='train-start'),
    path('console/models/status/', views.train_status, name='train-status'),
    path('console/models/<int:pk>/activate/', views.activate, name='model-activate'),
]
