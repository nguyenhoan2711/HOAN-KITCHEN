from django.urls import path
from . import views

urlpatterns = [
    path('nhan-dien/phan-tich/', views.vision_analyze, name='vision_analyze'),
    path('dau-bep/', views.chef, name='chef'),
    path('hoi/', views.ask, name='ask'),
    path('xoa-lich-su/', views.clear_history, name='chef_clear'),
    path('nhan-dien/', views.vision, name='vision'),
]
