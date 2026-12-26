from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Kiểm tra trạng thái tài khoản đăng nhập, không hiển thị mật khẩu."

    def handle(self, *args, **options):
        User = get_user_model()
        users = User.objects.all().order_by("username")
        self.stdout.write(f"Tổng số tài khoản: {users.count()}")
        for user in users:
            if user.is_superuser:
                role = "Quản trị viên"
            elif user.is_staff:
                role = "Nhân viên"
            else:
                role = "Thành viên"
            status = "Đang hoạt động" if user.is_active else "ĐANG BỊ KHÓA"
            password = "Có mật khẩu đã băm" if user.has_usable_password() else "Không có mật khẩu hợp lệ"
            self.stdout.write(
                f"- {user.username} | {user.email or '(chưa có email)'} | "
                f"{role} | {status} | {password}"
            )
