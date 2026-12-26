from django.conf import settings
from django.db import models

class AuditLog(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    action = models.CharField(max_length=160)
    occurred_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.actor} • {self.action}"


class BusinessEvent(models.Model):
    """Ghi sự kiện mới từ khi nâng cấp; không tự gán ngày cho dữ liệu lịch sử."""
    TYPES = [('meal_added', 'Thêm món vào thực đơn'),
             ('shopping_generated', 'Thêm nguyên liệu vào danh sách đi chợ')]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    event_type = models.CharField(max_length=30, choices=TYPES, db_index=True)
    occurred_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-occurred_at']

    def __str__(self):
        return f'{self.get_event_type_display()} · {self.occurred_at:%d/%m/%Y}'
