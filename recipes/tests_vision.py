import base64
import io
import json
import os
from types import SimpleNamespace
from unittest import mock

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from google.genai import errors as genai_errors
import httpx2
from openai import APIStatusError, APITimeoutError
from PIL import Image

from .models import Category, Recipe
from .vision import FoodVisionError, analyze_food_image, prepare_food_image


def make_image(name='dish.png', size=(2000, 1000), image_format='PNG'):
    output = io.BytesIO()
    Image.new('RGB', size, 'green').save(output, format=image_format)
    return SimpleUploadedFile(name, output.getvalue(), content_type=f'image/{image_format.lower()}')


def api_response(payload):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))],
    )


class RecipeVisionTests(TestCase):
    def setUp(self):
        cache.clear()
        provider_patch = mock.patch.dict(os.environ, {'AI_PROVIDER': 'openai'})
        provider_patch.start()
        self.addCleanup(provider_patch.stop)
        self.category = Category.objects.create(name='Món canh', slug='mon-canh')
        self.recipe = Recipe.objects.create(
            title='Canh bí đỏ', slug='canh-bi-do', summary='Canh bí đỏ nấu thịt',
            category=self.category, published=True,
        )
        self.food_result = {
            'image_is_food': True,
            'confidence': 0.94,
            'dish_name': 'Canh bí đỏ',
            'dish_name_confidence': 0.96,
            'dish_category': 'Món canh',
            'foods': [
                {'name': 'Bí đỏ', 'category': 'vegetable', 'role': 'primary', 'confidence': 0.97},
                {'name': 'Thịt bò', 'category': 'meat', 'role': 'secondary', 'confidence': 0.83},
            ],
            'uncertain_components': [{'name': 'Nước dùng', 'confidence': None}],
            'description': 'Một món canh màu cam.',
            'dish_suggestions': ['Canh bí đỏ nấu thịt'],
            'search_keywords': ['bí đỏ', 'thịt bò'],
        }

    def post_image(self, image=None):
        return self.client.post(
            reverse('recipe_vision_analyze'),
            {'image': image or make_image()},
        )

    def test_recipe_page_exposes_scoped_upload_and_preview(self):
        response = self.client.get(reverse('recipe_vision'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'recipeVisionFile')
        self.assertContains(response, 'recipeVisionPreview')
        self.assertContains(response, 'KẾT QUẢ NHẬN DIỆN HÌNH ẢNH')
        self.assertContains(response, 'data-food-vision-status')
        self.assertContains(response, 'data-food-vision-result-content')
        self.assertContains(response, reverse('recipe_vision_analyze'))

    @mock.patch.dict(os.environ, {'OPENAI_API_KEY': 'test-key'})
    def test_invalid_upload_is_rejected_without_calling_openai(self):
        with mock.patch('openai.OpenAI') as client:
            response = self.post_image(SimpleUploadedFile('dish.gif', b'not-image'))
        self.assertEqual(response.status_code, 400)
        client.assert_not_called()

    @mock.patch.dict(os.environ, {'OPENAI_API_KEY': 'test-key'})
    def test_food_is_analyzed_after_upload_and_matches_recipe(self):
        with mock.patch('openai.OpenAI') as client:
            client.return_value.chat.completions.create.return_value = api_response(self.food_result)
            response = self.post_image()

        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertTrue(result['recognized'])
        self.assertEqual(result['dish_name_confidence'], 0.96)
        self.assertEqual(result['dish_category'], 'Món canh')
        self.assertEqual(result['foods'][0]['category'], 'vegetable')
        self.assertEqual(result['foods'][0]['role'], 'primary')
        self.assertIsNone(result['uncertain_components'][0]['confidence'])
        self.assertEqual(result['recipe_matches'][0]['title'], self.recipe.title)
        client.assert_called_once_with(api_key='test-key', timeout=25, max_retries=0)
        image_url = client.return_value.chat.completions.create.call_args.kwargs['messages'][1]['content'][1]['image_url']['url']
        optimized = Image.open(io.BytesIO(base64.b64decode(image_url.split(',', 1)[1])))
        self.assertEqual(optimized.size, (1600, 800))

    @mock.patch.dict(os.environ, {
        'AI_PROVIDER': 'gemini',
        'GEMINI_API_KEY': 'gemini-test-key',
        'GEMINI_MODEL': 'gemini-3.5-flash-lite',
    })
    def test_gemini_provider_uses_vision_sdk_and_shared_result_schema(self):
        image_bytes = prepare_food_image(make_image())
        with mock.patch('google.genai.Client') as client:
            client.return_value.models.generate_content.return_value = SimpleNamespace(
                text=json.dumps(self.food_result),
            )
            result = analyze_food_image(image_bytes)

        self.assertTrue(result['recognized'])
        self.assertEqual(result['dish_name'], 'Canh bí đỏ')
        self.assertEqual(result['foods'][0]['confidence'], 0.97)
        client.assert_called_once()
        call = client.return_value.models.generate_content.call_args.kwargs
        self.assertEqual(call['model'], 'gemini-3.5-flash-lite')
        self.assertEqual(call['config'].response_mime_type, 'application/json')
        self.assertIn('image_is_food', call['config'].response_schema['properties'])
        self.assertEqual(call['contents'][1].inline_data.mime_type, 'image/jpeg')
        client.return_value.close.assert_called_once()

    @mock.patch.dict(os.environ, {'AI_PROVIDER': 'gemini', 'GEMINI_API_KEY': ''})
    def test_gemini_requires_its_own_key_without_falling_back_to_openai(self):
        image_bytes = prepare_food_image(make_image())
        with mock.patch('google.genai.Client') as client:
            with self.assertRaises(FoodVisionError) as raised:
                analyze_food_image(image_bytes)
        self.assertIn('GEMINI_API_KEY', str(raised.exception))
        client.assert_not_called()

    @mock.patch.dict(os.environ, {'AI_PROVIDER': 'gemini', 'GEMINI_API_KEY': 'gemini-test-key'})
    def test_gemini_quota_invalid_key_timeout_and_connection_errors_are_mapped(self):
        image_bytes = prepare_food_image(make_image())
        quota_error = genai_errors.APIError(
            429,
            {'error': {'message': 'Quota exceeded', 'status': 'RESOURCE_EXHAUSTED'}},
            response=SimpleNamespace(headers={'retry-after': '23'}),
        )
        unavailable_error = genai_errors.APIError(
            503,
            {'error': {'message': 'Temporarily unavailable', 'status': 'UNAVAILABLE'}},
        )
        deadline_error = genai_errors.APIError(
            504,
            {'error': {'message': 'Deadline exceeded', 'status': 'DEADLINE_EXCEEDED'}},
        )
        invalid_key_error = genai_errors.APIError(
            400,
            {'error': {'message': 'API key not valid. Please pass a valid API key.'}},
        )
        error_cases = [
            (quota_error, 429, 'hết hạn mức'),
            (unavailable_error, 503, 'quá tải'),
            (deadline_error, 504, 'thời gian xử lý'),
            (invalid_key_error, 503, 'GEMINI_API_KEY'),
            (httpx2.ReadTimeout('timed out'), 504, 'thời gian phản hồi'),
            (httpx2.ConnectError('connection failed', request=mock.Mock()), 502, 'kết nối'),
        ]
        for error, expected_status, expected_message in error_cases:
            with self.subTest(error=type(error).__name__):
                with mock.patch('google.genai.Client') as client:
                    client.return_value.models.generate_content.side_effect = error
                    with self.assertLogs('recipes.vision', level='ERROR'):
                        with self.assertRaises(FoodVisionError) as raised:
                            analyze_food_image(image_bytes)
                self.assertEqual(raised.exception.status_code, expected_status)
                self.assertIn(expected_message, str(raised.exception))
                self.assertNotIn('gemini-test-key', str(raised.exception))

    @mock.patch.dict(os.environ, {'OPENAI_API_KEY': 'test-key'})
    def test_uncertain_or_non_food_image_does_not_make_up_a_recognition(self):
        low_confidence = {
            'image_is_food': True, 'confidence': 0.4, 'dish_name': 'Món lạ',
            'foods': [], 'description': '', 'dish_suggestions': [], 'search_keywords': [],
        }
        with mock.patch('openai.OpenAI') as client:
            client.return_value.chat.completions.create.return_value = api_response(low_confidence)
            response = self.post_image()
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['recognized'])
        self.assertNotIn('recipe_matches', response.json())

    @mock.patch.dict(os.environ, {'OPENAI_API_KEY': 'test-key'})
    def test_missing_model_confidence_is_reported_as_unknown_not_invented(self):
        unknown_confidence = {
            'image_is_food': True,
            'confidence': None,
            'dish_name': 'Canh bí đỏ',
            'dish_name_confidence': None,
            'dish_category': 'Món canh',
            'foods': [{'name': 'Bí đỏ', 'category': 'vegetable', 'role': 'primary', 'confidence': None}],
            'uncertain_components': [],
            'description': 'Món canh có màu cam.',
            'dish_suggestions': [],
            'search_keywords': ['bí đỏ'],
        }
        with mock.patch('openai.OpenAI') as client:
            client.return_value.chat.completions.create.return_value = api_response(unknown_confidence)
            response = self.post_image()
        self.assertTrue(response.json()['recognized'])
        self.assertIsNone(response.json()['confidence'])
        self.assertIsNone(response.json()['dish_name_confidence'])
        self.assertIsNone(response.json()['foods'][0]['confidence'])

    @mock.patch.dict(os.environ, {'OPENAI_API_KEY': 'test-key'})
    def test_analysis_is_rate_limited_per_client(self):
        with mock.patch('recipes.views.analyze_food_image', return_value={'recognized': False, 'message': 'Unclear'}) as analyze:
            for _ in range(6):
                self.assertEqual(self.post_image().status_code, 200)
            limited = self.post_image()
        self.assertEqual(limited.status_code, 429)
        self.assertEqual(limited['Retry-After'], '60')
        self.assertEqual(analyze.call_count, 6)

    @mock.patch.dict(os.environ, {'OPENAI_API_KEY': ''})
    def test_missing_api_key_is_reported_explicitly(self):
        response = self.post_image()
        self.assertEqual(response.status_code, 503)
        self.assertIn('OPENAI_API_KEY', response.json()['error'])

    @mock.patch.dict(os.environ, {'OPENAI_API_KEY': 'test-key'})
    def test_upstream_http_errors_are_logged_and_mapped_without_key_leaks(self):
        error_cases = [(400, 502), (401, 503), (413, 413), (429, 429), (500, 502)]
        image_bytes = prepare_food_image(make_image())
        for upstream_status, expected_status in error_cases:
            response = SimpleNamespace(
                status_code=upstream_status,
                headers={'retry-after': '23'},
                request=mock.Mock(),
            )
            api_error = APIStatusError('simulated upstream error', response=response, body=None)
            with self.subTest(upstream_status=upstream_status):
                with mock.patch('openai.OpenAI') as client:
                    client.return_value.chat.completions.create.side_effect = api_error
                    with self.assertLogs('recipes.vision', level='ERROR'):
                        with self.assertRaises(FoodVisionError) as raised:
                            analyze_food_image(image_bytes)
                self.assertEqual(raised.exception.status_code, expected_status)
                self.assertNotIn('test-key', str(raised.exception))
                if upstream_status == 429:
                    self.assertEqual(raised.exception.retry_after, '23')

    @mock.patch.dict(os.environ, {'OPENAI_API_KEY': 'test-key'})
    def test_openai_timeout_maps_to_gateway_timeout(self):
        with mock.patch('openai.OpenAI') as client:
            client.return_value.chat.completions.create.side_effect = APITimeoutError(request=mock.Mock())
            with self.assertLogs('recipes.vision', level='ERROR'):
                with self.assertRaises(FoodVisionError) as raised:
                    analyze_food_image(prepare_food_image(make_image()))
        self.assertEqual(raised.exception.status_code, 504)
