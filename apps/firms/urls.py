from django.urls import path
from . import views as v

urlpatterns = [
    path('firms/', v.firms, name='firms'),
    path('firms/<int:pk>/', v.firm_detail, name='firm'),
    path('firm/setup/', v.firm_setup, name='firm-setup'),
    path('dashboard/manufacturer/', v.dash, name='dash-manufacturer'),
    path('products/', v.products, name='products'),
    path('products/<int:pk>/', v.product_detail, name='product'),
    path('products/<int:pk>/buy/', v.product_buy, name='product-buy'),
    path('firm/products/new/', v.product_edit, name='product-new'),
    path('firm/products/<int:pk>/edit/', v.product_edit, name='product-edit'),
    path('product-orders/', v.product_orders, name='product-orders'),
    path('product-orders/<int:pk>/', v.product_order, name='product-order'),
    path('product-orders/<int:pk>/handover/', v.handover, name='product-handover'),
    path('deliveries/<int:pk>/accept/', v.delivery_accept, name='delivery-accept'),
    path('deliveries/<int:pk>/done/', v.delivery_done, name='delivery-done'),
    path('console/firms/', v.admin_firms, name='admin-firms'),
]
