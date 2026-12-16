from django.urls import path

from . import views

app_name = 'brew_buddy'

urlpatterns = [
    path('', views.index, name='index'),
    path('ask/', views.ask_api, name='ask'),
]
