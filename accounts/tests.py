from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class LoginByUsernameOrEmailTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.member = User.objects.create_user(
            username='member_hk', email='member@example.test',
            password='StrongPassword123!'
        )
        self.employee = User.objects.create_user(
            username='staff_hk', email='staff@example.test',
            password='StrongPassword123!', is_staff=True
        )
        self.admin = User.objects.create_superuser(
            username='admin_hk', email='admin@example.test',
            password='StrongPassword123!'
        )

    def test_member_can_login_with_username(self):
        response = self.client.post(reverse('login'), {
            'username': 'member_hk', 'password': 'StrongPassword123!'
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(int(self.client.session['_auth_user_id']), self.member.pk)

    def test_member_can_login_with_email(self):
        response = self.client.post(reverse('login'), {
            'username': 'MEMBER@example.test', 'password': 'StrongPassword123!'
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(int(self.client.session['_auth_user_id']), self.member.pk)

    def test_employee_can_login(self):
        response = self.client.post(reverse('login'), {
            'username': 'staff_hk', 'password': 'StrongPassword123!'
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(int(self.client.session['_auth_user_id']), self.employee.pk)

    def test_admin_can_login(self):
        response = self.client.post(reverse('login'), {
            'username': 'admin@example.test', 'password': 'StrongPassword123!'
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(int(self.client.session['_auth_user_id']), self.admin.pk)

    def test_wrong_password_is_rejected(self):
        response = self.client.post(reverse('login'), {
            'username': 'member_hk', 'password': 'WrongPassword123!'
        })
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_inactive_account_is_rejected(self):
        self.member.is_active = False
        self.member.save(update_fields=['is_active'])
        response = self.client.post(reverse('login'), {
            'username': 'member_hk', 'password': 'StrongPassword123!'
        })
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
