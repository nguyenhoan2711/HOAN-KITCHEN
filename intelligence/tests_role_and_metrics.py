from datetime import date, datetime, timezone as dt_timezone
from django.test import SimpleTestCase
from django.utils import timezone
from .console import _favorite_date_key


class MetricDateConversionTests(SimpleTestCase):
    def test_missing_date_does_not_break_dashboard(self):
        self.assertIsNone(_favorite_date_key(None))

    def test_date_object(self):
        self.assertEqual(_favorite_date_key(date(2026, 11, 18)), '2026-11-18')

    def test_aware_datetime(self):
        value = datetime(2026, 11, 18, 12, 0, tzinfo=dt_timezone.utc)
        expected = timezone.localtime(value).date().isoformat()
        self.assertEqual(_favorite_date_key(value), expected)

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class NavigationRoleTests(TestCase):
    def test_guest_has_no_role_label(self):
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'hk-role-label')
        self.assertNotContains(response, '>Điều hành</a>')

    def test_member_role_is_visible(self):
        user = get_user_model().objects.create_user(username='member_hk', password='TestPassword123!')
        self.client.force_login(user)
        response = self.client.get(reverse('home'))
        self.assertContains(response, '>Thành viên</span>')
        self.assertNotContains(response, '>Điều hành</a>')

    def test_employee_role_is_visible(self):
        user = get_user_model().objects.create_user(username='staff_hk', password='TestPassword123!', is_staff=True)
        self.client.force_login(user)
        response = self.client.get(reverse('home'))
        self.assertContains(response, '>Nhân viên</span>')
        self.assertContains(response, '>Điều hành</a>')

    def test_admin_role_and_dashboard(self):
        user = get_user_model().objects.create_superuser(username='admin_hk', email='admin@example.test', password='TestPassword123!')
        self.client.force_login(user)
        home = self.client.get(reverse('home'))
        self.assertContains(home, '>Quản trị viên</span>')
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Bảng điều hành')
        metrics = self.client.get(reverse('console_metrics'))
        self.assertEqual(metrics.status_code, 200)
        self.assertEqual(len(metrics.json()['daily']), 7)
