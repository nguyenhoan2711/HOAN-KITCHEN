from django.core.management.base import BaseCommand, CommandError
from foodapi_market.services import FoodAPIError, sync_market


class Command(BaseCommand):
    help = 'Tự động lấy giá thực phẩm Việt Nam qua FoodAPI (không phải giá WinMart).'

    def add_arguments(self, parser):
        parser.add_argument('--limit', type=int, default=None,
                            help='Giới hạn số nguyên liệu để thử, ví dụ --limit 5.')
        parser.add_argument('--ingredient', type=str, default=None,
                            help='Chỉ kiểm tra tên nguyên liệu, ví dụ --ingredient "Cá lóc".')
        parser.add_argument('--deep-search', action='store_true',
                            help='Tìm sâu tối đa 4 trang kết quả; chỉ dùng kèm --ingredient.')
        parser.add_argument('--dry-run', action='store_true',
                            help='Chỉ xem kết quả; không ghi bất kỳ dòng nào vào database.')

    def handle(self, *args, **options):
        try:
            stats = sync_market(limit=options['limit'], ingredient_query=options['ingredient'], deep_search=options['deep_search'], dry_run=options['dry_run'], stdout=self.stdout)
        except FoodAPIError as exc:
            raise CommandError(str(exc)) from None
        self.stdout.write(self.style.SUCCESS(
            f"{'CHỈ THỬ' if options['dry_run'] else 'ĐÃ ĐỒNG BỘ'}: "
            f"{stats['checked']} kiểm tra, {stats['matched']} có giá, "
            f"{stats['skipped']} không khớp, {stats['errors']} lỗi."
        ))
        self.stdout.write('Nguồn: FoodAPI - giá THỊ TRƯỜNG VN, KHÔNG phải giá riêng WinMart.')
