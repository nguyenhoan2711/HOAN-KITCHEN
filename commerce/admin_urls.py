from django.urls import path
from . import views
urlpatterns=[
    path('',views.admin_business,name='commerce_admin_dashboard'),
    path('don-hang/',views.admin_orders,name='commerce_admin_orders'),
    path('don-hang/<int:pk>/trang-thai/',views.admin_order_status,name='commerce_admin_order_status'),
    path('dang-ky-premium/',views.admin_subscriptions,name='commerce_admin_subscriptions'),
    path('dang-ky-premium/<int:pk>/xac-nhan/',views.admin_subscription_status,name='commerce_admin_subscription_status'),
    path('affiliate/',views.admin_partner_clicks,name='commerce_admin_affiliate'),
    path('<str:section>/',views.admin_list,name='commerce_admin_list'),
    path('<str:section>/them/',views.admin_edit,name='commerce_admin_add'),
    path('<str:section>/<int:pk>/sua/',views.admin_edit,name='commerce_admin_edit'),
    path('phan-thuong/<int:pk>/xoa/',views.admin_delete_wheel_prize,name='commerce_admin_delete_prize'),
]
