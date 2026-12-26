from django.test import TestCase
from django.urls import reverse
from django.contrib.auth.models import User
from .models import Category,Recipe,Ingredient,RecipeIngredient,Favorite,Review
from .services import recommend
class CoreTests(TestCase):
 def setUp(self):
  self.u=User.objects.create_user('demo',password='SecurePass453!')
  self.c=Category.objects.create(name='Món chính',slug='mon-chinh')
  self.r=Recipe.objects.create(title='Trứng hấp',slug='trung-hap',summary='Món dễ',category=self.c,minutes=12,budget=20000)
  self.i=Ingredient.objects.create(name='Trứng')
  RecipeIngredient.objects.create(recipe=self.r,ingredient=self.i,amount=2,unit='quả')
 def test_home_and_search(self):
  home=self.client.get('/')
  self.assertEqual(home.status_code,200)
  self.assertContains(home,'Nhận diện hình ảnh AI')
  self.assertContains(home,'href="'+reverse('recipe_vision')+'"')
  self.assertContains(self.client.get(reverse('recipe_list')+'?q=Trứng'),'Trứng hấp')
  self.assertContains(self.client.get(reverse('recipe_list')),'href="'+reverse('recipe_vision')+'"')
 def test_detail(self):self.assertContains(self.client.get(self.r.get_absolute_url()),'Trứng hấp')
 def test_auth_for_favorite(self):self.assertEqual(self.client.post(reverse('favorite_toggle',args=[self.r.pk])).status_code,302)
 def test_favorite_toggle(self):
  self.client.force_login(self.u)
  url=reverse('favorite_toggle',args=[self.r.pk])
  self.client.post(url);self.assertEqual(Favorite.objects.count(),1)
  self.client.post(url);self.assertEqual(Favorite.objects.count(),0)
 def test_reviews_pending(self):
  self.client.force_login(self.u)
  self.client.post(reverse('review_submit',args=[self.r.pk]),{'rating':'5','comment':'Món rất ngon'})
  self.assertFalse(Review.objects.get().approved)
 def test_recommend(self):
  results=recommend(self.u,limit=1,available='Trứng')
  self.assertEqual(results[0]['recipe'],self.r)
 def test_staff_dashboard_protected(self):self.assertEqual(self.client.get(reverse('dashboard')).status_code,302)

 def test_review_author_sees_pending(self):
  self.client.force_login(self.u)
  self.client.post(reverse('review_submit',args=[self.r.pk]),{'rating':'4','comment':'Đánh giá của mình'})
  self.assertContains(self.client.get(self.r.get_absolute_url()),'Đánh giá của mình')
 def test_social_counts(self):
  Favorite.objects.create(user=self.u,recipe=self.r)
  self.assertContains(self.client.get(reverse('recipe_list')),'1 lượt yêu thích')

class RecipeAjaxTests(TestCase):
 def setUp(self):
  self.category=Category.objects.create(name='Món thử',slug='mon-thu')
  self.recipe=Recipe.objects.create(title='Canh bí',slug='canh-bi',summary='Dễ nấu',category=self.category,minutes=20,budget=30000,difficulty='easy',season='autumn',diet='light',region='Miền Bắc')
 def test_ajax_returns_cards_only(self):
  response=self.client.get(reverse('recipe_list')+'?difficulty=easy&season=autumn&minutes=30',HTTP_X_REQUESTED_WITH='XMLHttpRequest')
  self.assertEqual(response.status_code,200)
  self.assertContains(response,'Canh bí')
  self.assertNotContains(response,'recipeFilterForm')
 def test_combined_filter_no_matches(self):
  response=self.client.get(reverse('recipe_list')+'?difficulty=hard',HTTP_X_REQUESTED_WITH='XMLHttpRequest')
  self.assertContains(response,'Chưa có công thức phù hợp')
 def test_full_page_still_works_without_javascript(self):
  self.assertContains(self.client.get(reverse('recipe_list')),'recipeFilterForm')

 def test_recipe_card_detail_link_opens_full_detail_page(self):
  listing=self.client.get(reverse('recipe_list'))
  self.assertEqual(listing.status_code,200)
  self.assertContains(listing, self.recipe.get_absolute_url())
  self.assertContains(listing, 'data-no-partial')
  detail=self.client.get(self.recipe.get_absolute_url())
  self.assertEqual(detail.status_code,200)
  self.assertContains(detail,'Canh bí')
