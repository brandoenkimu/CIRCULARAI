from django.urls import path
from . import views

urlpatterns = [
    path('payments/pay/<int:order_id>/', views.pay, name='pay'),
    path('payments/pay-product/<int:order_id>/', views.pay_product, name='pay-product'),
    path('payments/wait/<int:pk>/', views.wait, name='payment-wait'),
    path('payments/status/<int:pk>/', views.status, name='payment-status'),
    path('payments/mpesa/callback/<str:secret>/', views.callback, name='mpesa-callback'),
    path('payments/mpesa/b2c/result/<str:secret>/', views.b2c_result, name='b2c-result'),
    path('payments/mpesa/b2c/timeout/<str:secret>/', views.b2c_timeout, name='b2c-timeout'),
    path('wallet/', views.wallet, name='wallet'),
    path('payments/receipt/<int:pk>/', views.receipt, name='receipt'),
    path('console/reports/', views.reports, name='admin-reports'),
    path('console/payments/', views.console, name='admin-payments'),
]
