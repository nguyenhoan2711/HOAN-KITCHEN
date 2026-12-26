from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from recipes.models import Category, Recipe


class RecipeAdminSerialNumberTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser(
            username='stt_admin', email='stt-admin@example.test',
            password='StrongPassword123!'
        )
        category = Category.objects.create(name='Món thử', slug='mon-thu')
        cls.recipes = [
            Recipe.objects.create(
                title=f'Món thử {i}', slug=f'mon-thu-{i}',
                summary='Mô tả món thử', category=category,
                region='Miền Bắc', minutes=20, published=True
            )
            for i in range(1, 22)
        ]

    def setUp(self):
        self.client.force_login(self.admin)

    def test_stt_continues_across_pages(self):
        first = self.client.get(reverse('console_records', args=['cong-thuc']))
        second = self.client.get(reverse('console_records', args=['cong-thuc']), {'page': 2})
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertContains(first, '<th>STT</th>', html=True)
        self.assertContains(first, '<strong>1</strong>', html=True)
        self.assertContains(first, '<strong>20</strong>', html=True)
        self.assertContains(second, '<strong>21</strong>', html=True)

    def test_stt_is_not_database_primary_key(self):
        self.recipes[1].delete()
        response = self.client.get(reverse('console_records', args=['cong-thuc']))
        self.assertContains(response, '<strong>1</strong>', html=True)
        self.assertContains(response, '<strong>2</strong>', html=True)
        # STT is recalculated from 1 after deletion, while edit/delete URLs
        # continue using the unchanged database primary key.
        self.assertContains(response, '<strong>3</strong>', html=True)
        self.assertContains(response, 'href="/quan-tri/quan-ly/cong-thuc/3/sua/"')
