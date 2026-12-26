import os
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone
from recipes.models import Category, Ingredient, Recipe, RecipeIngredient
from winmart_sync.models import WinmartPrice, WinmartPriceHistory, WinmartSyncRun
from winmart_sync.services import (
    PriceProviderError, choose_row, convert_recipe_amount, extract_price, parse_package,
    product_matches, safe_auto_product_name, recipe_price_rows, save_row, sync_prices,
)


class WinmartPriceLogicTests(TestCase):
    def setUp(self):
        self.ingredient = Ingredient.objects.create(name='Gừng')
        self.link = WinmartPrice.objects.create(ingredient=self.ingredient)
        self.date = timezone.localdate().isoformat()

    def row(self, **overrides):
        data = {'store': 'winmart', 'source_id': 'winmart:123', 'name': 'Gừng tươi 100g',
                'price': 6000, 'date': self.date, 'in_stock': True}
        data.update(overrides)
        return data

    def test_accents_are_not_merged(self):
        self.assertFalse(product_matches('Cà chua tươi 1kg', 'cá'))
        self.assertTrue(product_matches('Cá lóc tươi 1kg', 'cá'))

    def test_generic_meat_does_not_pick_processed_meat(self):
        self.assertFalse(safe_auto_product_name('Thịt bò viên 500g', 'Thịt bò'))
        self.assertTrue(safe_auto_product_name('Thịt bò tươi khay 500g', 'Thịt bò'))

    def test_price_per_gram_from_package(self):
        retail, quantity, unit, unit_price = extract_price(self.row())
        self.assertEqual(retail, Decimal('6000'))
        self.assertEqual(quantity, Decimal('100'))
        self.assertEqual(unit, 'g')
        self.assertEqual(unit_price, Decimal('60.000000'))

    def test_price_per_ml_from_provided_rate(self):
        data = self.row(name='Sữa tươi 1 lít', price=40000, unit_price_per_l=40000)
        self.assertEqual(extract_price(data)[2:], ('ml', Decimal('40.000000')))

    def test_pack_quantity_by_egg(self):
        self.assertEqual(parse_package('Trứng gà hộp 10 quả'), (Decimal('10'), 'quả'))

    def test_missing_explicit_pack_does_not_guess_price(self):
        self.assertIsNone(extract_price(self.row(name='Gừng tươi')))

    def test_ambiguous_does_not_choose_random_sku(self):
        r, reason = choose_row([self.row(), self.row(source_id='winmart:124', name='Gừng túi 200g')], self.link, self.ingredient)
        self.assertIsNone(r)
        self.assertIn('gần giống', reason)

    def test_source_price_and_history_are_saved_once(self):
        self.assertTrue(save_row(self.link, self.row()))
        self.assertTrue(save_row(self.link, self.row()))
        self.link.refresh_from_db()
        self.assertEqual(self.link.unit_price, Decimal('60.000000'))
        self.assertEqual(WinmartPriceHistory.objects.count(), 1)

    def test_old_price_is_not_used_as_fresh(self):
        old = (timezone.localdate() - timezone.timedelta(days=10)).isoformat()
        self.assertFalse(save_row(self.link, self.row(date=old)))
        self.assertEqual(self.link.history.count(), 0)

    def test_units_do_not_guess_piece_weight(self):
        self.assertEqual(convert_recipe_amount(Decimal('0.5'), 'kg', 'g'), Decimal('500'))
        self.assertEqual(convert_recipe_amount(Decimal('1'), 'lít', 'ml'), Decimal('1000'))
        self.assertEqual(convert_recipe_amount(Decimal('4'), 'quả', 'quả'), Decimal('4'))
        self.assertIsNone(convert_recipe_amount(Decimal('1'), 'củ', 'g'))

    def test_piece_unit_supports_cai_alias(self):
        self.assertEqual(convert_recipe_amount(Decimal('2'), 'cái', 'quả'), Decimal('2'))

    def test_future_price_is_not_accepted(self):
        future = (timezone.localdate() + timezone.timedelta(days=1)).isoformat()
        self.assertFalse(save_row(self.link, self.row(date=future)))
        self.assertEqual(self.link.history.count(), 0)

    @patch.dict(os.environ, {'DULIEU_API_KEY': 'test_only'}, clear=False)
    @patch('winmart_sync.services.api_get')
    def test_sync_updates_existing_ingredient_without_modifying_recipe(self, fake_get):
        fake_get.side_effect = [
            [{'store': 'winmart', 'latest_date': self.date, 'days_stale': 0, 'stale': False}],
            [self.row()],
        ]
        result = sync_prices(limit=1)
        self.assertEqual(result['matched'], 1)
        self.assertEqual(self.link.history.count(), 1)
        self.assertEqual(WinmartSyncRun.objects.count(), 1)

    @patch.dict(os.environ, {'DULIEU_API_KEY': ''}, clear=False)
    def test_no_key_fails_without_changing_data(self):
        with self.assertRaises(PriceProviderError):
            sync_prices(limit=1)
        self.assertEqual(WinmartPriceHistory.objects.count(), 0)


class RecipePriceDisplayTests(TestCase):
    def setUp(self):
        category = Category.objects.create(name='Món mặn', slug='mon-man-wm')
        self.recipe = Recipe.objects.create(title='Canh gừng', slug='canh-gung-wm',
                                            summary='Canh nấu với gừng', category=category,
                                            servings=2, budget=20000)
        ginger = Ingredient.objects.create(name='Gừng')
        RecipeIngredient.objects.create(recipe=self.recipe, ingredient=ginger,
                                        amount=20, unit='g')
        self.link = WinmartPrice.objects.create(
            ingredient=ginger, status='ok', unit_price=Decimal('60'),
            base_unit='g', observed_on=timezone.localdate(), package_price=6000,
            package_quantity=100, product_name='Gừng tươi 100g',
            source_product_id='winmart:123')

    def test_cost_matches_recipe_base_quantity(self):
        ctx = recipe_price_rows(self.recipe)
        self.assertEqual(ctx['winmart_partial_cost'], Decimal('1200.00'))
        self.assertTrue(ctx['winmart_complete'])
        self.assertContains(self.client.get(self.recipe.get_absolute_url()), 'Giá nguyên liệu thị trường Việt Nam tham khảo')

    def test_stale_price_is_not_shown_as_current(self):
        self.link.observed_on = timezone.localdate() - timezone.timedelta(days=7)
        self.link.save()
        ctx = recipe_price_rows(self.recipe)
        self.assertEqual(ctx['winmart_priced'], 0)
        self.assertEqual(ctx['winmart_partial_cost'], Decimal('0'))

    def test_price_dashboard_requires_staff(self):
        from django.urls import reverse
        url = reverse('winmart_prices')
        self.assertEqual(self.client.get(url).status_code, 302)
        user = User.objects.create_user('staffwm', password='ComplexPass894!', is_staff=True)
        self.client.force_login(user)
        self.assertRedirects(self.client.get(url), reverse('foodapi_market'), fetch_redirect_response=False)
