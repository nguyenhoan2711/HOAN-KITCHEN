import base64
import hashlib
import io
import json
import logging
import math
import os

from django.core.cache import cache
from PIL import Image, UnidentifiedImageError

logger = logging.getLogger(__name__)

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 25_000_000
MAX_IMAGE_DIMENSION = 1600
MIN_CONFIDENCE = 0.5

IMAGE_ANALYSIS_SYSTEM_PROMPT = (
    'Bạn phân tích ảnh thực phẩm cho chức năng công thức nấu ăn. '
    'Chỉ ghi nhận thực phẩm nhìn thấy rõ; không suy đoán thành phần khuất, '
    'dị ứng, dinh dưỡng hoặc độ an toàn. Phân loại mỗi thực phẩm vào một '
    'trong các nhóm: meat, fish_seafood, vegetable, fruit, seasoning, '
    'bakery, beverage, other. Đưa ra JSON hợp lệ với các khóa: '
    'image_is_food (boolean), confidence (ước lượng 0..1 hoặc null), '
    'dish_name (chuỗi hoặc null), dish_name_confidence (ước lượng 0..1 hoặc null), '
    'dish_category (nhóm món bằng tiếng Việt hoặc null), '
    'foods (mảng đối tượng name/category/role/confidence), '
    'uncertain_components (mảng đối tượng name/confidence), description (chuỗi), '
    'dish_suggestions (mảng chuỗi), search_keywords (mảng chuỗi). '
    'role chỉ nhận primary, secondary hoặc uncertain. Hãy ước lượng confidence '
    'riêng cho món và từng nguyên liệu từ bằng chứng hình ảnh; đây chỉ là mức '
    'tin cậy chủ quan của mô hình, không phải độ chính xác đã được kiểm chứng. '
    'Không bịa hoặc tự đặt điểm số: nếu không thể ước lượng đáng tin cậy, dùng null. '
    'Chỉ gọi tên món/nguyên liệu khi có bằng chứng nhìn thấy; những phần mờ/khuất '
    'được nêu trong uncertain_components, không đoán tên cụ thể. '
    'Nếu ảnh không phải thực phẩm, đặt image_is_food=false và các danh sách rỗng. '
    'Nếu ảnh là thực phẩm/nguyên liệu nhưng không xác định được tên món, '
    'đặt dish_name=null. Chỉ trả về JSON, nội dung bằng tiếng Việt ngoại trừ mã category/role.'
)

GEMINI_RESPONSE_SCHEMA = {
    'type': 'OBJECT',
    'properties': {
        'image_is_food': {'type': 'BOOLEAN'},
        'confidence': {'type': 'NUMBER', 'nullable': True},
        'dish_name': {'type': 'STRING', 'nullable': True},
        'dish_name_confidence': {'type': 'NUMBER', 'nullable': True},
        'dish_category': {'type': 'STRING', 'nullable': True},
        'foods': {
            'type': 'ARRAY',
            'items': {
                'type': 'OBJECT',
                'properties': {
                    'name': {'type': 'STRING'},
                    'category': {
                        'type': 'STRING',
                        'format': 'enum',
                        'enum': [
                            'meat', 'fish_seafood', 'vegetable', 'fruit',
                            'seasoning', 'bakery', 'beverage', 'other',
                        ],
                    },
                    'role': {
                        'type': 'STRING',
                        'format': 'enum',
                        'enum': ['primary', 'secondary', 'uncertain'],
                    },
                    'confidence': {'type': 'NUMBER', 'nullable': True},
                },
                'required': ['name', 'category', 'role', 'confidence'],
            },
        },
        'uncertain_components': {
            'type': 'ARRAY',
            'items': {
                'type': 'OBJECT',
                'properties': {
                    'name': {'type': 'STRING'},
                    'confidence': {'type': 'NUMBER', 'nullable': True},
                },
                'required': ['name', 'confidence'],
            },
        },
        'description': {'type': 'STRING'},
        'dish_suggestions': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
        'search_keywords': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
    },
    'required': [
        'image_is_food', 'confidence', 'dish_name', 'dish_name_confidence',
        'dish_category', 'foods', 'uncertain_components', 'description',
        'dish_suggestions', 'search_keywords',
    ],
}


class InvalidFoodImage(ValueError):
    pass


class FoodVisionError(Exception):
    def __init__(self, message, status_code=503, retry_after=None):
        super().__init__(message)
        self.status_code = status_code
        self.retry_after = retry_after


def get_vision_provider():
    return (os.getenv('AI_PROVIDER') or 'openai').strip().lower()


