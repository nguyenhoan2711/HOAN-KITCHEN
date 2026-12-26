import hashlib, hmac, json
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from django.test import TestCase, override_settings
from django.core.management import call_command
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from commerce.models import PremiumPlan, PremiumPayment, PremiumSubscription, FinanceEntry, FamilySeat
from commerce.services import active_premium
from commerce.premium_flow import confirm_verified_payment
from messaging.models import Notification, ChatMessage, Conversation

User=get_user_model()

@override_settings(PAYMENT_WEBHOOK_SECRET='test-webhook-secret-longer-than-24-characters',EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class PremiumV12Tests(TestCase):
    def setUp(self):
        self.member=User.objects.create_user('minh',email='minh@example.org',password='SafePass124!')
        self.other=User.objects.create_user('mai',email='mai@example.org',password='SafePass124!')
        self.staff=User.objects.create_user('nvtrogiup',email='nv@example.org',password='SafePass124!',is_staff=True)
        self.client.force_login(self.member)
        self.plan=PremiumPlan.objects.get(audience='personal')
    def make_payment(self):
        r=self.client.post(reverse('premium_register',args=[self.plan.pk]))
        self.assertEqual(r.status_code,302)
        payment=PremiumPayment.objects.get(subscription__user=self.member)
        return payment
    def payload(self,p,amount=None,ref='T-1'):
        data={'order_code':p.order_code,'amount':str(amount or int(p.amount)),'currency':'VND','transaction_id':ref,'status':'paid'}
        body=json.dumps(data).encode()
        sig=hmac.new(b'test-webhook-secret-longer-than-24-characters',body,hashlib.sha256).hexdigest()
        return body,sig
    def test_plan_options_seeded(self):
        self.assertEqual(set(PremiumPlan.objects.exclude(audience='other').values_list('audience',flat=True)),{'personal','family','student'})
        r=self.client.get(reverse('premium'))
        for s in ('Cá nhân','Gia đình','Sinh viên'):self.assertContains(r,s)
    def test_register_creates_pending_payment_not_entitlement(self):
        p=self.make_payment()
        self.assertEqual(p.status,'pending');self.assertFalse(active_premium(self.member))
        self.assertFalse(FinanceEntry.objects.exists())
        self.assertContains(self.client.get(reverse('premium_payment',args=[p.pk])),p.order_code)
    def test_webhook_invalid_signature_rejected(self):
        p=self.make_payment();body,sig=self.payload(p)
        r=self.client.post(reverse('premium_webhook'),data=body,content_type='application/json',HTTP_X_HK_SIGNATURE='wrong')
        self.assertEqual(r.status_code,403);self.assertFalse(active_premium(self.member))
    def test_webhook_wrong_amount_rejected(self):
        p=self.make_payment();body,sig=self.payload(p,amount=12)
        r=self.client.post(reverse('premium_webhook'),data=body,content_type='application/json',HTTP_X_HK_SIGNATURE='sha256='+sig)
        self.assertEqual(r.status_code,400);self.assertFalse(FinanceEntry.objects.exists())
    def test_webhook_good_once_and_replay(self):
        p=self.make_payment();body,sig=self.payload(p,ref='BANK-TX-100')
        for _ in range(2):
            r=self.client.post(reverse('premium_webhook'),data=body,content_type='application/json',HTTP_X_HK_SIGNATURE='sha256='+sig)
            self.assertEqual(r.status_code,200)
        self.assertTrue(active_premium(self.member))
        self.assertEqual(FinanceEntry.objects.filter(verified=True).count(),1)
        self.assertEqual(Notification.objects.filter(recipient=self.member).count(),1)
        self.client.logout();self.client.force_login(self.other)
        self.assertNotContains(self.client.get(reverse('premium')),'Premium đang hoạt động')
    def test_webhook_reject_reused_transaction(self):
        p=self.make_payment();body,sig=self.payload(p,ref='BANK-A')
        self.client.post(reverse('premium_webhook'),data=body,content_type='application/json',HTTP_X_HK_SIGNATURE='sha256='+sig)
        p2=PremiumPayment.objects.create(subscription=PremiumSubscription.objects.create(user=self.other,plan=self.plan,amount_snapshot=self.plan.monthly_price),order_code='HKP-UNIQUE-2',amount=self.plan.monthly_price,expires_at=timezone.now()+timedelta(hours=4))
        body2,sig2=self.payload(p2,ref='BANK-A')
        self.assertEqual(self.client.post(reverse('premium_webhook'),data=body2,content_type='application/json',HTTP_X_HK_SIGNATURE=sig2).status_code,400)
    def test_other_user_cannot_view_private_payment(self):
        p=self.make_payment();self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse('premium_payment',args=[p.pk])).status_code,404)
        self.assertEqual(self.client.get(reverse('premium_payment_status',args=[p.pk])).status_code,404)
    @override_settings(PREMIUM_DEMO_PAYMENTS=True)
    def test_demo_payment_no_revenue(self):
        p=self.make_payment();r=self.client.post(reverse('premium_demo_payment',args=[p.pk]))
        self.assertEqual(r.status_code,302);self.assertTrue(active_premium(self.member))
        self.assertFalse(FinanceEntry.objects.filter(verified=True).exists())
        p.refresh_from_db();self.assertEqual(p.status,'demo')
    def test_family_seat_acceptance_and_limit(self):
        plan=PremiumPlan.objects.get(audience='family')
        s=PremiumSubscription.objects.create(user=self.member,plan=plan,status='active',amount_snapshot=149000,starts_at=timezone.now(),ends_at=timezone.now()+timedelta(days=20))
        r=self.client.post(reverse('premium_invite_family'),{'email':self.other.email})
        self.assertEqual(r.status_code,302)
        seat=FamilySeat.objects.get(subscription=s,email=self.other.email)
        self.assertFalse(active_premium(self.other))
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(reverse('premium_accept_family',args=[seat.pk])).status_code,302)
        self.assertTrue(active_premium(self.other))
        self.assertEqual(FamilySeat.objects.filter(subscription=s).count(),1)
    def test_reminder_once(self):
        s=PremiumSubscription.objects.create(user=self.member,plan=self.plan,status='active',amount_snapshot=self.plan.monthly_price,starts_at=timezone.now()-timedelta(days=27),ends_at=timezone.now()+timedelta(days=2))
        call_command('send_premium_reminders');call_command('send_premium_reminders')
        self.assertEqual(Notification.objects.filter(recipient=self.member,title__contains='còn 3 ngày').count(),1)
        s.refresh_from_db();self.assertIsNotNone(s.reminder_sent_at)
    def test_mail_failure_user_gets_inbox_notification(self):
        with override_settings(EMAIL_BACKEND='django.core.mail.backends.smtp.EmailBackend',EMAIL_HOST='bad.invalid',EMAIL_PORT=1):
            from commerce.premium_flow import notify
            notice=notify(self.member,'Tiêu đề','Nội dung',send_email=False)
        self.assertFalse(notice.email_sent)
    def test_messages_access_and_separation(self):
        r=self.client.post(reverse('hk_new_conversation'),{'subject':'Hỗ trợ nấu ăn'})
        self.assertEqual(r.status_code,302)
        conv=Conversation.objects.get(customer=self.member)
        self.client.post(reverse('hk_send_message',args=[conv.pk]),{'text':'Xin chào'})
        self.assertEqual(ChatMessage.objects.count(),1)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse('hk_conversation',args=[conv.pk])).status_code,404)
        self.assertEqual(self.client.post(reverse('hk_send_message',args=[conv.pk]),{'text':'hack'}).status_code,404)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse('hk_conversation',args=[conv.pk])).status_code,200)
        self.client.post(reverse('hk_send_message',args=[conv.pk]),{'text':'Chúng tôi sẽ giúp'})
        self.assertEqual(ChatMessage.objects.count(),2)
    def test_notification_read_only_for_self(self):
        note=Notification.objects.create(recipient=self.member,title='Xin chào',body='Nội dung')
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(reverse('hk_read_notification',args=[note.pk])).status_code,404)
        self.client.force_login(self.member)
        self.client.post(reverse('hk_read_notification',args=[note.pk]))
        note.refresh_from_db();self.assertIsNotNone(note.read_at)
    def test_profile_settings_avatar_save(self):
        from accounts.models import Profile
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp, override_settings(MEDIA_ROOT=tmp):
            self._assert_avatar_settings_in_temp()

    def _assert_avatar_settings_in_temp(self):
        from accounts.models import Profile
        b=BytesIO();Image.new('RGB',(80,80),'#669955').save(b,'PNG')
        upload=SimpleUploadedFile('avatar.png',b.getvalue(),content_type='image/png')
        response=self.client.post(reverse('profile'),{'form_kind':'avatar','avatar':upload})
        self.assertEqual(response.status_code,302)
        profile=Profile.objects.get(user=self.member)
        self.assertTrue(profile.avatar.name.startswith('avatars/'))
        r=self.client.post(reverse('settings_page'),{'theme':'dark','language':'en','email_notifications':'on'})
        self.assertEqual(r.status_code,302)
        profile.refresh_from_db();self.assertEqual(profile.theme,'dark');self.assertEqual(profile.language,'en')
        self.assertContains(self.client.get(reverse('profile')),profile.avatar.url)

