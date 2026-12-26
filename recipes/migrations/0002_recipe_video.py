from django.db import migrations, models
class Migration(migrations.Migration):
 dependencies=[('recipes','0001_initial')]
 operations=[migrations.AddField(model_name='recipe',name='video_url',field=models.URLField(blank=True,help_text='URL nhúng YouTube hoặc video hướng dẫn công khai'))]
