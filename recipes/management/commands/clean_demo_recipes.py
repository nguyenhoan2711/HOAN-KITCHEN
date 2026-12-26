from django.core.management.base import BaseCommand
from django.db.models import Q
from recipes.models import Recipe, Category


def demo_queryset():
    # Chỉ nhận diện các bản ghi do hai lệnh tạo dữ liệu thử nghiệm sinh ra.
    return Recipe.objects.filter(
        Q(slug__startswith="v8-demo-")
        | Q(slug__startswith="bien-the-")
        | Q(summary__startswith="Biến thể công thức minh họa")
        | Q(category__name__icontains="thử nghiệm")
    ).distinct()


class Command(BaseCommand):
    help = "Xem trước hoặc xóa các công thức demo được sinh tự động; không đụng công thức thật."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Xác nhận xóa các công thức demo đã liệt kê.")

    def handle(self, *args, **options):
        qs = demo_queryset().select_related("category").order_by("pk")
        total = qs.count()
        self.stdout.write(f"Tìm thấy {total} công thức có dấu hiệu dữ liệu thử nghiệm.")
        for recipe in qs[:100]:
            self.stdout.write(f"ID {recipe.pk} | {recipe.title} | {recipe.slug} | {recipe.category.name}")
        if total > 100:
            self.stdout.write(f"... còn {total - 100} bản ghi không in ra.")
        if not options["apply"]:
            self.stdout.write(self.style.WARNING(
                "CHỈ XEM TRƯỚC — chưa xóa dữ liệu. Sao lưu MySQL và kiểm tra danh sách trước khi chạy --apply."
            ))
            return
        deleted, details = qs.delete()
        empty_test_categories = Category.objects.filter(name__icontains="thử nghiệm", recipes__isnull=True)
        removed_categories = empty_test_categories.count()
        empty_test_categories.delete()
        self.stdout.write(self.style.SUCCESS(
            f"Đã xóa {deleted} đối tượng liên quan tới công thức thử nghiệm; "
            f"đã dọn {removed_categories} danh mục thử nghiệm rỗng."
        ))
