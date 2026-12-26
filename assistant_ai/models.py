from django.conf import settings
from django.db import models
class ChatMessage(models.Model):
 user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
 role=models.CharField(max_length=10)
 content=models.TextField()
 created_at=models.DateTimeField(auto_now_add=True)
