from django.db import models
from django.conf import settings
from django.utils import timezone

class Conversation(models.Model):
    customer=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='support_conversations')
    subject=models.CharField(max_length=160,default='Hỗ trợ HOAN KITCHEN')
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    def __str__(self):return self.subject

class ChatMessage(models.Model):
    conversation=models.ForeignKey(Conversation,on_delete=models.CASCADE,related_name='messages')
    sender=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='hk_sent_messages')
    text=models.TextField(max_length=3000)
    created_at=models.DateTimeField(auto_now_add=True)
    def __str__(self):return self.text[:45]

class Notification(models.Model):
    recipient=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='hk_notifications')
    title=models.CharField(max_length=180)
    body=models.TextField(max_length=2000)
    url=models.CharField(max_length=240,blank=True)
    read_at=models.DateTimeField(null=True,blank=True)
    email_sent=models.BooleanField(default=False)
    KIND_CHOICES=[
        ('system','Hệ thống'),
        ('event','Sự kiện'),
        ('reward','Phần thưởng'),
        ('message','Tin nhắn'),
    ]
    kind=models.CharField(max_length=12,choices=KIND_CHOICES,default='system',db_index=True)
    EMAIL_STATES=[('in_app','Trong website'),('sent','Đã gửi email'),('console','Chỉ ghi Terminal'),('failed','Gửi email thất bại'),('disabled','Đã tắt email'),('no_email','Chưa có email') ]
    email_status=models.CharField(max_length=12,choices=EMAIL_STATES,default='in_app')
    created_at=models.DateTimeField(auto_now_add=True)
    def __str__(self):return self.title
