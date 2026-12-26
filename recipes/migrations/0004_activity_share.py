from django.db import migrations, models
class Migration(migrations.Migration):
    dependencies=[('recipes','0003_recipe_image_file')]
    operations=[migrations.AlterField(model_name='activity',name='kind',field=models.CharField(max_length=10, choices=[('view','Xem'),('search','Tìm kiếm'),('save','Lưu'),('share','Chia sẻ')]))]
