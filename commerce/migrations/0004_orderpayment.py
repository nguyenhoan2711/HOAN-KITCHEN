# Generated for HOAN KITCHEN V12 order QR checkout.
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('commerce', '0003_default_premium_plans'),
    ]

    operations = [
        migrations.CreateModel(
            name='OrderPayment',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('order_code', models.CharField(db_index=True, max_length=42, unique=True)),
                ('amount', models.DecimalField(decimal_places=0, max_digits=14)),
                ('status', models.CharField(choices=[('pending', 'Chờ giao dịch'), ('paid', 'Đã xác minh'), ('expired', 'Hết hạn')], db_index=True, default='pending', max_length=12)),
                ('transaction_id', models.CharField(blank=True, max_length=128, null=True, unique=True)),
                ('received_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('expires_at', models.DateTimeField()),
                ('order', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name='payment', to='commerce.order')),
            ],
        ),
    ]
