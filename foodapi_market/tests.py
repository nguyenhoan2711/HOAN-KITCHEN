"""Run via python manage.py test --settings=config.test_settings (no MySQL)."""
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone
from recipes.models import Ingredient, Category, Recipe, RecipeIngredient
from .models import MarketPrice, MarketPriceHistory, MarketSyncRun
from .services import (
    matches_food, package_quantity, row_candidate, select_market_price,
    sync_market, recipe_market_rows, FoodAPIError,
)


def source_row(name, price=25000, unit='Gói', month=None, country='VN', kind='observed', currency='VND'):
    return {'item': {'name': name, 'unit': unit}, 'price': {'local': price, 'currency': currency},
            'place': {'country': country}, 'kind': kind,
            'month': month or timezone.localdate().strftime('%Y-%m')}


class MatchingTests(TestCase):
    def test_cá_must_not_match_cà_cái_or_brush(self):
        for name in ('Bàn chải đánh răng trẻ em', 'Bao tay PE 100 cái', 'Cà chua', 'Bánh cá 100g'):
            self.assertFalse(matches_food(name, 'cá'), name)
        self.assertTrue(matches_food('Cá chép tươi 500g', 'cá'))

    def test_egg_is_not_a_baked_product(self):
        self.assertFalse(matches_food('Bánh giò Kitkool thịt trứng cút 150g', 'trứng'))
        self.assertTrue(matches_food('Trứng gà ta vỉ 10 quả', 'trứng'))

    def test_whole_phrase(self):
        self.assertFalse(matches_food('Cá rô phi 500g', 'cá lóc'))
        self.assertTrue(matches_food('Cá lóc tươi 500g', 'cá lóc'))

    def test_package_conversion(self):
        self.assertEqual(package_quantity('Cá chép gói 500g', 'Gói'), (Decimal('500'), 'g'))
        self.assertEqual(package_quantity('Trứng gà vỉ 10 quả', 'Vỉ'), (Decimal('10'), 'quả'))
        self.assertEqual(package_quantity('Trứng gà vỉ 10 cái', 'Vỉ'), (Decimal('10'), 'quả'))
        self.assertEqual(package_quantity('Sữa tươi chai 1L', 'Chai'), (Decimal('1000'), 'ml'))
        self.assertIsNone(package_quantity('Cá chép gói', 'Gói'))
        self.assertIsNone(package_quantity('Cá chép combo 2 x 500g', 'Gói'))

    def test_reject_out_of_country_currency_and_kind(self):
        self.assertIsNone(row_candidate(source_row('Cá tươi 500g', country='TH'), 'cá'))
        self.assertIsNone(row_candidate(source_row('Cá tươi 500g', currency='THB'), 'cá'))
        self.assertIsNone(row_candidate(source_row('Cá tươi 500g', kind='modelled'), 'cá'))

    def test_row_price_and_unit(self):
        c = row_candidate(source_row('Cá tươi gói 500g', price=30000), 'cá')
        self.assertEqual(c['unit_price'], Decimal('60'))
        self.assertEqual(c['unit'], 'g')

    def test_skip_irrelevant_search_screenshot(self):
        ingredient = Ingredient.objects.create(name='Cá')
        rows = [source_row('Bao tay PE Co.op Select 100 cái'),
                source_row('Bàn chải nhà tắm cán dài'),
                source_row('Bàn chải đánh răng trẻ em'),
                source_row('Bánh bao không nhân 300g')]
        found, why = select_market_price(rows, ingredient)
        self.assertIsNone(found)
        self.assertIn('Không có hàng', why)


class SaveAndCostTests(TestCase):
    def setUp(self):
        self.ingredient = Ingredient.objects.create(name='Cá')
        self.category = Category.objects.create(name='Món chính', slug='mon-chinh-foodapi-test')
        self.recipe = Recipe.objects.create(
            title='Cá hấp', slug='ca-hap-foodapi-test', summary='Test',
            category=self.category, budget=85000, servings=2,
        )
        RecipeIngredient.objects.create(recipe=self.recipe, ingredient=self.ingredient, amount=200, unit='g')

    def test_dry_run_does_not_touch_market_tables(self):
        def fetcher(**kwargs):
            return [source_row('Cá tươi 500g', 30000)]
        result = sync_market(key='FAKE_KEY', limit=1, dry_run=True, fetcher=fetcher)
        self.assertEqual(result['matched'], 1)
        self.assertEqual(MarketPrice.objects.count(), 0)
        self.assertEqual(MarketSyncRun.objects.count(), 0)

    def test_sync_price_and_cost_and_history_idempotent(self):
        def fetcher(**kwargs):
            return [source_row('Cá tươi gói 500g', 30000)]
        for _ in range(2):
            sync_market(key='FAKE_KEY', limit=1, fetcher=fetcher)
        link = MarketPrice.objects.get(ingredient=self.ingredient)
        self.assertEqual(link.unit_price, Decimal('60'))
        self.assertEqual(MarketPriceHistory.objects.count(), 1)
        result = recipe_market_rows(self.recipe)
        self.assertEqual(result['market_priced'], 1)
        self.assertEqual(result['market_partial_cost'], Decimal('12000.00'))

    def test_mismatched_products_never_get_price(self):
        def fetcher(**kwargs):
            return [source_row('Bàn chải đánh răng 100 cái')]
        sync_market(key='FAKE_KEY', limit=1, fetcher=fetcher)
        self.assertEqual(MarketPrice.objects.get(ingredient=self.ingredient).status, 'unmatched')
        self.assertEqual(recipe_market_rows(self.recipe)['market_priced'], 0)

    def test_missing_api_does_not_modify_prices(self):
        with self.assertRaises(FoodAPIError):
            sync_market(key='')
        self.assertEqual(MarketPrice.objects.count(), 0)

    def test_detail_stale_is_not_counted(self):
        old = '2020-01'
        MarketPrice.objects.create(ingredient=self.ingredient, status='ok', base_unit='g',
                                   unit_price=Decimal('70'), observed_month=old)
        self.assertEqual(recipe_market_rows(self.recipe)['market_priced'], 0)

    def test_market_dashboard_requires_staff(self):
        response = self.client.get('/gia-thi-truong/')
        self.assertEqual(response.status_code, 302)
