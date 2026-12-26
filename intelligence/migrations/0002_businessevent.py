from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('intelligence', '0001_initial'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [migrations.CreateModel(
        name='BusinessEvent',
        fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('event_type', models.CharField(max_length=30, choices=[
                ('meal_added','Thêm món vào thực đơn'),
                ('shopping_generated','Thêm nguyên liệu vào danh sách đi chợ')], db_index=True)),
            ('occurred_at', models.DateTimeField(auto_now_add=True, db_index=True)),
            ('user', models.ForeignKey(to=settings.AUTH_USER_MODEL, on_delete=django.db.models.deletion.SET_NULL, null=True, blank=True)),
        ],
        options={'ordering': ['-occurred_at']},
    )]
