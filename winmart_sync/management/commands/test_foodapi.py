"""Check FoodAPI key/country coverage, without modifying any database data."""
import os
from django.core.management.base import BaseCommand, CommandError
from winmart_sync.foodapi_probe import FoodAPIProbeError, get_latest_food_prices


class Command(BaseCommand):
    help = 'Kiểm tra khóa FoodAPI và giá thị trường VN (chỉ đọc, KHÔNG phải giá riêng WinMart).'

    def add_arguments(self, parser):
        parser.add_argument('--food', default='rice', help='Tên tiếng Anh của thực phẩm, mặc định rice.')
        parser.add_argument('--country', default='VN', help='Mã quốc gia, mặc định VN.')
        parser.add_argument('--limit', type=int, default=3, help='Số kết quả tối đa (1-5).')

    def handle(self, *args, **options):
        try:
            result = get_latest_food_prices(
                key=os.getenv('FOODAPI_API_KEY', ''),
                country=options['country'], food=options['food'], limit=options['limit'],
            )
        except FoodAPIProbeError as exc:
            raise CommandError(str(exc)) from None
        self.stdout.write(self.style.SUCCESS('FoodAPI: kết nối thành công và phản hồi hợp lệ.'))
        self.stdout.write('Nguồn: giá THỊ TRƯỜNG theo quốc gia, KHÔNG phải giá bán tại WinMart.')
        self.stdout.write(f"Truy vấn: {result['food']} / {result['country']} | tháng công bố: {result['published'] or 'không rõ'} | tổng: {result['count']}")
        if not result['rows']:
            self.stdout.write(self.style.WARNING('Không có giá quan sát phù hợp hoặc không có giá VND; chưa thể tính giá nguyên liệu.'))
        for row in result['rows']:
            self.stdout.write(
                f"- {row['item']}: {row['price']} {row['currency']}/{row['unit']} "
                f"| tháng {row['month']} | {row['kind']} | {row['places']} nơi"
            )
        self.stdout.write('Đã thử bằng lệnh chỉ đọc. Không sửa bảng công thức, WinMart hay tài khoản.')
