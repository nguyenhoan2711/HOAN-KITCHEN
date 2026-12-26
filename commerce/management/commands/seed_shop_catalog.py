
from django.core.management.base import BaseCommand
from django.db import transaction
from commerce.models import Product, Supplier


CATALOG = [
    # NGUYÊN LIỆU
    ("ingredient", "Gạo ST25", 25000, "kg", 50),
    ("ingredient", "Dầu ăn", 45000, "chai 1 lít", 30),
    ("ingredient", "Nước mắm", 35000, "chai 500ml", 30),
    ("ingredient", "Nước tương", 18000, "chai", 30),
    ("ingredient", "Muối i-ốt", 8000, "gói 500g", 40),
    ("ingredient", "Đường cát", 22000, "kg", 30),
    ("ingredient", "Tiêu đen xay", 18000, "hũ 100g", 25),
    ("ingredient", "Tỏi khô", 35000, "kg", 20),
    ("ingredient", "Hành khô", 30000, "kg", 20),
    ("ingredient", "Hạt nêm", 32000, "gói 400g", 30),
    ("ingredient", "Bột ngọt", 25000, "gói 400g", 30),
    ("ingredient", "Ớt bột", 15000, "hũ 100g", 20),

    # THỰC PHẨM
    ("food", "Thịt heo ba chỉ", 145000, "kg", 20),
    ("food", "Thịt bò", 250000, "kg", 15),
    ("food", "Thịt gà ta", 130000, "kg", 20),
    ("food", "Cá basa", 65000, "kg", 20),
    ("food", "Tôm tươi", 160000, "kg", 15),
    ("food", "Trứng gà", 35000, "vỉ 10 quả", 30),
    ("food", "Đậu phụ", 5000, "bìa", 40),
    ("food", "Cà chua", 25000, "kg", 20),
    ("food", "Rau cải xanh", 18000, "kg", 20),
    ("food", "Khoai tây", 25000, "kg", 20),
    ("food", "Cà rốt", 22000, "kg", 20),
    ("food", "Hành lá", 30000, "kg", 15),

    # ĐỒ GIA DỤNG
    ("appliance", "Nồi inox 3 đáy", 350000, "cái", 15),
    ("appliance", "Chảo chống dính", 220000, "cái", 15),
    ("appliance", "Nồi cơm điện", 650000, "cái", 10),
    ("appliance", "Dao làm bếp", 120000, "cái", 20),
    ("appliance", "Thớt nhựa", 65000, "cái", 20),
    ("appliance", "Kéo nhà bếp", 45000, "cái", 20),
    ("appliance", "Muôi inox", 35000, "cái", 20),
    ("appliance", "Vá canh inox", 40000, "cái", 20),
    ("appliance", "Rổ nhựa", 30000, "cái", 20),
    ("appliance", "Rá inox", 55000, "cái", 15),
    ("appliance", "Cân điện tử nhà bếp", 150000, "cái", 10),
    ("appliance", "Hộp đựng thực phẩm", 60000, "bộ", 20),
]


class Command(BaseCommand):
    help = "Thêm danh mục sản phẩm mẫu cho HOAN KITCHEN"

    @transaction.atomic
    def handle(self, *args, **options):
        supplier, _ = Supplier.objects.get_or_create(
            name="HOAN KITCHEN - Nguồn hàng mẫu"
        )

        created = 0
        skipped = 0

        for category, name, price, unit, stock in CATALOG:
            exists = Product.objects.filter(
                name=name, category=category
            ).exists()

            if exists:
                skipped += 1
                continue

            Product.objects.create(
                name=name,
                category=category,
                description=f"{name} - Sản phẩm tham khảo tại HOAN KITCHEN.",
                supplier=supplier,
                price=price,
                unit=unit,
                quantity_available=stock,
                is_published=True,
            )
            created += 1

        self.stdout.write(self.style.SUCCESS(
            f"Hoàn tất! Đã thêm {created} sản phẩm, "
            f"bỏ qua {skipped} sản phẩm đã tồn tại."
        ))
