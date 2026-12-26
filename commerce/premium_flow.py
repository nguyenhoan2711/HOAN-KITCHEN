"""Premium: bank QR is only an instruction, never a payment confirmation."""
import hashlib
import hmac
import json
import secrets
from datetime import timedelta
from urllib.parse import urlencode, quote
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.urls import reverse
from django.core.mail import send_mail
from django.contrib.auth import get_user_model
from .models import PremiumPayment, PremiumSubscription, FinanceEntry, FamilySeat, OrderPayment, Order
from messaging.models import Notification


def notify(user, title, body, url='', send_email=False, kind='system'):
    notice=Notification.objects.create(recipient=user,title=title,body=body,url=url,kind=kind)
    if send_email:
        if not user.email:
            notice.email_status='no_email'
        elif not getattr(getattr(user,'profile',None),'email_notifications',True):
            notice.email_status='disabled'
        else:
            try:
                count=send_mail(title,body,settings.DEFAULT_FROM_EMAIL,[user.email],fail_silently=False)
                if count and 'console.EmailBackend' not in settings.EMAIL_BACKEND:
                    notice.email_status='sent';notice.email_sent=True
                elif count:notice.email_status='console'
                else:notice.email_status='failed'
            except Exception:notice.email_status='failed'
        notice.save(update_fields=['email_status','email_sent'])
    return notice


def new_payment(subscription):
    order_code='HKP'+timezone.now().strftime('%y%m%d')+secrets.token_hex(6).upper()
    return PremiumPayment.objects.create(subscription=subscription,order_code=order_code,
        amount=subscription.amount_snapshot,expires_at=timezone.now()+timedelta(days=1))


def new_order_payment(order):
    code='HKO'+timezone.now().strftime('%y%m%d')+secrets.token_hex(6).upper()
    return OrderPayment.objects.create(order=order,order_code=code,amount=order.total_amount,
        expires_at=timezone.now()+timedelta(days=1))


def confirm_order_payment(payment, transaction_id):
    """Xác minh thanh toán đơn hàng; gọi sau khi chữ ký webhook đã hợp lệ."""
    from .services import confirm_order
    transaction_id=str(transaction_id).strip()
    if not transaction_id or len(transaction_id)>120:
        raise ValueError('Mã giao dịch không hợp lệ')
    with transaction.atomic():
        p=OrderPayment.objects.select_for_update().select_related('order','order__user').get(pk=payment.pk)
        if p.status=='paid':
            if p.transaction_id==transaction_id:
                return p
            raise ValueError('Đơn hàng đã được thanh toán bằng giao dịch khác')
        if p.status!='pending' or p.expires_at<timezone.now():
            raise ValueError('Yêu cầu thanh toán đơn hàng đã hết hạn')
        if PremiumPayment.objects.filter(transaction_id=transaction_id).exists() or OrderPayment.objects.filter(transaction_id=transaction_id).exclude(pk=p.pk).exists():
            raise ValueError('Mã giao dịch này đã được ghi nhận')
        order=Order.objects.select_for_update().get(pk=p.order_id)
        if order.status in ('cancelled','fulfilled'):
            raise ValueError('Đơn hàng đã hủy hoặc hoàn thành, không thể nhận thanh toán')
        confirm_order(order,'paid',None,transaction_id)
        p.status='paid'
        p.transaction_id=transaction_id
        p.received_at=timezone.now()
        p.save(update_fields=['status','transaction_id','received_at'])
        notify(order.user,'Đã xác nhận thanh toán đơn hàng',
               f'Đơn hàng #{order.pk} đã được thanh toán thành công. Cửa hàng sẽ sớm xử lý đơn của bạn.',
               '/cua-hang/don-hang/',send_email=True)
        staff_users=get_user_model().objects.filter(is_staff=True,is_active=True)
        for staff in staff_users:
            notify(staff,'Đơn hàng đã thanh toán',
                   f'Đơn #{order.pk} của {order.user.username} đã được xác minh thanh toán.',
                   '/quan-tri/thuong-mai/don-hang/',send_email=False)
        return p


