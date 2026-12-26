from django.test import TestCase
from django.contrib.auth.models import User
from django.urls import reverse
from recipes.models import Recipe,Category,Favorite,Activity
from assistant_ai.services import answer

class V9FeatureTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin=User.objects.create_superuser('admin_v9','admin-v9@example.test','ReallyStrong12345!')
        cls.viewer=User.objects.create_user('viewer_v9',password='ReallyStrong12345!')
        category=Category.objects.create(name='Món ăn thử',slug='mon-an-thu')
        cls.recipe=Recipe.objects.create(title='Canh bí đỏ',slug='canh-bi-do',summary='Canh bí đỏ',category=category,region='Miền Bắc',minutes=25,published=True)

    def test_quick_suggestions_and_multi_word_search(self):
        r=self.client.get(reverse('recipe_suggestions'),{'q':'bí đỏ'})
        self.assertEqual(r.status_code,200)
        self.assertIn('Canh bí đỏ',str(r.json()))
        r=self.client.get(reverse('recipe_list'),{'q':'canh đỏ'},HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertContains(r,'Canh bí đỏ')

    def test_share_record_and_admin_engagement(self):
        self.client.force_login(self.viewer)
        r=self.client.post(reverse('recipe_share',args=[self.recipe.pk]))
        self.assertEqual(r.status_code,200)
        self.assertEqual(Activity.objects.filter(recipe=self.recipe,kind='share').count(),1)
        Favorite.objects.create(recipe=self.recipe,user=self.viewer)
        self.client.force_login(self.admin)
        r=self.client.get(reverse('console_engagement'))
        self.assertContains(r,'viewer_v9')
        r=self.client.get(reverse('console_engagement'),{'kind':'shares'})
        self.assertContains(r,'viewer_v9')

    def test_engagement_not_public(self):
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(reverse('console_engagement')).status_code,302)

    def test_account_form_password_short_vietnamese(self):
        self.client.force_login(self.admin)
        r=self.client.post(reverse('console_user_add'), {'username':'new_v9','first_name':'','last_name':'','email':'new-v9@example.test','is_active':'on','role':'member','password':'1234567'})
        self.assertEqual(r.status_code,200)
        self.assertContains(r,'ít nhất 8 ký tự')
        self.assertFalse(User.objects.filter(username='new_v9').exists())

    def test_allergy_chat_does_not_claim_safety(self):
        answer_text=answer('Tôi bị dị ứng với cá thì ăn món gì?')['answer'].lower()
        self.assertIn('dị ứng',answer_text)
        self.assertIn('không thể xác nhận',answer_text)

    def test_vision_without_config_explains_requirement(self):
        from django.test import override_settings
        import os
        key=os.environ.pop('OPENAI_API_KEY',None)
        try:
            response=self.client.post(reverse('vision_analyze'))
            self.assertEqual(response.status_code,503)
        finally:
            if key is not None:os.environ['OPENAI_API_KEY']=key
