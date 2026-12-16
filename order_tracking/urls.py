from django.urls import path

from . import views

app_name = 'order_tracking'

urlpatterns = [
    path('', views.index, name='index'),
    path('api/search/', views.search_api, name='search_api'),
    path('api/dashboard/', views.dashboard_api, name='dashboard_api'),
    path('api/suggest-reply/', views.suggest_reply_api, name='suggest_reply_api'),
]
