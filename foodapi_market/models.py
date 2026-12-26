from django.db import models
from django.utils import timezone
from recipes.models import Ingredient


class MarketPrice(models.Model):
    """Snapshot tự động độc lập với mọi giá WinMart và bảng công thức cũ."""
    STATUSES = [
        ('pending', 'Chưa kiểm tra'),
        ('ok', 'Có giá tham khảo'),
        ('unmatched', 'Không tìm được hàng phù hợp'),
        ('no_unit', 'Thiếu quy cách tính giá'),
        ('stale', 'Giá đã cũ'),
        ('error', 'Nguồn gặp lỗi'),
    ]
    ingredient = models.OneToOneField(Ingredient, on_delete=models.CASCADE, related_name='market_price')
    status = models.CharField(max_length=15, choices=STATUSES, default='pending')
    item_name = models.CharField(max_length=255, blank=True)
    source_item_id = models.CharField(max_length=100, blank=True, help_text="ID sản phẩm FoodAPI để mở dữ liệu nguồn; không chứa khóa API")
    unit_price = models.DecimalField(max_digits=15, decimal_places=6, null=True, blank=True)
    base_unit = models.CharField(max_length=8, blank=True)
    observed_month = models.CharField(max_length=7, blank=True)
    sample_count = models.PositiveIntegerField(default=0)
    checked_at = models.DateTimeField(null=True, blank=True)
    details = models.CharField(max_length=350, blank=True)
    source = models.CharField(max_length=50, default='FoodAPI - Giá thị trường VN')

    class Meta:
        ordering = ['ingredient__name']
        verbose_name = 'Giá thị trường nguyên liệu'
        verbose_name_plural = 'Giá thị trường nguyên liệu'

    def __str__(self):
        return f'{self.ingredient.name} · {self.get_status_display()}'


class MarketPriceHistory(models.Model):
    price = models.ForeignKey(MarketPrice, on_delete=models.CASCADE, related_name='history')
    observed_month = models.CharField(max_length=7)
    base_unit = models.CharField(max_length=8)
    unit_price = models.DecimalField(max_digits=15, decimal_places=6)
    sample_count = models.PositiveIntegerField(default=1)
    representative_item = models.CharField(max_length=255, blank=True)
    recorded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-observed_month', '-recorded_at']
        constraints = [models.UniqueConstraint(
            fields=['price', 'observed_month', 'base_unit', 'unit_price'],
            name='foodapi_month_unit_price_uniq',
        )]
        verbose_name = 'Lịch sử giá thị trường'
        verbose_name_plural = 'Lịch sử giá thị trường'


class MarketSyncRun(models.Model):
    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)
    checked = models.PositiveIntegerField(default=0)
    matched = models.PositiveIntegerField(default=0)
    skipped = models.PositiveIntegerField(default=0)
    errors = models.PositiveIntegerField(default=0)
    report = models.TextField(blank=True)

    class Meta:
        ordering = ['-started_at']
        verbose_name = 'Lần đồng bộ FoodAPI'
        verbose_name_plural = 'Các lần đồng bộ FoodAPI'
