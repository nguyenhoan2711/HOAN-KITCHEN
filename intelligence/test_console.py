from django.test import TestCase
from django.contrib.auth.models import User
from django.urls import reverse
from recipes.models import Category, Recipe, Favorite

class AdminConsoleTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('root_test', 'root@example.com', 'StrongTestPass987!')
        self.member = User.objects.create_user('member_test', password='StrongTestPass987!')

    def test_guest_cannot_open_console(self):
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 302)

    def test_member_cannot_open_dashboard(self):
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 302)

    def test_admin_gets_real_favorite_metrics(self):
        category = Category.objects.create(name='Món thử', slug='mon-thu')
        recipe = Recipe.objects.create(title='Món mẫu',slug='mon-mau',summary='Nội dung',category=category)
        Favorite.objects.create(user=self.member,recipe=recipe)
        self.client.force_login(self.admin)
        result = self.client.get(reverse('console_metrics'), {'period':'week'})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()['favorites'],1)

    def test_staff_cannot_manage_employees(self):
        staff = User.objects.create_user('editor_test',password='StrongTestPass987!',is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(reverse('console_employees')).status_code,302)

    def test_superuser_cannot_disable_self(self):
        self.client.force_login(self.admin)
        self.client.post(reverse('console_user_edit',args=[self.admin.pk]),{'is_active':'0'})
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_admin_can_add_member_account(self):
        self.client.force_login(self.admin)
        response=self.client.post(reverse('console_user_add'),{
            'username':'fresh_member','first_name':'An','last_name':'Bình',
            'email':'fresh@example.com','is_active':'on','role':'member',
            'password':'StrongNewPass789!'
        })
        self.assertEqual(response.status_code,302)
        created=User.objects.get(username='fresh_member')
        self.assertTrue(created.check_password('StrongNewPass789!'))
        self.assertFalse(created.is_staff)

    def test_admin_can_assign_staff_content_role(self):
        self.client.force_login(self.admin)
        response=self.client.post(reverse('console_user_edit',args=[self.member.pk]),{
            'username':self.member.username,'first_name':'','last_name':'',
            'email':'member@example.com','is_active':'on','role':'content','password':''
        })
        self.assertEqual(response.status_code,302)
        self.member.refresh_from_db()
        self.assertTrue(self.member.is_staff)
        self.assertTrue(self.member.has_perm('recipes.add_recipe'))
        self.assertFalse(self.member.is_superuser)

    def test_soft_delete_member_preserves_user_record(self):
        self.client.force_login(self.admin)
        response=self.client.post(reverse('console_user_delete',args=[self.member.pk]))
        self.assertEqual(response.status_code,302)
        self.member.refresh_from_db()
        self.assertFalse(self.member.is_active)

    def test_member_cannot_delete_accounts(self):
        self.client.force_login(self.member)
        self.assertEqual(self.client.post(reverse('console_user_delete',args=[self.admin.pk])).status_code,302)
