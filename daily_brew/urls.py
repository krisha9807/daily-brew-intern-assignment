from django.contrib import admin
from django.urls import include, path

from order_tracking import views as order_tracking_views

from . import views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', views.home, name='home'),
    path('brew-buddy/', include('brew_buddy.urls')),
    path('order-tracking/', include('order_tracking.urls')),
    path('customer-support/', order_tracking_views.customer_support, name='customer_support'),
    path(
        'customer-support/tickets/create/',
        order_tracking_views.create_ticket,
        name='create_ticket',
    ),
    path(
        'customer-support/tickets/<str:ticket_id>/status/',
        order_tracking_views.update_ticket_status,
        name='update_ticket_status',
    ),
    path('knowledge-base/', views.knowledge_base_view, name='knowledge_base'),
    path('analytics/', views.analytics_view, name='analytics'),
    path('products/', views.products_view, name='products'),
    path('settings/', views.settings_view, name='settings'),
]