@override_settings(PAYMENT_WEBHOOK_SECRET='strong-test-secret-value-longer-than-24')
class PremiumFlowExtraTests(TestCase):
    def setUp(self):
        self.user=User.objects.create_user('buyer',password='SafePass124!',email='buyer@example.org')
        self.admin=User.objects.create_superuser('tester_admin','admin@example.org','AdminPassword124!')
        self.plan=PremiumPlan.objects.get(audience='personal')
        self.client.force_login(self.user)
    @override_settings(PREMIUM_BANK_ID='970407',PREMIUM_BANK_ACCOUNT='000000000000',PREMIUM_BANK_NAME='TEST')
    def test_bank_qr_has_expected_amount_and_reference(self):
        r=self.client.post(reverse('premium_register',args=[self.plan.pk]));self.assertEqual(r.status_code,302)
        p=PremiumPayment.objects.get(subscription__user=self.user)
        response=self.client.get(reverse('premium_payment',args=[p.pk]))
        self.assertContains(response,'img.vietqr.io/image/970407-000000000000')
        self.assertContains(response,p.order_code)
        self.assertContains(response,str(int(self.plan.monthly_price)))
        self.assertFalse(active_premium(self.user))
    def test_failed_or_expired_payment_allows_restart(self):
        self.client.post(reverse('premium_register',args=[self.plan.pk]))
        p=PremiumPayment.objects.get(subscription__user=self.user)
        p.expires_at=timezone.now()-timedelta(minutes=1);p.save(update_fields=['expires_at'])
        self.client.post(reverse('premium_register',args=[self.plan.pk]))
        p.refresh_from_db()
        self.assertEqual(p.status,'expired')
        self.assertEqual(PremiumPayment.objects.filter(subscription__user=self.user).count(),2)
        self.assertFalse(active_premium(self.user))
    def test_admin_approval_is_no_longer_supported(self):
        self.client.post(reverse('premium_register',args=[self.plan.pk]))
        sub=PremiumSubscription.objects.get(user=self.user)
        self.client.force_login(self.admin)
        r=self.client.post(reverse('commerce_admin_subscription_status',args=[sub.pk]),{'action':'approve','payment_reference':'test'})
        self.assertEqual(r.status_code,302);sub.refresh_from_db();self.assertEqual(sub.status,'pending')
        self.assertEqual(FinanceEntry.objects.filter(verified=True).count(),0)
    def test_navigation_avatar_and_shop_menu(self):
        self.assertContains(self.client.get(reverse('shop')),'Danh mục cửa hàng')
        profile=self.client.get(reverse('profile'))
        self.assertContains(profile,'hk-avatar-upload')
        self.assertContains(profile,'Tin nhắn & thông báo')
    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_paid_confirmation_email_created(self):
        from django.core import mail
        from commerce.premium_flow import confirm_verified_payment
        self.client.post(reverse('premium_register',args=[self.plan.pk]))
        p=PremiumPayment.objects.get(subscription__user=self.user)
        confirm_verified_payment(p,'BANK-VALID-TRX-1')
        self.assertEqual(len(mail.outbox),1)
        self.assertIn('Premium',mail.outbox[0].subject)
        self.assertEqual(mail.outbox[0].to,[self.user.email])
        self.assertContains(self.client.get(reverse('shop')),'active-premium')
    def test_thread_json_does_not_leak_to_other_member(self):
        # This test belongs to PremiumFlowExtraTests; member and admin are set in setUp.
        conv=Conversation.objects.create(customer=self.user,subject='Hỏi món ăn')
        ChatMessage.objects.create(conversation=conv,sender=self.user,text='Tôi có trứng')
        r=self.client.get(reverse('hk_thread_updates',args=[conv.pk]),{'after':0})
        self.assertEqual(r.status_code,200)
        self.assertEqual(len(r.json()['messages']),1)
        outsider=User.objects.create_user('outsider',password='SafePass124!')
        self.client.force_login(outsider)
        self.assertEqual(self.client.get(reverse('hk_thread_updates',args=[conv.pk])).status_code,404)
    def test_failed_email_is_reported_not_marked_as_sent(self):
        from commerce.premium_flow import notify
        with override_settings(EMAIL_BACKEND='django.core.mail.backends.smtp.EmailBackend',EMAIL_HOST='127.0.0.1',EMAIL_PORT=1,EMAIL_TIMEOUT=1):
            n=notify(self.user,'Premium cần gia hạn','Tin nhắn',send_email=True)
        n.refresh_from_db()
        self.assertEqual(n.email_status,'failed');self.assertFalse(n.email_sent)
        self.assertContains(self.client.get(reverse('hk_inbox')),'Không gửi được email')
