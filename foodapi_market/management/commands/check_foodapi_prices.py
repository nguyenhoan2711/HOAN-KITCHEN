"""Read-only verification of FoodAPI market price sync; no external calls."""
from collections import Counter
from django.core.management.base import BaseCommand, CommandError
from django.db import OperationalError, ProgrammingError
from django.utils import timezone
from recipes.models import Ingredient
from foodapi_market.models import MarketPrice, MarketPriceHistory, MarketSyncRun


class Command(BaseCommand):
    help = 'Xem thống kê giá FoodAPI đang lưu, KHÔNG gọi API và KHÔNG sửa cơ sở dữ liệu.'

    def handle(self, *args, **kwargs):
        now = timezone.localdate()
        n = now.year * 12 + now.month - 3
        threshold = f'{(n-1)//12:04d}-{(n-1)%12+1:02d}'
        try:
            counts = Counter(MarketPrice.objects.values_list('status', flat=True))
            total = Ingredient.objects.count()
            fresh = MarketPrice.objects.filter(status='ok', observed_month__gte=threshold).count()
        except (OperationalError, ProgrammingError):
            raise CommandError('Chưa tìm thấy bảng giá FoodAPI. Kiểm tra .env và chạy migrate foodapi_market sau khi sao lưu database.') from None
        self.stdout.write(f'TỔNG NGUYÊN LIỆU: {total}')
        self.stdout.write(f'CÓ GIÁ FOODAPI HỢP LỆ (tối đa 3 tháng): {fresh}/{total}')
        self.stdout.write('TRẠNG THÁI: '+(', '.join(f'{k}={v}' for k,v in sorted(counts.items())) or 'chưa có bản ghi'))
        self.stdout.write(f'LỊCH SỬ GIÁ: {MarketPriceHistory.objects.count()} bản ghi')
        last = MarketSyncRun.objects.order_by('-started_at').first()
        if last:
            stamp = timezone.localtime(last.started_at).strftime('%d/%m/%Y %H:%M')
            self.stdout.write(f'LẦN CHẠY CUỐI: {stamp} | khớp={last.matched}, bỏ qua={last.skipped}, lỗi={last.errors}')
        else:
            self.stdout.write('CHƯA CÓ LẦN ĐỒNG BỘ NÀO')
        self.stdout.write('Nguồn: giá quan sát Việt Nam từ FoodAPI; KHÔNG phải giá bán WinMart.')
