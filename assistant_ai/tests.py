from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Profile
from assistant_ai.models import ChatMessage
from assistant_ai.services import answer
from foodapi_market.models import MarketPrice
from planner.models import MealPlan, ShoppingItem
from recipes.models import Category, Favorite, Ingredient, Recipe, RecipeIngredient, Step


class ChatbotDatabaseTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user('chef_user', password='TestPassword!123')
        cls.other = User.objects.create_user('other_user', password='TestPassword!123')
        Profile.objects.create(user=cls.user, avoid_ingredients='tôm')

        cls.cat_soup = Category.objects.create(name='Món nước', slug='mon-nuoc')
        cls.cat_braised = Category.objects.create(name='Món kho', slug='mon-kho')
        cls.cat_veg = Category.objects.create(name='Món chay', slug='mon-chay')

        cls.beef = Ingredient.objects.create(name='Thịt bò')
        cls.minced_pork = Ingredient.objects.create(name='Thịt băm')
        cls.egg = Ingredient.objects.create(name='Trứng')
        cls.fish = Ingredient.objects.create(name='Cá basa')
        cls.tofu = Ingredient.objects.create(name='Đậu hũ')
        cls.shrimp = Ingredient.objects.create(name='Tôm tươi')

        cls.pho = Recipe.objects.create(
            title='Phở bò Hà Nội', slug='pho-bo-ha-noi', summary='Phở truyền thống vị Bắc',
            category=cls.cat_soup, region='Miền Bắc', season='winter', diet='normal',
            difficulty='medium', minutes=90, budget=95000, servings=4, published=True,
        )
        RecipeIngredient.objects.create(recipe=cls.pho, ingredient=cls.beef, amount=Decimal('500.00'), unit='g')
        Step.objects.create(recipe=cls.pho, number=1, instruction='Ninh xương bò với gừng nướng và hoa hồi.')

        cls.pork_egg = Recipe.objects.create(
            title='Trứng chiên thịt băm', slug='trung-chien-thit-bam', summary='Món cơm nhà nhanh gọn',
            category=cls.cat_braised, region='Toàn quốc', season='all', diet='normal',
            difficulty='easy', minutes=15, budget=30000, servings=2, published=True,
        )
        RecipeIngredient.objects.create(recipe=cls.pork_egg, ingredient=cls.minced_pork, amount=Decimal('150.00'), unit='g')
        RecipeIngredient.objects.create(recipe=cls.pork_egg, ingredient=cls.egg, amount=Decimal('3.00'), unit='quả')

        cls.fish_braised = Recipe.objects.create(
            title='Cá kho tộ', slug='ca-kho-to', summary='Cá kho đậm đà kiểu Nam Bộ',
            category=cls.cat_braised, region='Miền Nam', season='all', diet='high_protein',
            difficulty='medium', minutes=45, budget=110000, servings=2, published=True,
        )
        RecipeIngredient.objects.create(recipe=cls.fish_braised, ingredient=cls.fish, amount=Decimal('500.00'), unit='g')
        Step.objects.create(recipe=cls.fish_braised, number=1, instruction='Thắng đường tạo màu cánh gián rồi kho cá.')

        cls.veg_tofu = Recipe.objects.create(
            title='Đậu hũ hấp nấm', slug='dau-hu-hap-nam', summary='Thanh đạm dễ làm',
            category=cls.cat_veg, region='Toàn quốc', season='all', diet='vegetarian',
            difficulty='easy', minutes=20, budget=40000, servings=2, published=True,
        )
        RecipeIngredient.objects.create(recipe=cls.veg_tofu, ingredient=cls.tofu, amount=Decimal('300.00'), unit='g')

        cls.shrimp_soup = Recipe.objects.create(
            title='Canh tôm bí đỏ', slug='canh-tom-bi-do', summary='Canh ngọt thanh',
            category=cls.cat_soup, region='Miền Nam', season='summer', diet='normal',
            difficulty='easy', minutes=25, budget=60000, servings=2, published=True,
        )
        RecipeIngredient.objects.create(recipe=cls.shrimp_soup, ingredient=cls.shrimp, amount=Decimal('200.00'), unit='g')

        current_month = timezone.localdate().strftime('%Y-%m')
        MarketPrice.objects.create(
            ingredient=cls.fish, status='ok', item_name='Cá basa nguyên con kg',
            unit_price=Decimal('78.000000'), base_unit='g', observed_month=current_month, sample_count=4,
        )

    def test_compound_ingredient_does_not_match_unrelated_meat(self):
        reply = answer('Tôi có thịt bò thì nấu món gì?')
        titles = [s['title'] for s in reply['sources']]
        self.assertIn('Phở bò Hà Nội', titles)
        self.assertNotIn('Trứng chiên thịt băm', titles)

    def test_partial_title_instruct_returns_steps(self):
        reply = answer('Cách làm phở bò')
        self.assertEqual(reply['mode'], 'recipe-data')
        self.assertIn('Ninh xương bò', reply['answer'])
        self.assertIn('500 g', reply['answer'])
        self.assertNotIn('500.00 g', reply['answer'])

    def test_category_region_and_difficulty_filters(self):
        cat_reply = answer('Gợi ý món nước')
        self.assertIn('Phở bò Hà Nội', [s['title'] for s in cat_reply['sources']])

        region_reply = answer('Món miền Bắc')
        self.assertEqual([s['title'] for s in region_reply['sources']], ['Phở bò Hà Nội'])

        veg_reply = answer('Món chay dễ làm')
        self.assertEqual([s['title'] for s in veg_reply['sources']], ['Đậu hũ hấp nấm'])

    def test_market_price_lookup_for_ingredient_and_recipe_cost(self):
        ing_reply = answer('Giá cá basa bao nhiêu?')
        self.assertEqual(ing_reply['mode'], 'market-price')
        self.assertIn('Cá basa', ing_reply['answer'])
        self.assertIn('78,000', ing_reply['answer'])

        cost_reply = answer('Chi phí cá kho tộ')
        self.assertEqual(cost_reply['mode'], 'recipe-data')
        self.assertIn('FoodAPI', cost_reply['answer'])
        self.assertIn('39,000', cost_reply['answer'])

    def test_authenticated_chat_history_and_personal_queries(self):
        MealPlan.objects.create(
            user=self.user, recipe=self.pho, date=timezone.localdate(), meal='breakfast', servings=2,
        )
        ShoppingItem.objects.create(
            user=self.user, ingredient=self.beef, amount=Decimal('500.00'), unit='g',
        )
        Favorite.objects.create(user=self.user, recipe=self.veg_tofu)
        ChatMessage.objects.create(user=self.other, role='user', content='Tin nhắn người khác')

        self.client.force_login(self.user)
        res = self.client.post(reverse('ask'), {'question': 'Thực đơn hôm nay của tôi'})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['mode'], 'user-data')
        self.assertIn('Thực đơn sắp tới', res.json()['answer'])
        self.assertIn('Phở bò Hà Nội', res.json()['answer'])
        self.assertEqual(ChatMessage.objects.filter(user=self.user).count(), 2)

        shop_reply = answer('Danh sách đi chợ của tôi', user=self.user)
        self.assertEqual(shop_reply['mode'], 'user-data')
        self.assertIn('Thịt bò', shop_reply['answer'])

        fav_reply = answer('Món yêu thích của tôi', user=self.user)
        self.assertEqual(fav_reply['mode'], 'user-data')
        self.assertEqual([s['title'] for s in fav_reply['sources']], ['Đậu hũ hấp nấm'])

        avoid_reply = answer('Gợi ý món nước', user=self.user)
        self.assertNotIn('Canh tôm bí đỏ', [s['title'] for s in avoid_reply['sources']])

        page = self.client.get(reverse('chef'))
        self.assertContains(page, 'Thực đơn hôm nay của tôi')
        self.assertContains(page, 'Phở bò Hà Nội')

        clr = self.client.post(reverse('chef_clear'))
        self.assertEqual(clr.status_code, 200)
        self.assertEqual(ChatMessage.objects.filter(user=self.user).count(), 0)
        self.assertEqual(ChatMessage.objects.filter(user=self.other).count(), 1)
