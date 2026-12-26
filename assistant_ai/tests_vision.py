import io
import os
from unittest import mock

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from recipes.vision import FoodVisionError


def uploaded_food_image():
    output = io.BytesIO()
    Image.new('RGB', (80, 60), 'orange').save(output, format='JPEG')
    return SimpleUploadedFile('dish.jpg', output.getvalue(), content_type='image/jpeg')


class AssistantVisionTests(TestCase):
    def setUp(self):
        cache.clear()
        provider_patch = mock.patch.dict(os.environ, {'AI_PROVIDER': 'openai'})
        provider_patch.start()
        self.addCleanup(provider_patch.stop)

    def test_vision_page_uses_shared_auto_upload_ui(self):
        response = self.client.get(reverse('vision'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-food-vision-form')
        self.assertContains(response, 'KẾT QUẢ NHẬN DIỆN HÌNH ẢNH')
        self.assertContains(response, 'data-food-vision-status')
        self.assertContains(response, 'data-food-vision-result-content')
        self.assertContains(response, 'food-vision.js')
        self.assertContains(response, '250 MB')
        self.assertNotContains(response, 'Nhận diện ảnh</button>')

    @mock.patch.dict(os.environ, {'AI_PROVIDER': 'gemini', 'GEMINI_API_KEY': ''})
    def test_vision_page_reports_missing_selected_provider_key(self):
        response = self.client.get(reverse('vision'))
        self.assertContains(response, 'Chưa cấu hình GEMINI_API_KEY')
        self.assertNotContains(response, 'Chưa cấu hình OPENAI_API_KEY')

    def test_invalid_upload_is_returned_as_a_clear_client_error(self):
        response = self.client.post(
            reverse('vision_analyze'),
            {'image': SimpleUploadedFile('dish.gif', b'not-an-image')},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('JPG, JPEG, PNG hoặc WebP', response.json()['error'])

    @mock.patch.dict(os.environ, {'OPENAI_API_KEY': 'test-key'})
    def test_image_selection_endpoint_returns_structured_recognition(self):
        result = {
            'recognized': True,
            'confidence': 0.9,
            'dish_name': 'Bún bò Huế',
            'foods': [{'name': 'Thịt bò', 'category': 'meat', 'confidence': 0.9}],
            'description': 'Tô bún nước dùng màu đỏ.',
            'dish_suggestions': ['Bún bò Huế'],
            'search_keywords': ['bún bò', 'Huế'],
        }
        with mock.patch('assistant_ai.views.analyze_food_image', return_value=result) as analyze:
            response = self.client.post(reverse('vision_analyze'), {'image': uploaded_food_image()})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['dish_name'], 'Bún bò Huế')
        analyze.assert_called_once()

    @mock.patch.dict(os.environ, {'OPENAI_API_KEY': 'test-key'})
    def test_api_error_is_logged_and_sent_without_secret(self):
        with self.assertLogs('assistant_ai.views', level='WARNING'):
            with mock.patch(
                'assistant_ai.views.analyze_food_image',
                side_effect=FoodVisionError('OpenAI API key rejected', 503),
            ):
                response = self.client.post(reverse('vision_analyze'), {'image': uploaded_food_image()})

        self.assertEqual(response.status_code, 503)
        self.assertNotIn('test-key', response.content.decode())

    @mock.patch.dict(os.environ, {'OPENAI_API_KEY': 'test-key'})
    def test_local_rate_limit_returns_retry_after(self):
        with mock.patch(
            'assistant_ai.views.analyze_food_image',
            return_value={'recognized': False, 'message': 'Unclear'},
        ) as analyze:
            for _ in range(6):
                self.assertEqual(
                    self.client.post(reverse('vision_analyze'), {'image': uploaded_food_image()}).status_code,
                    200,
                )
            response = self.client.post(reverse('vision_analyze'), {'image': uploaded_food_image()})

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response['Retry-After'], '60')
        self.assertEqual(analyze.call_count, 6)
