from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('foodapi_market', '0001_initial')]
    operations = [migrations.AddField(
        model_name='marketprice', name='source_item_id',
        field=models.CharField(max_length=100, blank=True,
            help_text='ID sản phẩm FoodAPI để mở dữ liệu nguồn; không chứa khóa API'),
    )]
