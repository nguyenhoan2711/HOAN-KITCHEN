from django.urls import path
from . import views

urlpatterns = [
    # URL cũ giữ lại, chuyển sang trang thông báo để không làm hỏng liên kết cũ.
    path('', views.inbox, name='hk_inbox'),
    path('tin-nhan/', views.messages_inbox, name='hk_messages'),
    path('thong-bao/', views.notifications_inbox, name='hk_notifications'),
    path('tao/', views.create_conversation, name='hk_new_conversation'),
    path('hoi-thoai/<int:pk>/', views.conversation, name='hk_conversation'),
    path('hoi-thoai/<int:pk>/gui/', views.send_message, name='hk_send_message'),
    path('thong-bao/<int:pk>/da-doc/', views.mark_notification, name='hk_read_notification'),
    path('thong-bao/gui/', views.admin_announcement, name='hk_admin_announcement'),
    path('thong-bao/so-moi/', views.unread_notification_count, name='hk_unread_count'),
    path('hoi-thoai/<int:pk>/tin-moi/', views.thread_updates, name='hk_thread_updates'),
]
