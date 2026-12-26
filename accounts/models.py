from django.conf import settings
from django.db import models
class Profile(models.Model):
 GROUPS=[('young','Học sinh, sinh viên'),('working','Người đi làm'),('middle','Trung niên'),('senior','Cao tuổi'),('sport','Thể thao / gym'),('vegetarian','Ăn chay'),('other','Khác')]
 user=models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='profile')
 group=models.CharField(max_length=20,choices=GROUPS,default='other')
 region=models.CharField(max_length=60,blank=True)
 preferences=models.CharField(max_length=250,blank=True,help_text='Sở thích, phân cách dấu phẩy')
 avoid_ingredients=models.CharField(max_length=250,blank=True,help_text='Dị ứng/nguyên liệu cần tránh, phân cách dấu phẩy')
 budget=models.PositiveIntegerField(default=100000)
 max_minutes=models.PositiveIntegerField(default=45)
 avatar=models.ImageField('Ảnh đại diện',upload_to='avatars/%Y/%m/',blank=True)
 cover=models.ImageField('Ảnh bìa',upload_to='covers/%Y/%m/',blank=True)
 theme=models.CharField('Giao diện',max_length=8,choices=[('light','Sáng'),('dark','Tối')],default='light')
 language=models.CharField('Ngôn ngữ',max_length=5,choices=[('vi','Tiếng Việt'),('en','English (thanh điều hướng)')],default='vi')
 email_notifications=models.BooleanField('Nhận thông báo qua email',default=True)
 def __str__(self):return self.user.username
