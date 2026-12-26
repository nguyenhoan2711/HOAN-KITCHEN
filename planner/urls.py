from django.urls import path
from . import views
urlpatterns=[path('tu-dong/',views.auto_plan,name='auto_plan'),path('',views.index,name='planner'),path('tim-mon/',views.recipe_choices,name='planner_recipe_choices'),path('xoa/<int:pk>/',views.delete_plan,name='delete_plan'),path('them/',views.add_plan,name='add_plan'),path('mua-sam/<int:pk>/',views.toggle_item,name='toggle_item'),path('them-mua-sam/',views.add_shopping,name='add_shopping')]
