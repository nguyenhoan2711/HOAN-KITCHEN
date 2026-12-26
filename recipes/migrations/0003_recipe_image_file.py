from django.db import migrations, models
import django.core.validators

class Migration(migrations.Migration):
    dependencies = [('recipes', '0002_recipe_video')]
    operations = [migrations.AddField(model_name='recipe', name='media_credit', field=models.CharField(blank=True, max_length=255, help_text='Nguồn ảnh/video hoặc tác giả; chỉ dùng tư liệu có quyền sử dụng')), migrations.AddField(model_name='recipe', name='image_file', field=models.ImageField(blank=True, null=True, upload_to='recipe_photos/%Y/%m/', validators=[django.core.validators.FileExtensionValidator(['jpg', 'jpeg', 'png', 'webp'])], help_text='Tải ảnh món ăn do bạn sở hữu hoặc được phép sử dụng (tối đa 5 MB)'))]
