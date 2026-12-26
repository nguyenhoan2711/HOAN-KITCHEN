"""Báo cáo kinh doanh trên dữ liệu có thật, không cần gọi API ngoài."""
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
import json
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from intelligence.models import BusinessEvent
from foodapi_market.models import MarketPrice
from foodapi_market.services import fetch_item_details, FoodAPIError, sync_market
from recipes.models import Activity, Category, Ingredient, Recipe, RecipeIngredient
from planner.models import MealPlan, ShoppingItem


class BusinessDashboardTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(username='admin', password='pass-12345', is_staff=True)
        self.alice = User.objects.create_user(username='alice', password='pass-12345')
        self.bob = User.objects.create_user(username='bob', password='pass-12345')
        cat = Category.objects.create(name='Bữa sáng', slug='bua-sang')
        self.recipe = Recipe.objects.create(title='Cơm gà', slug='com-ga', summary='Cơm và gà', category=cat)
        self.ingredient = Ingredient.objects.create(name='Thịt gà')
        RecipeIngredient.objects.create(recipe=self.recipe, ingredient=self.ingredient, amount=Decimal('200'), unit='g')

    def test_dashboard_requires_staff(self):
        self.assertEqual(self.client.get('/quan-tri/kinh-doanh/').status_code, 302)
        self.client.force_login(self.alice)
        self.assertNotEqual(self.client.get('/quan-tri/kinh-doanh/').status_code, 200)
        self.client.force_login(self.staff)
        response = self.client.get('/quan-tri/kinh-doanh/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Dashboard kinh doanh')
        self.assertContains(response, 'Chưa theo dõi')

    def test_week_retention_and_views_use_existing_data(self):
        last_week = timezone.now() - timedelta(days=9)
        Activity.objects.create(user=self.alice, recipe=self.recipe, kind='view')
        old = Activity.objects.create(user=self.alice, recipe=self.recipe, kind='view')
        Activity.objects.filter(pk=old.pk).update(occurred_at=last_week)
        Activity.objects.create(user=self.bob, recipe=self.recipe, kind='view')
        self.client.force_login(self.staff)
        response = self.client.get('/quan-tri/kinh-doanh/?period=week')
        self.assertEqual(response.context['active_users'], 2)
        self.assertEqual(response.context['returning_users'], 1)
        self.assertEqual(response.context['previous_active'], 1)
        self.assertEqual(response.context['retention_rate'], 100.0)
        self.assertEqual(response.context['recipe_views'], 2)

    def test_planner_and_shopping_actions_record_real_events(self):
        self.client.force_login(self.alice)
        response = self.client.post(reverse('add_plan'), {'recipe': str(self.recipe.pk),
            'date': (timezone.localdate() + timedelta(days=1)).isoformat(),
            'meal': 'lunch', 'servings': '2'})
        self.assertEqual(response.status_code, 302)
        plan = MealPlan.objects.get(user=self.alice)
        self.assertEqual(BusinessEvent.objects.filter(event_type='meal_added').count(), 1)
        response = self.client.post(reverse('add_shopping'), {'plan': str(plan.pk)})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(BusinessEvent.objects.filter(event_type='shopping_generated').count(), 1)
        self.assertEqual(ShoppingItem.objects.count(), 1)
        self.client.force_login(self.staff)
        response = self.client.get('/quan-tri/kinh-doanh/')
        self.assertEqual(response.context['plans_created'], 1)
        self.assertEqual(response.context['shopping_generated'], 1)
        self.assertEqual(response.context['plan_total'], 1)
        self.assertEqual(response.context['shopping_users_total'], 1)

    def test_old_plans_not_assigned_fake_creation_dates(self):
        MealPlan.objects.create(user=self.alice, recipe=self.recipe, date=timezone.localdate(), meal='dinner')
        self.client.force_login(self.staff)
        response = self.client.get('/quan-tri/kinh-doanh/')
        self.assertEqual(response.context['plans_created'], 0)
        self.assertEqual(response.context['plan_total'], 1)


class FoodAPISourceDetailTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(username='staff', password='pass-12345', is_staff=True)
        self.member = User.objects.create_user(username='member', password='pass-12345')
        self.ingredient = Ingredient.objects.create(name='Cá')
        self.price = MarketPrice.objects.create(ingredient=self.ingredient, status='ok',
            item_name='Cá tươi 500g', source_item_id='fd123abc', unit_price=Decimal('42'),
            base_unit='g', observed_month=timezone.localdate().strftime('%Y-%m'))

    def test_saved_source_id_detail_uses_server_side_not_client_key(self):
        self.client.force_login(self.staff)
        with patch('foodapi_market.services.fetch_item_details', return_value={
            'id': 'fd123abc', 'name': 'Cá tươi 500g', 'size': 500, 'size_unit': 'g',
            'brand': {'name':'Nhà cung cấp thử'}, 'priced_per':'pack'}) as mocked:
            response = self.client.get(reverse('console_foodapi_item', args=[self.price.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Nhà cung cấp thử')
        mocked.assert_called_once_with('fd123abc')
        self.assertNotContains(response, 'FOODAPI_API_KEY=')

    def test_detail_excludes_members(self):
        self.client.force_login(self.member)
        self.assertNotEqual(self.client.get(reverse('console_foodapi_item',args=[self.price.pk])).status_code, 200)

    def test_source_id_is_retained_by_sync(self):
        def fake_fetcher(**kwargs):
            return [{'item': {'id':'fd123abc', 'name':'Cá tươi 500g', 'unit':'gói'},
                     'price': {'local': 30000, 'currency':'VND'}, 'place':{'country':'VN'},
                     'kind':'observed','month':timezone.localdate().strftime('%Y-%m')}]
        sync_market(key='test_only', limit=1, fetcher=fake_fetcher)
        self.price.refresh_from_db()
        self.assertEqual(self.price.source_item_id, 'fd123abc')

    def test_item_id_is_validated_before_network_call(self):
        with self.assertRaises(FoodAPIError):
            fetch_item_details('http://untrusted.test', key='test_only')
