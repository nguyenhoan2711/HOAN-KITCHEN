from datetime import date
from django.test import TestCase
from django.contrib.auth.models import User
from django.urls import reverse
from recipes.models import Category, Recipe
from .models import MealPlan
class MultiMealTests(TestCase):
 def test_save_multiple_in_one_meal(self):
  user=User.objects.create_user('planuser',password='TestPass456!')
  category=Category.objects.create(name='Main',slug='main')
  r1=Recipe.objects.create(title='A',slug='a',summary='A',category=category)
  r2=Recipe.objects.create(title='B',slug='b',summary='B',category=category)
  self.client.force_login(user)
  for r in (r1,r2):
   response=self.client.post(reverse('add_plan'),{'recipe':r.pk,'date':date.today().isoformat(),'meal':'lunch','servings':2})
   self.assertEqual(response.status_code,302)
  self.assertEqual(MealPlan.objects.filter(user=user,date=date.today(),meal='lunch').count(),2)
