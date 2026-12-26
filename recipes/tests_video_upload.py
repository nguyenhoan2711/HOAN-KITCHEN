import tempfile
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from .models import Category, Recipe


class RecipeVideoUploadTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser('video_admin', 'video@example.test', 'StrongVideoPass987!')
        cls.category = Category.objects.create(name='Món nước', slug='mon-nuoc')

    def setUp(self):
        self.client.force_login(self.admin)

    def test_recipe_admin_form_uses_local_video_file_only(self):
        response = self.client.get(reverse('console_add', args=['cong-thuc']))
        self.assertEqual(response.status_code, 200)
        form = response.context['form']
        self.assertIn('video_file', form.fields)
        self.assertNotIn('video_url', form.fields)
        self.assertNotIn('media_credit', form.fields)
        self.assertContains(response, 'Video hướng dẫn (tải từ máy tính)')
        self.assertNotContains(response, 'Nguồn ảnh / video')
        self.assertNotContains(response, 'YouTube')

    @override_settings(MEDIA_ROOT=tempfile.gettempdir())
    def test_recipe_detail_shows_uploaded_video_above_steps(self):
        recipe = Recipe.objects.create(
            title='Món kiểm tra video', slug='mon-kiem-tra-video', summary='Thử phát video',
            category=self.category, published=True,
            video_file=SimpleUploadedFile('huong-dan.mp4', b'fake-video-content', content_type='video/mp4'),
        )
        response = self.client.get(reverse('recipe_detail', args=[recipe.slug]))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn('controls', html)
        self.assertIn(recipe.video_file.url, html)
        self.assertLess(html.index('recipe-video-guide'), html.index('Từng bước'))
    @override_settings(MEDIA_ROOT=tempfile.gettempdir())
    def test_admin_can_upload_video_from_computer(self):
        data = {
            'title': 'Công thức tải video', 'slug': 'cong-thuc-tai-video',
            'summary': 'Kiểm tra tải video từ máy', 'image': '',
            'category': str(self.category.pk), 'region': 'Miền Bắc',
            'season': 'all', 'diet': 'normal', 'difficulty': 'easy',
            'minutes': '30', 'budget': '50000', 'servings': '2', 'published': 'on',
            'nguyenlieu-TOTAL_FORMS': '1', 'nguyenlieu-INITIAL_FORMS': '0',
            'nguyenlieu-MIN_NUM_FORMS': '0', 'nguyenlieu-MAX_NUM_FORMS': '1000',
            'buocnau-TOTAL_FORMS': '1', 'buocnau-INITIAL_FORMS': '0',
            'buocnau-MIN_NUM_FORMS': '0', 'buocnau-MAX_NUM_FORMS': '1000',
        }
        video = SimpleUploadedFile('video-mon-an.mp4', b'video-bytes', content_type='video/mp4')
        data['video_file'] = video
        response = self.client.post(reverse('console_add', args=['cong-thuc']), data)
        self.assertEqual(response.status_code, 302)
        recipe = Recipe.objects.get(slug='cong-thuc-tai-video')
        self.assertTrue(recipe.video_file.name.endswith('.mp4'))
        self.assertTrue(recipe.video_file.name.rsplit('/', 1)[-1].startswith('video-mon-an'))

