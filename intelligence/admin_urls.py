from django.urls import path
from . import console
urlpatterns = [
 path('',console.dashboard,name='dashboard'),
 path('so-lieu/',console.metrics,name='console_metrics'),
 path('kinh-doanh/',console.business_dashboard,name='console_business_dashboard'),
 path('gia-nguyen-lieu/<int:pk>/san-pham/',console.foodapi_item_detail,name='console_foodapi_item'),
 path('gia-nguyen-lieu/',console.price_center,name='console_prices'),
 path('tuong-tac/', console.engagement, name='console_engagement'),
 path('quan-ly/<str:section>/',console.records,name='console_records'),
 path('quan-ly/<str:section>/them/',console.edit_record,name='console_add'),
 path('quan-ly/<str:section>/<int:pk>/sua/',console.edit_record,name='console_edit'),
 path('quan-ly/<str:section>/<int:pk>/xoa/',console.delete_record,name='console_delete'),
 path('nhan-vien/',console.employees,name='console_employees'),
 path('nhan-vien/them/',console.employee_edit,name='console_employee_add'),
 path('nhan-vien/<int:pk>/sua/',console.employee_edit,name='console_employee_edit'),
 path('nhan-vien/<int:pk>/xoa/',console.employee_delete,name='console_employee_delete'),
 path('tai-khoan/',console.users,name='console_users'),
 path('tai-khoan/them/',console.user_edit,name='console_user_add'),
 path('tai-khoan/<int:pk>/xoa/',console.user_delete,name='console_user_delete'),
 path('tai-khoan/<int:pk>/',console.user_edit,name='console_user_edit'),
]