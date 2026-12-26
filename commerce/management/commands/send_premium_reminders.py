from datetime import timedelta
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from commerce.models import PremiumSubscription
from commerce.premium_flow import notify

class Command(BaseCommand):
    help='Nhắc gia hạn Premium trước 3 ngày, mỗi gói đúng một lần'
    def handle(self,*args,**kwargs):
        now=timezone.now();upcoming=now+timedelta(days=3)
        ids=list(PremiumSubscription.objects.filter(status='active',ends_at__gt=now,
                     ends_at__lte=upcoming,reminder_sent_at__isnull=True).values_list('id',flat=True))
        count=0
        for pk in ids:
            with transaction.atomic():
                s=PremiumSubscription.objects.select_for_update().select_related('user','plan').get(pk=pk)
                if s.reminder_sent_at or not(now<s.ends_at<=upcoming):continue
                s.reminder_sent_at=now;s.save(update_fields=['reminder_sent_at'])
                notify(s.user,'Premium còn 3 ngày — bạn có muốn gia hạn?',
                       f'Gói {s.plan.name} hết hạn ngày {timezone.localtime(s.ends_at):%d/%m/%Y %H:%M}. '+
                       'Bạn có thể vào HOAN KITCHEN → Premium → chọn gói để gia hạn.',
                       '/cua-hang/premium/',send_email=True)
                count+=1
        from commerce.models import PremiumPayment
        expired=PremiumPayment.objects.filter(status='pending',expires_at__lt=now).select_related('subscription__user')
        expired_count=0
        for payment in expired:
            with transaction.atomic():
                p=PremiumPayment.objects.select_for_update().select_related('subscription__user').get(pk=payment.pk)
                if p.status!='pending':continue
                p.status='expired';p.save(update_fields=['status'])
                sub=p.subscription
                if sub.status=='pending':
                    sub.status='rejected';sub.save(update_fields=['status'])
                    notify(sub.user,'Yêu cầu thanh toán Premium đã hết hạn',
                           'Không ghi nhận được thanh toán đã xác minh trong thời hạn. Bạn có thể đăng ký lại.',
                           '/cua-hang/premium/',send_email=True)
                expired_count+=1
        self.stdout.write(self.style.SUCCESS(f'Đã tạo {count} nhắc gia hạn và xử lý {expired_count} yêu cầu hết hạn. Email cần cấu hình SMTP thực.'))
