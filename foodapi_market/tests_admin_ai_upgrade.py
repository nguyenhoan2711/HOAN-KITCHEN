"""Tests for admin market tabs and offline Vietnamese recipe assistant.
Only use isolated SQLite test database, never touch local MySQL.
"""
from decimal import Decimal
from io import StringIO
from django.core.management import call_command
from foodapi_market.services import FoodAPIError
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from recipes.models import Ingredient, Recipe, RecipeIngredient, Category, Step
from foodapi_market.models import MarketPrice, MarketPriceHistory, MarketSyncRun
from winmart_sync.models import WinmartPrice
from assistant_ai.services import answer
from foodapi_market.services import sync_market


def row(name, price=25000, unit='Gói'):
    return {'item': {'name': name, 'unit': unit}, 'price': {'local': price, 'currency': 'VND'},
            'place': {'country': 'VN'}, 'kind': 'observed', 'month': timezone.localdate().strftime('%Y-%m')}


class PriceConsoleTests(TestCase):
    def setUp(self):
        self.member = User.objects.create_user('member_price', password='test-Demo!123')
        self.staff = User.objects.create_user('staff_price', password='test-Demo!123', is_staff=True)
        self.fish = Ingredient.objects.create(name='Cá')
        self.tomato = Ingredient.objects.create(name='Cà chua')
        MarketPrice.objects.create(ingredient=self.fish, status='ok', item_name='Cá tươi 500g',
                                   unit_price=Decimal('60'), base_unit='g', observed_month=timezone.localdate().strftime('%Y-%m'))
        MarketPrice.objects.create(ingredient=self.tomato, status='unmatched', details='Không có quy cách đủ rõ')
        WinmartPrice.objects.create(ingredient=self.fish, status='pending')

    def test_only_staff_can_view_admin(self):
        self.assertEqual(self.client.get('/quan-tri/gia-nguyen-lieu/').status_code, 302)
        self.client.force_login(self.member)
        self.assertNotEqual(self.client.get('/quan-tri/gia-nguyen-lieu/').status_code, 200)
        self.client.force_login(self.staff)
        response = self.client.get('/quan-tri/gia-nguyen-lieu/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Giá thị trường Việt Nam')
        self.assertNotContains(response, 'Giá WinMart')
        self.assertContains(response, 'Giá thị trường Việt Nam')
        self.assertContains(response, 'Không có quy cách đủ rõ')
        self.assertContains(response, 'Cá tươi 500g')

    def test_source_filter_and_history(self):
        MarketPriceHistory.objects.create(price=MarketPrice.objects.get(ingredient=self.fish),
            observed_month=timezone.localdate().strftime('%Y-%m'), base_unit='g',
            unit_price=Decimal('60'), representative_item='Cá tươi 500g')
        self.client.force_login(self.staff)
        response = self.client.get('/quan-tri/gia-nguyen-lieu/?source=winmart')
        self.assertNotContains(response, 'Giá WinMart')
        self.assertEqual(response.context['price_count'], 2)
        response = self.client.get('/quan-tri/gia-nguyen-lieu/?source=vn&status=unmatched')
        self.assertEqual(response.context['price_count'],1)
        self.assertContains(response,'Cà chua')
        response = self.client.get('/quan-tri/gia-nguyen-lieu/' + str(MarketPrice.objects.get(ingredient=self.fish).pk) + '/san-pham/')
        self.assertContains(response, 'Chi tiết sản phẩm tại FoodAPI')
        self.assertContains(response, 'Cá tươi 500g')

    def test_read_only_verification_command(self):
        before = MarketPrice.objects.count()
        output = StringIO()
        call_command('check_foodapi_prices', stdout=output)
        self.assertIn('GIÁ FOODAPI', output.getvalue())
        self.assertEqual(before, MarketPrice.objects.count())

    def test_deep_search_requires_one_ingredient(self):
        with self.assertRaises(FoodAPIError):
            sync_market(key='FAKE', deep_search=True, dry_run=True)

    def test_targeted_sync_does_not_touch_other_ingredient(self):
        def fake_fetcher(**kwargs):
            return [row('Cá tươi 500g')]
        result = sync_market(key='FAKE', ingredient_query='cá', dry_run=True, fetcher=fake_fetcher)
        self.assertEqual(result['checked'],1)
        self.assertEqual(MarketPrice.objects.count(),2)
        result = sync_market(key='FAKE', ingredient_query='cá', fetcher=fake_fetcher)
        self.assertEqual(result['checked'],1)
        self.assertEqual(MarketPrice.objects.get(ingredient=self.tomato).status,'unmatched')


class ChefNaturalLanguageTests(TestCase):
    def setUp(self):
        category = Category.objects.create(name='Món thử', slug='mon-thu')
        self.fish = Ingredient.objects.create(name='Cá')
        self.tomato = Ingredient.objects.create(name='Cà chua')
        self.egg = Ingredient.objects.create(name='Trứng')
        a = Recipe.objects.create(title='Cá sốt cà chua', slug='ca-sot-ca-chua', summary='thử', category=category, minutes=25, budget=50000, servings=2)
        b = Recipe.objects.create(title='Trứng sốt cà chua', slug='trung-sot-ca-chua', summary='thử', category=category, minutes=10, budget=22000, servings=2)
        c = Recipe.objects.create(title='Canh bí đao', slug='canh-bi-dao', summary='thử', category=category, minutes=12, budget=15000, servings=2)
        RecipeIngredient.objects.create(recipe=a, ingredient=self.fish, amount=200, unit='g')
        RecipeIngredient.objects.create(recipe=a, ingredient=self.tomato, amount=100, unit='g')
        RecipeIngredient.objects.create(recipe=b, ingredient=self.egg, amount=2, unit='quả')
        RecipeIngredient.objects.create(recipe=b, ingredient=self.tomato, amount=100, unit='g')
        Step.objects.create(recipe=a, number=1, instruction='Ướp cá sau đó sốt với cà chua')

    def test_fish_natural_question(self):
        reply = answer('Tôi có cá thì nấu món gì?')
        self.assertEqual(reply['sources'][0]['title'], 'Cá sốt cà chua')
        self.assertNotIn('Canh bí đao', reply['answer'])

    def test_egg_and_tomato(self):
        reply = answer('Tôi có trứng và cà chua, nên nấu gì?')
        self.assertEqual(reply['sources'][0]['title'], 'Trứng sốt cà chua')

    def test_accent_sensitive(self):
        reply = answer('Tôi có cá')
        self.assertEqual([s['title'] for s in reply['sources']], ['Cá sốt cà chua'])
        reply = answer('Tôi có cà chua')
        self.assertTrue(reply['sources'])

    def test_exact_recipe_steps(self):
        reply = answer('Cách làm cá sốt cà chua')
        self.assertIn('Ướp cá', reply['answer'])
        self.assertEqual(reply['mode'], 'recipe-data')

    def test_quick_under_20_minutes(self):
        reply = answer('Gợi ý món dưới 20 phút')
        self.assertTrue(reply['sources'])
        self.assertNotIn('Cá sốt cà chua', [s['title'] for s in reply['sources']])

    def test_budget_20k(self):
        reply = answer('Tìm món dưới 20k')
        self.assertEqual([s['title'] for s in reply['sources']], ['Canh bí đao'])

    def test_allergy_warning(self):
        reply = answer('Tôi dị ứng cá, ăn món gì?')
        self.assertIn('không thể xác nhận', reply['answer'])
        self.assertEqual(reply['mode'], 'allergy-safety')
