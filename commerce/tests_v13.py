import hashlib
import hmac
import json
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import Supplier, Product, Order, OrderPayment, FinanceEntry, WheelPrize, WheelSpin, PremiumPlan, PremiumSubscription
from .premium_flow import handle_webhook


@override_settings(
    PAYMENT_WEBHOOK_SECRET='v13-test-secret-value-longer-than-24-characters',
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    PREMIUM_BANK_ID='970407',
    PREMIUM_BANK_ACCOUNT='000000000000',
    PREMIUM_BANK_NAME='HOAN KITCHEN TEST',
)
class CommerceV13FlowTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            username='v13_customer', email='customer@example.test', password='SafePass124!'
        )
        self.staff = User.objects.create_user(
            username='v13_staff', email='staff@example.test', password='SafePass124!', is_staff=True
        )
        self.supplier = Supplier.objects.create(name='Nhà cung cấp kiểm thử')
        self.product = Product.objects.create(
            name='Gạo thơm kiểm thử', category='ingredient', supplier=self.supplier,
            price=Decimal('25000'), unit='kg', quantity_available=20, is_published=True
        )

    def _signed_body(self, code, amount, transaction_id='BANK-V13-001'):
        body = json.dumps({
            'order_code': code, 'amount': str(amount), 'currency': 'VND',
            'transaction_id': transaction_id, 'status': 'paid',
        }).encode()
        signature = hmac.new(
            b'v13-test-secret-value-longer-than-24-characters', body, hashlib.sha256
        ).hexdigest()
        return body, 'sha256=' + signature

    def _create_order_payment(self):
        order = Order.objects.create(
            user=self.customer, recipient_name='Khách thử', phone='0900000000',
            address='Hà Nội', total_amount=Decimal('50000')
        )
        order.lines.create(
            product=self.product, name_snapshot=self.product.name,
            unit_price=self.product.price, quantity=2
        )
        payment = OrderPayment.objects.create(
            order=order, order_code='HKO-V13-TEST-001', amount=order.total_amount,
            expires_at=timezone.now() + timedelta(days=1)
        )
        return order, payment

    def test_order_checkout_creates_qr_payment_and_redirects(self):
        self.client.force_login(self.customer)
        self.client.post(reverse('shop_cart_add', args=[self.product.pk]), {'quantity': 2})
        response = self.client.post(reverse('shop_checkout'), {
            'recipient_name': 'Khách thử', 'phone': '0900000000',
            'address': 'Hà Nội', 'note': '',
        })
        self.assertEqual(response.status_code, 302)
        self.assertIn('/thanh-toan/', response.url)
        payment = OrderPayment.objects.get(order__user=self.customer)
        self.assertEqual(payment.amount, Decimal('50000'))
        self.assertEqual(payment.status, 'pending')
        self.assertFalse(FinanceEntry.objects.filter(direction='income').exists())

    def test_order_qr_and_payment_status_are_private(self):
        order, payment = self._create_order_payment()
        self.client.force_login(self.customer)
        response = self.client.get(reverse('shop_order_payment', args=[payment.pk]))
        self.assertContains(response, 'img.vietqr.io/image/970407-000000000000')
        self.assertContains(response, payment.order_code)
        self.assertEqual(
            self.client.get(reverse('shop_order_payment_status', args=[payment.pk])).status_code, 200
        )
        stranger = User.objects.create_user('v13_stranger', password='SafePass124!')
        self.client.force_login(stranger)
        self.assertEqual(self.client.get(reverse('shop_order_payment', args=[payment.pk])).status_code, 404)

    def test_signed_order_webhook_confirms_once_and_notifies(self):
        order, payment = self._create_order_payment()
        body, signature = self._signed_body(payment.order_code, payment.amount)
        result = handle_webhook(body, signature)
        self.assertEqual(result.status, 'paid')
        order.refresh_from_db()
        self.assertEqual(order.status, 'paid')
        self.assertEqual(FinanceEntry.objects.filter(reference=f'HK_ORDER_{order.pk}').count(), 1)
        self.assertTrue(
            self.customer.hk_notifications.filter(title='Đã xác nhận thanh toán đơn hàng').exists()
        )
        handle_webhook(body, signature)
        self.assertEqual(FinanceEntry.objects.filter(reference=f'HK_ORDER_{order.pk}').count(), 1)

    def test_wheel_exhausted_prize_disappears_and_notifies_store(self):
        prize = WheelPrize.objects.create(
            name='Tặng một món ăn', description='Đổi tại cửa hàng',
            weight=1, max_awards=1, active=True
        )
        self.client.force_login(self.customer)
        response = self.client.post(reverse('wheel_spin'))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['ok'])
        self.assertEqual(response.json()['remaining_count'], 0)
        self.assertTrue(self.customer.hk_notifications.filter(title__contains='trúng thưởng').exists())
        self.assertTrue(self.staff.hk_notifications.filter(title='Khách hàng vừa trúng thưởng').exists())
        page = self.client.get(reverse('wheel'))
        self.assertEqual(len(page.context['prizes']), 0)
        prize.refresh_from_db()
        self.assertEqual(prize.awarded_count, 1)


    def test_admin_can_delete_unused_wheel_prize(self):
        prize = WheelPrize.objects.create(name='Quà chưa phát', weight=1)
        admin = User.objects.create_superuser('wheel_admin', 'admin@example.test', 'SafePass124!')
        self.client.force_login(admin)
        response = self.client.post(reverse('commerce_admin_delete_prize', args=[prize.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(WheelPrize.objects.filter(pk=prize.pk).exists())

    def test_admin_delete_keeps_prize_history_by_hiding_it(self):
        prize = WheelPrize.objects.create(name='Quà đã phát', weight=1, awarded_count=1)
        WheelSpin.objects.create(user=self.customer, prize=prize)
        admin = User.objects.create_superuser('wheel_admin_history', 'admin2@example.test', 'SafePass124!')
        self.client.force_login(admin)
        response = self.client.post(reverse('commerce_admin_delete_prize', args=[prize.pk]))
        self.assertEqual(response.status_code, 302)
        prize.refresh_from_db()
        self.assertFalse(prize.active)
        self.assertEqual(WheelSpin.objects.filter(prize=prize).count(), 1)

    def test_wheel_prize_api_returns_only_available_active_prizes(self):
        WheelPrize.objects.create(name='Còn quà', weight=1, max_awards=2, awarded_count=1)
        WheelPrize.objects.create(name='Đã phát hết', weight=1, max_awards=1, awarded_count=1)
        WheelPrize.objects.create(name='Đang ẩn', weight=1, active=False)
        self.client.force_login(self.customer)
        response = self.client.get(reverse('wheel_prizes'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual([p['name'] for p in response.json()['prizes']], ['Còn quà'])

    def test_reward_notice_is_classified_separately_from_chat(self):
        from commerce.premium_flow import notify
        reward = notify(self.customer, 'Trúng quà', 'Bạn đã trúng quà', kind='reward')
        message = notify(self.customer, 'Tin nhắn mới', 'Nhân viên vừa trả lời', kind='message')
        self.client.force_login(self.customer)
        response = self.client.get(reverse('hk_notifications'))
        self.assertContains(response, 'Trúng quà')
        self.assertNotContains(response, 'Nhân viên vừa trả lời')
        self.assertEqual(reward.kind, 'reward')
        self.assertEqual(message.kind, 'message')

    def test_pending_premium_can_switch_plan_without_losing_history(self):
        personal = PremiumPlan.objects.get(audience='personal')
        family = PremiumPlan.objects.get(audience='family')
        self.client.force_login(self.customer)
        self.client.post(reverse('premium_register', args=[personal.pk]))
        old = PremiumSubscription.objects.get(user=self.customer)
        old_payment = old.payment
        response = self.client.post(reverse('premium_register', args=[family.pk]))
        self.assertEqual(response.status_code, 302)
        old.refresh_from_db()
        old_payment.refresh_from_db()
        self.assertEqual(old.status, 'rejected')
        self.assertEqual(old_payment.status, 'expired')
        new = PremiumSubscription.objects.filter(user=self.customer).exclude(pk=old.pk).get()
        self.assertEqual(new.plan_id, family.pk)
        self.assertEqual(new.status, 'pending')
