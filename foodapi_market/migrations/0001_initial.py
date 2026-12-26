from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):
    initial = True
    dependencies = [('recipes', '0004_activity_share')]
    operations = [
        migrations.CreateModel(name='MarketSyncRun', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('started_at', models.DateTimeField(default=django.utils.timezone.now)),
            ('finished_at', models.DateTimeField(blank=True, null=True)),
            ('checked', models.PositiveIntegerField(default=0)),
            ('matched', models.PositiveIntegerField(default=0)),
            ('skipped', models.PositiveIntegerField(default=0)),
            ('errors', models.PositiveIntegerField(default=0)),
            ('report', models.TextField(blank=True)),
        ], options={'ordering': ['-started_at'], 'verbose_name': 'Lần đồng bộ FoodAPI', 'verbose_name_plural': 'Các lần đồng bộ FoodAPI'}),
        migrations.CreateModel(name='MarketPrice', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('status', models.CharField(choices=[('pending', 'Chưa kiểm tra'), ('ok', 'Có giá tham khảo'), ('unmatched', 'Không tìm được hàng phù hợp'), ('no_unit', 'Thiếu quy cách tính giá'), ('stale', 'Giá đã cũ'), ('error', 'Nguồn gặp lỗi')], default='pending', max_length=15)),
            ('item_name', models.CharField(blank=True, max_length=255)),
            ('unit_price', models.DecimalField(blank=True, decimal_places=6, max_digits=15, null=True)),
            ('base_unit', models.CharField(blank=True, max_length=8)),
            ('observed_month', models.CharField(blank=True, max_length=7)),
            ('sample_count', models.PositiveIntegerField(default=0)),
            ('checked_at', models.DateTimeField(blank=True, null=True)),
            ('details', models.CharField(blank=True, max_length=350)),
            ('source', models.CharField(default='FoodAPI - Giá thị trường VN', max_length=50)),
            ('ingredient', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='market_price', to='recipes.ingredient')),
        ], options={'ordering': ['ingredient__name'], 'verbose_name': 'Giá thị trường nguyên liệu', 'verbose_name_plural': 'Giá thị trường nguyên liệu'}),
        migrations.CreateModel(name='MarketPriceHistory', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('observed_month', models.CharField(max_length=7)),
            ('base_unit', models.CharField(max_length=8)),
            ('unit_price', models.DecimalField(decimal_places=6, max_digits=15)),
            ('sample_count', models.PositiveIntegerField(default=1)),
            ('representative_item', models.CharField(blank=True, max_length=255)),
            ('recorded_at', models.DateTimeField(default=django.utils.timezone.now)),
            ('price', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='history', to='foodapi_market.marketprice')),
        ], options={'ordering': ['-observed_month', '-recorded_at'], 'verbose_name': 'Lịch sử giá thị trường', 'verbose_name_plural': 'Lịch sử giá thị trường'}),
        migrations.AddConstraint(model_name='marketpricehistory', constraint=models.UniqueConstraint(fields=('price', 'observed_month', 'base_unit', 'unit_price'), name='foodapi_month_unit_price_uniq')),
    ]
