from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Tạo tài khoản admin/123456 cho môi trường demo cục bộ (chỉ DEBUG=True)."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Chỉ tạo tài khoản demo khi DEBUG=True. Không dùng mật khẩu mặc định trên máy chủ công khai.")
        User = get_user_model()
        user, created = User.objects.get_or_create(username="admin")
        user.is_staff = True
        user.is_superuser = True
        user.is_active = True
        user.set_password("123456")  # Django băm mật khẩu, không lưu plaintext.
        user.save()
        status = "Đã tạo" if created else "Đã cập nhật"
        self.stdout.write(self.style.SUCCESS(f"{status} tài khoản demo: admin / 123456"))
        self.stdout.write("Trang điều hành: /quan-tri/ | Django admin: /django-admin/")
        self.stdout.write(self.style.WARNING("Chỉ dùng khi chạy localhost. Đổi mật khẩu trước khi đưa website lên mạng."))
