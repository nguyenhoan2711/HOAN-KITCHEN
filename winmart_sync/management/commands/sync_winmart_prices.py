from django.core.management.base import BaseCommand, CommandError
from winmart_sync.services import PriceProviderError, sync_prices


class Command(BaseCommand):
    help = 'Đồng bộ giá WinMart từ DuLieu.dev Pro API, không ghi đè dữ liệu công thức.'

    def add_arguments(self, parser):
        parser.add_argument('--limit', type=int, default=0, help='Chỉ chạy thử N nguyên liệu đầu tiên.')
        parser.add_argument('--allow-stale', action='store_true', help='Chỉ dành cho thử nghiệm; cho phép ghi nguồn cũ.')

    def handle(self, *args, **options):
        try:
            result = sync_prices(limit=max(0, options['limit']) or None,
                                 allow_stale=options['allow_stale'], stdout=self.stdout)
        except PriceProviderError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(
            f"Đã cập nhật {result['matched']}; cần xác minh {result['skipped']}; lỗi {result['errors']}."))
