"""Kiểm thử hồi quy các lỗi người dùng gặp tại trang quản trị V8."""
from datetime import date
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from planner.models import MealPlan
from recipes.models import Category, Recipe


class HoanKitchenV8RepairTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser('admin_check', 'admin@example.test', 'SecureAdminPass987!')
        cls.member = User.objects.create_user('customer_check', password='SecureMemberPass987!')
        cls.category = Category.objects.create(name='Cơm', slug='com')
        cls.recipe = Recipe.objects.create(
            title='Cơm chiên mẫu', slug='com-chien-mau', summary='Dùng để kiểm tra',
            category=cls.category, image='https://example.org/food.jpg',
            video_url='https://www.youtube.com/watch?v=dQw4w9WgXcQ', published=True,
        )

    def setUp(self):
        self.client.force_login(self.admin)

    def test_employee_create_display_edit_and_soft_delete(self):
        create_url = reverse('console_employee_add')
        data = {
            'username': 'editor_check', 'first_name':'Mai', 'last_name':'Nguyễn',
            'email':'editor@example.test', 'role':'content','is_active':'on',
            'password':'StrongEmployeePass987!'
        }
        self.assertEqual(self.client.post(create_url,data).status_code,302)
        employee = User.objects.get(username='editor_check')
        self.assertTrue(employee.is_staff)
        self.assertTrue(employee.check_password('StrongEmployeePass987!'))
        response = self.client.get(reverse('console_employees'))
        self.assertContains(response,'editor_check')
        self.assertContains(response, reverse('console_employee_edit',args=[employee.pk]))
        update = dict(data, first_name='Lan', email='lan@example.test', password='', role='moderator')
        self.assertEqual(self.client.post(reverse('console_employee_edit',args=[employee.pk]),update).status_code,302)
        employee.refresh_from_db()
        self.assertEqual(employee.first_name,'Lan')
        self.assertTrue(employee.check_password('StrongEmployeePass987!'))
        self.assertEqual(self.client.post(reverse('console_employee_delete',args=[employee.pk])).status_code,302)
        employee.refresh_from_db()
        self.assertFalse(employee.is_active)
        self.assertFalse(employee.is_staff)

    def test_short_password_shows_vietnamese_validation(self):
        response = self.client.post(reverse('console_employee_add'), {
            'username':'short_check','first_name':'','last_name':'',
            'email':'short@example.test','role':'viewer','is_active':'on', 'password':'1234567',
        })
        self.assertEqual(response.status_code,200)
        self.assertContains(response,'ít nhất 8 ký tự')
        self.assertFalse(User.objects.filter(username='short_check').exists())

    def test_meal_plan_date_renders_without_hours(self):
        MealPlan.objects.create(user=self.member,recipe=self.recipe,date=date(2026,11,18),meal='lunch',servings=2)
        response=self.client.get(reverse('console_records',args=['thuc-don']))
        self.assertEqual(response.status_code,200)
        self.assertContains(response,'18/11/2026')

    def test_catalog_photo_and_video_embed(self):
        response=self.client.get(reverse('recipe_list'))
        self.assertEqual(response.status_code,200)
        self.assertContains(response,'https://example.org/food.jpg')
        detail=self.client.get(reverse('recipe_detail',args=[self.recipe.slug]))
        self.assertEqual(detail.status_code,200)
        self.assertContains(detail,'https://example.org/food.jpg')
        # URL video YouTube cũ được giữ trong DB nhưng giao diện mới chỉ phát tệp video tải lên.
        self.assertNotContains(detail,'youtube-nocookie.com/embed/')
