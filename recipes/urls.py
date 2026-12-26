from django.urls import path
from . import views
urlpatterns=[path('goi-y/',views.suggestions,name='recipe_suggestions'),path('nhan-dien/',views.recipe_vision,name='recipe_vision'),path('nhan-dien/phan-tich/',views.recipe_vision_analyze,name='recipe_vision_analyze'),path('chia-se/<int:pk>/',views.share_recipe,name='recipe_share'),path('',views.recipe_list,name='recipe_list'),path('<slug:slug>/',views.recipe_detail,name='recipe_detail'),path('yeu-thich/<int:pk>/',views.favorite_toggle,name='favorite_toggle'),path('danh-gia/<int:pk>/',views.review_submit,name='review_submit')]
