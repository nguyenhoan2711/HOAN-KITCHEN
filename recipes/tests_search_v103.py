"""Kiểm thử tìm kiếm chính xác tiếng Việt, nguyên liệu và phân trang."""
import unicodedata
from django.test import TestCase
from django.urls import reverse
from .models import Category, Ingredient, Recipe, RecipeIngredient
from .views import _search_recipe_ids


class SearchFilterVietnameseTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name='Món thử tìm kiếm', slug='mon-thu-tim-kiem')
        self.fish = self.add_recipe('Cá kho tộ', 'ca-kho-to', 'Cá lóc', 'medium')
        self.soup = self.add_recipe('Canh chua', 'canh-chua', 'Cá thu')
        self.salad = self.add_recipe('Salad rau xanh', 'salad-rau-xanh', 'Cá hồi')
        self.tomato = self.add_recipe('Cà chua trứng', 'ca-chua-trung', 'Cà chua')
        self.chicken = self.add_recipe('Cánh gà chiên', 'canh-ga-chien', 'Cánh gà')
        self.other = self.add_recipe('Cơm chiên trứng', 'com-chien-trung', 'Trứng', summary='Công thức này không có cá')
        self.steamed_egg = self.add_recipe('Trứng hấp', 'trung-hap', 'Đậu hũ')

    def add_recipe(self, title, slug, ingredient, difficulty='easy', summary='Dễ thực hiện'):
        recipe = Recipe.objects.create(
            title=title, slug=slug, summary=summary, category=self.category,
            difficulty=difficulty, minutes=20, budget=50000,
        )
        product, _ = Ingredient.objects.get_or_create(name=ingredient)
        RecipeIngredient.objects.create(recipe=recipe, ingredient=product, amount=100, unit='g')
        return recipe

    def test_ca_matches_exact_word_in_title_or_ingredient(self):
        response = self.client.get(reverse('recipe_list'), {'q': 'cá'})
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        for value in ['Cá kho tộ', 'Canh chua', 'Salad rau xanh']:
            self.assertIn(value, html)
        for value in ['Cà chua trứng', 'Cánh gà chiên', 'Cơm chiên trứng']:
            self.assertNotIn(value, html)
        self.assertContains(response, 'Tìm thấy <strong>3</strong>')

    def test_ca_does_not_match_cach_canh_ca_cau(self):
        self.add_recipe('Cách nấu canh', 'cach-nau-canh', 'Cà rốt')
        self.add_recipe('Cả nhà ăn cơm', 'ca-nha-an-com', 'Rau')
        ids = set(_search_recipe_ids('CÁ'))
        self.assertEqual(ids, {self.fish.pk, self.soup.pk, self.salad.pk})

    def test_multiword_search_requires_every_keyword(self):
        response = self.client.get(reverse('recipe_list'), {'q': 'cá lóc'})
        self.assertContains(response, 'Cá kho tộ')
        self.assertNotContains(response, 'Canh chua')
        self.assertNotContains(response, 'Cà chua trứng')

    def test_search_by_ingredient_name(self):
        response = self.client.get(reverse('recipe_list'), {'q': 'trứng'})
        self.assertContains(response, 'Cơm chiên trứng')
        self.assertNotContains(response, 'Canh chua')

    def test_unaccented_query_matches_accented_recipe_title(self):
        response = self.client.get(reverse('recipe_list'), {'q': 'trung hap'})
        self.assertContains(response, 'Trứng hấp')
        self.assertNotContains(response, 'Cơm chiên trứng')

    def test_unaccented_d_matches_accented_ingredient_with_d(self):
        response = self.client.get(reverse('recipe_list'), {'q': 'dau hu'})
        self.assertContains(response, 'Trứng hấp')
        self.assertNotContains(response, 'Cơm chiên trứng')

    def test_decomposed_unicode_query_matches(self):
        response = self.client.get(
            reverse('recipe_list'), {'q': unicodedata.normalize('NFD', 'Trứng hấp')}
        )
        self.assertContains(response, 'Trứng hấp')

    def test_combined_filters_are_applied_together(self):
        response = self.client.get(reverse('recipe_list'), {'q': 'cá', 'difficulty': 'medium'})
        self.assertContains(response, 'Cá kho tộ')
        self.assertNotContains(response, 'Canh chua')
        self.assertNotContains(response, 'Cà chua trứng')

    def test_search_preserves_time_and_budget_filters(self):
        response = self.client.get(
            reverse('recipe_list'), {'q': 'trung hap', 'minutes': 20, 'budget': 50000}
        )
        self.assertContains(response, 'Trứng hấp')
        response = self.client.get(
            reverse('recipe_list'), {'q': 'trung hap', 'minutes': 19, 'budget': 50000}
        )
        self.assertNotContains(response, 'Trứng hấp')

    def test_ajax_only_contains_matching_recipes(self):
        response = self.client.get(
            reverse('recipe_list'), {'q': 'cá'}, HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assertContains(response, 'Cá kho tộ')
        self.assertNotContains(response, 'Cà chua trứng')
        self.assertNotContains(response, 'recipeFilterForm')

    def test_no_matches_does_not_fall_back_to_all_recipes(self):
        response = self.client.get(reverse('recipe_list'), {'q': 'cá biển sâu'})
        self.assertContains(response, 'Không tìm thấy món')
        self.assertNotContains(response, 'Cà chua trứng')

    def test_suggestions_use_same_filter_logic(self):
        response = self.client.get(reverse('recipe_suggestions'), {'q': 'cá'})
        self.assertEqual(response.status_code, 200)
        names = {item['title'] for item in response.json()['results']}
        self.assertIn('Canh chua', names)
        self.assertNotIn('Cà chua trứng', names)
        response = self.client.get(reverse('recipe_suggestions'), {'q': 'trung hap'})
        names = {item['title'] for item in response.json()['results']}
        self.assertIn('Trứng hấp', names)

    def test_paginated_results_remain_filtered(self):
        for index in range(20):
            self.add_recipe(f'Cá hấp phiên bản {index}', f'ca-hap-{index}', 'Cá trắm')
        response = self.client.get(reverse('recipe_list'), {'q': 'cá', 'page': 2})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Trang 2')
        self.assertContains(response, 'cá')
        self.assertNotContains(response, 'Cà chua trứng')
        self.assertEqual(response.context['page_obj'].paginator.count, 23)