def qr_url(payment):
    """VietQR image is displayed only if merchant credentials are configured."""
    if not (settings.PREMIUM_BANK_ID and settings.PREMIUM_BANK_ACCOUNT):return ''
    bank=quote(settings.PREMIUM_BANK_ID,safe='')
    account=quote(settings.PREMIUM_BANK_ACCOUNT,safe='')
    query=urlencode({'amount':int(payment.amount),'addInfo':payment.order_code,'accountName':settings.PREMIUM_BANK_NAME})
    return f'https://img.vietqr.io/image/{bank}-{account}-compact2.png?{query}'


def confirm_verified_payment(payment,transaction_id,*,demo=False):
    """Idempotent and concurrency-safe; only a trusted signed webhook may call real mode."""
    transaction_id=str(transaction_id).strip()
    if not transaction_id or len(transaction_id)>120:raise ValueError('Mã giao dịch không hợp lệ')
    with transaction.atomic():
        p=PremiumPayment.objects.select_for_update().select_related('subscription','subscription__plan').get(pk=payment.pk)
        if p.status in ('paid','demo'):
            if p.transaction_id==transaction_id:return p
            raise ValueError('Yêu cầu đã được thanh toán bằng giao dịch khác')
        if p.status!='pending' or p.expires_at<timezone.now():raise ValueError('Yêu cầu thanh toán đã hết hạn')
        if PremiumPayment.objects.filter(transaction_id=transaction_id).exclude(pk=p.pk).exists():
            raise ValueError('Mã giao dịch này đã được ghi nhận')
        s=PremiumSubscription.objects.select_for_update().get(pk=p.subscription_id)
        if s.status!='pending':raise ValueError('Gói đã được xử lý')
        start=timezone.now()
        previous=PremiumSubscription.objects.filter(user=s.user,status='active',ends_at__gt=start).exclude(pk=s.pk).order_by('-ends_at').first()
        if previous:start=previous.ends_at
        s.status='active';s.starts_at=start;s.ends_at=start+timedelta(days=30)
        s.payment_reference=transaction_id
        s.save(update_fields=['status','starts_at','ends_at','payment_reference'])
        p.status='demo' if demo else 'paid';p.transaction_id=transaction_id;p.received_at=timezone.now()
        p.save(update_fields=['status','transaction_id','received_at'])
        if not demo:
            FinanceEntry.objects.get_or_create(direction='income',reference='HK_PREMIUM_'+p.order_code,
                defaults={'category':'premium','amount':p.amount,'verified':True,
                          'note':'Webhook thanh toán được xác thực: '+transaction_id[:100]})
        notify(s.user,'Premium đã được kích hoạt' if not demo else 'Premium thử nghiệm đã được kích hoạt',
               f'Gói {s.plan.name} có hiệu lực đến {timezone.localtime(s.ends_at):%d/%m/%Y}.',
               reverse('premium'),send_email=not demo)
        return p


def verify_webhook(body,signature):
    secret=settings.PAYMENT_WEBHOOK_SECRET
    if not secret or len(secret)<24:return False
    provided=(signature or '').removeprefix('sha256=').lower()
    if len(provided)!=64:return False
    expected=hmac.new(secret.encode(),body,hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected,provided)


def handle_webhook(body,signature):
    if not verify_webhook(body,signature):raise PermissionError('Chữ ký không hợp lệ')
    try:data=json.loads(body)
    except (TypeError,ValueError):raise ValueError('JSON không hợp lệ')
    if not isinstance(data,dict) or data.get('status')!='paid' or data.get('currency')!='VND':
        raise ValueError('Trạng thái hoặc loại tiền không hợp lệ')
    code=str(data.get('order_code',''));transaction_id=str(data.get('transaction_id',''))
    p=PremiumPayment.objects.filter(order_code=code).first()
    order_payment=None if p else OrderPayment.objects.select_related('order').filter(order_code=code).first()
    target=p or order_payment
    if not target:raise ValueError('Không tìm thấy yêu cầu thanh toán')
    try:amount=int(data.get('amount'))
    except (ValueError,TypeError):raise ValueError('Số tiền không hợp lệ')
    if amount<=0 or amount!=int(target.amount):raise ValueError('Số tiền không khớp')
    if p:
        return confirm_verified_payment(p,transaction_id)
    return confirm_order_payment(order_payment,transaction_id)


def premium_eligible(user):
    from .services import active_premium
    if active_premium(user):return True
    if not getattr(user,'is_authenticated',False):return False
    return FamilySeat.objects.filter(user=user,accepted_at__isnull=False,
             subscription__status='active',subscription__ends_at__gt=timezone.now()).exists()
