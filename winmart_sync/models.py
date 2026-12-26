from django.db import models
from django.utils import timezone
from recipes.models import Ingredient


class WinmartPrice(models.Model):
    """Snapshot mới nhất, 1 nguyên liệu / 1 sản phẩm WinMart được xác nhận."""
    STATUS = [
        ('pending', 'Chưa ghép sản phẩm'),
        ('ok', 'Có giá cập nhật'),
        ('ambiguous', 'Nhiều sản phẩm tương tự'),
        ('unavailable', 'Không có dữ liệu'),
        ('stale', 'Giá nguồn quá cũ'),
        ('error', 'Lỗi kết nối'),
    ]
    UNITS = [('g', 'g'), ('ml', 'ml'), ('quả', 'quả')]
    ingredient = models.OneToOneField(Ingredient, on_delete=models.CASCADE, related_name='winmart_price')
    search_term = models.CharField(max_length=180, blank=True, help_text='Để trống sẽ tìm bằng tên nguyên liệu; không nhập giá.')
    source_product_id = models.CharField(max_length=180, blank=True, help_text='Mã SKU nguồn; có thể chọn một lần khi kết quả quá giống nhau.')
    product_name = models.CharField(max_length=255, blank=True)
    # Current retail price of a pack, not price per kg.
    package_price = models.DecimalField(max_digits=13, decimal_places=2, null=True, blank=True)
    package_quantity = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    base_unit = models.CharField(max_length=8, choices=UNITS, blank=True)
    unit_price = models.DecimalField(max_digits=15, decimal_places=6, null=True, blank=True)
    observed_on = models.DateField(null=True, blank=True)
    checked_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS, default='pending')
    message = models.CharField(max_length=350, blank=True)
    source = models.CharField(max_length=60, default='WinMart qua DuLieu.dev')
    class Meta:
        ordering = ['ingredient__name']

    def __str__(self):
        return f'{self.ingredient.name}: {self.get_status_display()}'


class WinmartPriceHistory(models.Model):
    price_link = models.ForeignKey(WinmartPrice, on_delete=models.CASCADE, related_name='history')
    source_product_id = models.CharField(max_length=180)
    product_name = models.CharField(max_length=255)
    package_price = models.DecimalField(max_digits=13, decimal_places=2)
    base_unit = models.CharField(max_length=8)
    unit_price = models.DecimalField(max_digits=15, decimal_places=6)
    observed_on = models.DateField()
    recorded_at = models.DateTimeField(default=timezone.now)
    class Meta:
        ordering = ['-observed_on', '-pk']


class WinmartSyncRun(models.Model):
    started_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True, blank=True)
    matched = models.PositiveIntegerField(default=0)
    skipped = models.PositiveIntegerField(default=0)
    errors = models.PositiveIntegerField(default=0)
    message = models.TextField(blank=True)
    class Meta:
        ordering = ['-started_at']
