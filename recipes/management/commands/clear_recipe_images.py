from django.core.management.base import BaseCommand
from django.db import transaction
from recipes.models import Recipe


class Command(BaseCommand):
    help = "Xem trước hoặc gỡ ảnh đang gắn với công thức; giữ nguyên công thức và nội dung nấu."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Xác nhận gỡ ảnh khỏi các công thức.")

    def handle(self, *args, **options):
        qs = Recipe.objects.exclude(image="").exclude(image__isnull=True) | Recipe.objects.exclude(image_file="")
        qs = qs.distinct().order_by("pk")
        rows = list(qs.only("pk", "title", "image", "image_file"))
        self.stdout.write(f"Tìm thấy {len(rows)} công thức đang có ảnh URL hoặc ảnh tải lên.")
        for recipe in rows[:100]:
            self.stdout.write(f"ID {recipe.pk} | {recipe.title} | {'Ảnh tải lên' if recipe.image_file else 'Ảnh URL'}")
        if len(rows) > 100:
            self.stdout.write(f"... còn {len(rows) - 100} bản ghi không in ra.")
        if not options["apply"]:
            self.stdout.write(self.style.WARNING(
                "CHỈ XEM TRƯỚC — chưa gỡ ảnh. Chạy lại với --apply để xác nhận."
            ))
            return
        stored_names = [r.image_file.name for r in rows if r.image_file]
        with transaction.atomic():
            Recipe.objects.filter(pk__in=[r.pk for r in rows]).update(image="", image_file="")
        deleted_files = 0
        for name in set(stored_names):
            # Chỉ xóa file vật lý nếu không còn công thức nào khác tham chiếu tới.
            if not Recipe.objects.filter(image_file=name).exists():
                try:
                    from django.core.files.storage import default_storage
                    if default_storage.exists(name):
                        default_storage.delete(name)
                        deleted_files += 1
                except Exception as exc:
                    self.stderr.write(f"Không xóa được file {name}: {exc}")
        self.stdout.write(self.style.SUCCESS(
            f"Đã gỡ ảnh khỏi {len(rows)} công thức; xóa an toàn {deleted_files} file vật lý không còn được tham chiếu."
        ))
