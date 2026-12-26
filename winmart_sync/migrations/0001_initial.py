from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):
    initial = True
    dependencies = [('recipes', '0004_activity_share')]
    operations = [
        migrations.CreateModel(name='WinmartSyncRun', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('started_at', models.DateTimeField(default=django.utils.timezone.now)),
            ('completed_at', models.DateTimeField(blank=True, null=True)),
            ('matched', models.PositiveIntegerField(default=0)),
            ('skipped', models.PositiveIntegerField(default=0)),
            ('errors', models.PositiveIntegerField(default=0)),
            ('message', models.TextField(blank=True)),
        ], options={'ordering': ['-started_at']}),
        migrations.CreateModel(name='WinmartPrice', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('search_term', models.CharField(blank=True, help_text='Để trống sẽ tìm bằng tên nguyên liệu; không nhập giá.', max_length=180)),
            ('source_product_id', models.CharField(blank=True, help_text='Mã SKU nguồn; có thể chọn một lần khi kết quả quá giống nhau.', max_length=180)),
            ('product_name', models.CharField(blank=True, max_length=255)),
            ('package_price', models.DecimalField(blank=True, decimal_places=2, max_digits=13, null=True)),
            ('package_quantity', models.DecimalField(blank=True, decimal_places=3, max_digits=12, null=True)),
            ('base_unit', models.CharField(blank=True, choices=[('g', 'g'), ('ml', 'ml'), ('quả', 'quả')], max_length=8)),
            ('unit_price', models.DecimalField(blank=True, decimal_places=6, max_digits=15, null=True)),
            ('observed_on', models.DateField(blank=True, null=True)),
            ('checked_at', models.DateTimeField(blank=True, null=True)),
            ('status', models.CharField(choices=[('pending', 'Chưa ghép sản phẩm'), ('ok', 'Có giá cập nhật'), ('ambiguous', 'Nhiều sản phẩm tương tự'), ('unavailable', 'Không có dữ liệu'), ('stale', 'Giá nguồn quá cũ'), ('error', 'Lỗi kết nối')], default='pending', max_length=20)),
            ('message', models.CharField(blank=True, max_length=350)),
            ('source', models.CharField(default='WinMart qua DuLieu.dev', max_length=60)),
            ('ingredient', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='winmart_price', to='recipes.ingredient')),
        ], options={'ordering': ['ingredient__name']}),
        migrations.CreateModel(name='WinmartPriceHistory', fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('source_product_id', models.CharField(max_length=180)),
            ('product_name', models.CharField(max_length=255)),
            ('package_price', models.DecimalField(decimal_places=2, max_digits=13)),
            ('base_unit', models.CharField(max_length=8)),
            ('unit_price', models.DecimalField(decimal_places=6, max_digits=15)),
            ('observed_on', models.DateField()),
            ('recorded_at', models.DateTimeField(default=django.utils.timezone.now)),
            ('price_link', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='history', to='winmart_sync.winmartprice')),
        ], options={'ordering': ['-observed_on', '-pk']}),
    ]