def vision_is_configured():
    provider = get_vision_provider()
    key_name = {
        'gemini': 'GEMINI_API_KEY',
        'openai': 'OPENAI_API_KEY',
    }.get(provider)
    return bool(key_name and (os.getenv(key_name) or '').strip())


def _estimated_confidence(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        normalized = float(value)
    except OverflowError:
        return None
    if not math.isfinite(normalized) or not 0 <= normalized <= 1:
        return None
    return round(normalized, 2)


def check_vision_rate_limit(request, scope='food-vision', limit=6, period=60):
    remote_addr = request.META.get('REMOTE_ADDR', '')
    address_hash = hashlib.sha256(remote_addr.encode('utf-8')).hexdigest()[:24]
    cache_key = f'{scope}:{address_hash}'
    if cache.add(cache_key, 1, timeout=period):
        return False
    try:
        request_count = cache.incr(cache_key)
    except ValueError:
        cache.add(cache_key, 1, timeout=period)
        request_count = 1
    return request_count > limit


def prepare_food_image(uploaded_file):
    if not uploaded_file or uploaded_file.size > MAX_IMAGE_BYTES:
        raise InvalidFoodImage('Vui lòng chọn ảnh JPG, JPEG, PNG hoặc WebP, tối đa 5 MB.')

    extension = os.path.splitext(uploaded_file.name)[1].lower()
    if extension not in {'.jpg', '.jpeg', '.png', '.webp'}:
        raise InvalidFoodImage('Định dạng ảnh chưa được hỗ trợ. Hãy dùng JPG, JPEG, PNG hoặc WebP.')

    try:
        uploaded_file.seek(0)
        with Image.open(uploaded_file) as image:
            if image.format not in {'JPEG', 'PNG', 'WEBP'}:
                raise InvalidFoodImage('Tệp không phải ảnh JPG, JPEG, PNG hoặc WebP hợp lệ.')
            if image.width * image.height > MAX_IMAGE_PIXELS or getattr(image, 'n_frames', 1) != 1:
                raise InvalidFoodImage('Ảnh quá lớn hoặc có nhiều khung hình, vui lòng chọn ảnh khác.')
            image.verify()

        uploaded_file.seek(0)
        with Image.open(uploaded_file) as image:
            image.thumbnail((MAX_IMAGE_DIMENSION, MAX_IMAGE_DIMENSION), Image.Resampling.LANCZOS)
            if image.mode in {'RGBA', 'LA'} or 'transparency' in image.info:
                rgba = image.convert('RGBA')
                background = Image.new('RGB', rgba.size, 'white')
                background.paste(rgba, mask=rgba.getchannel('A'))
                image = background
            else:
                image = image.convert('RGB')
            output = io.BytesIO()
            image.save(output, format='JPEG', quality=82, optimize=True)
            return output.getvalue()
    except InvalidFoodImage:
        raise
    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exc:
        raise InvalidFoodImage('Tệp ảnh bị lỗi hoặc không thể đọc được.') from exc


def _analyze_with_openai(image_bytes):
    from openai import OpenAI, OpenAIError
    from openai import APITimeoutError

    api_key = (os.getenv('OPENAI_API_KEY') or '').strip()
    if not api_key:
        logger.error('Food image analysis requested without OPENAI_API_KEY')
        raise FoodVisionError('Dịch vụ nhận diện ảnh chưa được cấu hình OPENAI_API_KEY.')

    try:
        client = OpenAI(api_key=api_key, timeout=25, max_retries=0)
        response = client.chat.completions.create(
            model=os.getenv('OPENAI_MODEL', 'gpt-4o-mini'),
            messages=[
                {'role': 'system', 'content': IMAGE_ANALYSIS_SYSTEM_PROMPT},
                {
                    'role': 'user',
                    'content': [
                        {
                            'type': 'text',
                            'text': 'Nhận diện các món ăn và nguyên liệu thấy được trong ảnh này.',
                        },
                        {
                            'type': 'image_url',
                            'image_url': {
                                'url': 'data:image/jpeg;base64,' + base64.b64encode(image_bytes).decode('ascii'),
                                'detail': 'high',
                            },
                        },
                    ],
                },
            ],
            response_format={'type': 'json_object'},
            max_tokens=600,
        )
        return response.choices[0].message.content or ''
    except OpenAIError as exc:
        logger.exception('Recipe food image analysis API request failed')
        status_code = getattr(exc, 'status_code', None)
        if isinstance(exc, APITimeoutError):
            raise FoodVisionError('OpenAI hết thời gian phản hồi. Vui lòng thử lại.', 504) from exc
        if status_code == 400:
            raise FoodVisionError('OpenAI từ chối ảnh hoặc yêu cầu. Hãy thử ảnh JPG, PNG hoặc WebP khác.', 502) from exc
        if status_code in (401, 403):
            raise FoodVisionError('OpenAI từ chối khóa API hoặc quyền truy cập. Hãy kiểm tra cấu hình máy chủ.', 503) from exc
        if status_code == 413:
            raise FoodVisionError('Ảnh vẫn quá lớn sau khi tối ưu. Hãy chọn ảnh khác.', 413) from exc
        if status_code == 429:
            headers = getattr(getattr(exc, 'response', None), 'headers', None) or {}
            retry_after = headers.get('retry-after')
            if not isinstance(retry_after, str) or not retry_after.isdecimal():
                retry_after = None
            raise FoodVisionError(
                'OpenAI đang giới hạn yêu cầu hoặc tài khoản đã hết hạn mức. Hãy kiểm tra hạn mức API rồi thử lại.',
                429,
                retry_after,
            ) from exc
        if status_code is not None and status_code >= 500:
            raise FoodVisionError('OpenAI đang gặp sự cố. Vui lòng thử lại sau.', 502) from exc
        raise FoodVisionError('Dịch vụ AI đang bận hoặc không phản hồi. Vui lòng thử lại sau.') from exc


def _analyze_with_gemini(image_bytes):
    api_key = (os.getenv('GEMINI_API_KEY') or '').strip()
    if not api_key:
        logger.error('Food image analysis requested without GEMINI_API_KEY')
        raise FoodVisionError('Dịch vụ nhận diện ảnh chưa được cấu hình GEMINI_API_KEY.')

    import httpx2
    from google import genai
    from google.genai import errors as genai_errors
    from google.genai import types

    client = None
    try:
        client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=25_000,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        response = client.models.generate_content(
            model=os.getenv('GEMINI_MODEL', 'gemini-3.5-flash-lite'),
            contents=[
                'Nhận diện các món ăn và nguyên liệu thấy được trong ảnh này.',
                types.Part.from_bytes(data=image_bytes, mime_type='image/jpeg'),
            ],
            config=types.GenerateContentConfig(
                system_instruction=IMAGE_ANALYSIS_SYSTEM_PROMPT,
                response_mime_type='application/json',
                response_schema=GEMINI_RESPONSE_SCHEMA,
                temperature=0,
                max_output_tokens=600,
            ),
        )
        return response.text or ''
    except httpx2.TimeoutException as exc:
        logger.exception('Recipe food image analysis Gemini request timed out')
        raise FoodVisionError('Gemini hết thời gian phản hồi. Vui lòng thử lại.', 504) from exc
    except httpx2.TransportError as exc:
        logger.exception('Recipe food image analysis Gemini connection failed')
        raise FoodVisionError('Không thể kết nối tới Gemini. Hãy kiểm tra mạng máy chủ rồi thử lại.', 502) from exc
    except genai_errors.APIError as exc:
        logger.exception('Recipe food image analysis Gemini API request failed')
        status_code = exc.code
        details = getattr(exc, 'details', {})
        error = details.get('error', {}) if isinstance(details, dict) else {}
        if not isinstance(error, dict):
            error = {}
        api_message = ' '.join(
            str(value) for value in (getattr(exc, 'message', ''), error.get('message', ''))
        ).lower()

        if status_code == 429:
            headers = getattr(getattr(exc, 'response', None), 'headers', None) or {}
            retry_after = headers.get('retry-after')
            if not isinstance(retry_after, str) or not retry_after.isdecimal():
                retry_after = None
            raise FoodVisionError(
                'Gemini đang giới hạn yêu cầu hoặc đã hết hạn mức miễn phí. Vui lòng kiểm tra hạn mức rồi thử lại.',
                429,
                retry_after,
            ) from exc
        if status_code == 504 or getattr(exc, 'status', '') == 'DEADLINE_EXCEEDED':
            raise FoodVisionError('Gemini hết thời gian xử lý ảnh. Vui lòng thử lại.', 504) from exc
        if status_code == 503 or getattr(exc, 'status', '') == 'UNAVAILABLE':
            raise FoodVisionError('Gemini đang quá tải hoặc có nhu cầu cao. Vui lòng thử lại sau.', 503) from exc
        if status_code in (400, 401, 403) and (
            status_code in (401, 403)
            or 'api key' in api_message
            or 'api_key_invalid' in api_message
            or 'invalid api key' in api_message
        ):
            raise FoodVisionError(
                'GEMINI_API_KEY không hợp lệ hoặc chưa được cấp quyền Gemini. Hãy kiểm tra cấu hình máy chủ.',
                503,
            ) from exc
        if status_code == 413:
            raise FoodVisionError('Ảnh vẫn quá lớn sau khi tối ưu. Hãy chọn ảnh khác.', 413) from exc
        if status_code == 400:
            raise FoodVisionError('Gemini từ chối ảnh hoặc yêu cầu. Hãy thử ảnh JPG, PNG hoặc WebP khác.', 502) from exc
        if status_code >= 500:
            raise FoodVisionError('Gemini đang gặp sự cố. Vui lòng thử lại sau.', 502) from exc
        raise FoodVisionError('Dịch vụ Gemini không thể xử lý ảnh. Vui lòng kiểm tra cấu hình rồi thử lại.') from exc
    finally:
        if client is not None:
            client.close()


def analyze_food_image(image_bytes):
    provider = get_vision_provider()
    if provider == 'gemini':
        content = _analyze_with_gemini(image_bytes)
    elif provider == 'openai':
        content = _analyze_with_openai(image_bytes)
    else:
        logger.error('Unsupported food image AI provider: %s', provider)
        raise FoodVisionError('AI_PROVIDER không được hỗ trợ. Hãy chọn gemini hoặc openai.')

    try:
        result = json.loads(content)
        confidence_value = result.get('confidence')
        is_food = result['image_is_food']
        if not isinstance(is_food, bool):
            raise ValueError('Invalid image_is_food field')
        confidence = _estimated_confidence(confidence_value)
    except (AttributeError, IndexError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        logger.warning('Recipe food image analysis returned an invalid response')
        raise FoodVisionError('AI chưa trả về được kết quả nhận diện đáng tin cậy. Vui lòng thử lại.') from exc

    if not is_food or (confidence is not None and confidence < MIN_CONFIDENCE):
        return {
            'recognized': False,
            'confidence': confidence,
            'message': 'Ảnh không có thực phẩm rõ ràng hoặc AI chưa đủ chắc chắn để nhận diện. Hãy thử ảnh món ăn/nguyên liệu rõ nét hơn.',
        }

    dish_name = result.get('dish_name')
    if not isinstance(dish_name, str) or not dish_name.strip():
        dish_name = ''
    dish_name_confidence = _estimated_confidence(result.get('dish_name_confidence'))
    dish_category = result.get('dish_category')
    if not isinstance(dish_category, str) or not dish_category.strip():
        dish_category = ''

    foods = []
    raw_foods = result.get('foods', [])
    if not isinstance(raw_foods, list):
        raw_foods = []
    for item in raw_foods[:20]:
        if not isinstance(item, dict):
            continue
        name = item.get('name')
        category = item.get('category')
        if isinstance(name, str) and name.strip() and isinstance(category, str):
            role = item.get('role')
            if not isinstance(role, str) or role not in {'primary', 'secondary', 'uncertain'}:
                role = 'uncertain'
            foods.append({
                'name': name.strip()[:100],
                'category': category[:30],
                'role': role,
                'confidence': _estimated_confidence(item.get('confidence')),
            })

    uncertain_components = []
    raw_uncertain = result.get('uncertain_components', [])
    if isinstance(raw_uncertain, list):
        for item in raw_uncertain[:20]:
            if isinstance(item, str) and item.strip():
                uncertain_components.append({'name': item.strip()[:100], 'confidence': None})
            elif isinstance(item, dict):
                name = item.get('name')
                if isinstance(name, str) and name.strip():
                    uncertain_components.append({
                        'name': name.strip()[:100],
                        'confidence': _estimated_confidence(item.get('confidence')),
                    })

    def clean_suggestions(value, limit):
        if not isinstance(value, list):
            return []
        return [item.strip()[:100] for item in value
                if isinstance(item, str) and item.strip()][:limit]

    suggestions = clean_suggestions(result.get('dish_suggestions'), 5)
    keywords = clean_suggestions(result.get('search_keywords'), 8)
    description = result.get('description')
    if not isinstance(description, str):
        description = ''

    if not (dish_name or foods or suggestions):
        return {
            'recognized': False,
            'confidence': confidence,
            'message': 'Ảnh có thể liên quan đến thực phẩm nhưng AI chưa xác định được nội dung đủ rõ. Hãy thử ảnh khác.',
        }

    return {
        'recognized': True,
        'confidence': confidence,
        'dish_name': dish_name,
        'dish_name_confidence': dish_name_confidence,
        'dish_category': dish_category.strip()[:80],
        'foods': foods,
        'uncertain_components': uncertain_components,
        'description': description.strip()[:500],
        'dish_suggestions': suggestions,
        'search_keywords': keywords,
    }
