"""Read-only FoodAPI.net connectivity/price probe.

FoodAPI provides general food market prices, NOT confirmed WinMart SKU prices.
This module intentionally never touches HOAN KITCHEN models or the database.
"""
import json
import re
import socket
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

API_BASE = 'https://api.foodapi.net'


class FoodAPIProbeError(Exception):
    """A sanitised error suitable for display, without exposing the API key."""


def get_latest_food_prices(*, key, country='VN', food='rice', limit=3, timeout=15, opener=urlopen):
    """Check FoodAPI access with its documented GET /v1/prices/latest endpoint.

    API key is passed in Authorization header, never in the URL or logs.
    Response and descriptions should never be presented as WinMart-specific.
    """
    if not isinstance(key, str) or not key.strip():
        raise FoodAPIProbeError('Thiếu FOODAPI_API_KEY. Thêm khóa vào .env, không chép vào mã nguồn.')
    country = str(country or '').upper().strip()
    if not re.fullmatch(r'[A-Z]{2}', country):
        raise FoodAPIProbeError('country phải là mã ISO gồm 2 chữ cái, ví dụ VN.')
    food = str(food or '').strip()
    if not food or len(food) > 120 or any(ord(c) < 32 for c in food):
        raise FoodAPIProbeError('Tên thực phẩm không hợp lệ (tối đa 120 ký tự).')
    limit = min(5, max(1, int(limit)))
    params = urlencode({'country': country, 'food': food, 'kind': 'observed', 'limit': limit, 'max_age': 3})
    url = API_BASE + '/v1/prices/latest?' + params
    request = Request(url, headers={
        'Authorization': 'Bearer ' + key.strip(),
        'Accept': 'application/json',
        'User-Agent': 'HoanKitchenFoodAPIProbe/1.0',
    })
    try:
        with opener(request, timeout=timeout) as response:
            if response.status != 200:
                raise FoodAPIProbeError(f'API trả HTTP {response.status}.')
            raw = response.read(1024 * 1024 + 1)
    except HTTPError as exc:
        if exc.code == 401:
            raise FoodAPIProbeError('HTTP 401: khóa API không được chấp nhận; kiểm tra/đổi khóa trên FoodAPI.') from None
        if exc.code == 403:
            raise FoodAPIProbeError('HTTP 403: gói API có thể chưa bao gồm quốc gia này. Kiểm tra quyền VN.') from None
        if exc.code == 429:
            raise FoodAPIProbeError('HTTP 429: đã vượt số lượt gọi API; thử lại sau hoặc kiểm tra hạn mức.') from None
        raise FoodAPIProbeError(f'FoodAPI trả HTTP {exc.code}; không cập nhật dữ liệu.') from None
    except (URLError, TimeoutError, socket.timeout, OSError):
        raise FoodAPIProbeError('Không kết nối được FoodAPI. Kiểm tra Internet, DNS, tường lửa.') from None
    if len(raw) > 1024 * 1024:
        raise FoodAPIProbeError('Phản hồi API vượt giới hạn an toàn 1 MB.')
    try:
        payload = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise FoodAPIProbeError('FoodAPI không trả JSON hợp lệ.') from None
    if not isinstance(payload, dict) or not isinstance(payload.get('data'), list):
        raise FoodAPIProbeError('Cấu trúc phản hồi không có mảng data như tài liệu.')
    rows = []
    for row in payload['data'][:limit]:
        if not isinstance(row, dict):
            continue
        place = row.get('place') if isinstance(row.get('place'), dict) else {}
        price = row.get('price') if isinstance(row.get('price'), dict) else {}
        item = row.get('item') if isinstance(row.get('item'), dict) else {}
        if place.get('country') != country:
            continue
        if price.get('currency') != 'VND' and country == 'VN':
            continue
        rows.append({
            'item': str(item.get('name', ''))[:160],
            'unit': str(item.get('unit', ''))[:40],
            'month': str(row.get('month', ''))[:20],
            'kind': str(row.get('kind', ''))[:32],
            'price': price.get('local'),
            'currency': str(price.get('currency', ''))[:8],
            'places': row.get('places'),
        })
    return {
        'published': str(payload.get('published', ''))[:20],
        'count': payload.get('count', len(payload['data'])),
        'rows': rows,
        'country': country,
        'food': food,
    }
