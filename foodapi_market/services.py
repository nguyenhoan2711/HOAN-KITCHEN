"""FoodAPI.net market-price sync. Not a WinMart feed.

Strict positive filtering: a search response is NOT evidence that the named
ingredient is priced (e.g. a search for 'cá' can return 'bàn chải').
Only observed VN/VND rows matching the ingredient AND carrying an explicit
unit or package quantity can be used. Never synthesise unavailable prices.
"""
import json
import os
import re
import unicodedata
from collections import Counter
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from statistics import median
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.utils import timezone
from recipes.models import Ingredient
from .models import MarketPrice, MarketPriceHistory, MarketSyncRun
from winmart_sync.services import convert_recipe_amount

API_ENDPOINT = 'https://api.foodapi.net/v1/prices/latest'
MAX_MONTH_AGE = 3
QUERY_LIMIT = 50
MAX_PAGES_PER_INGREDIENT = 2
FOOD_ALIASES = {
    'gạo': 'rice', 'trứng': 'eggs', 'trứng gà': 'eggs', 'cá': 'fish',
    'thịt bò': 'beef', 'thịt lợn': 'pork', 'thịt heo': 'pork',
    'thịt gà': 'chicken', 'sữa': 'milk', 'đường': 'sugar',
    'muối': 'salt', 'dầu ăn': 'oil', 'cà chua': 'tomato',
    'khoai tây': 'potato', 'hành tây': 'onion',
}
# Words that imply a manufactured dish containing the ingredient rather than
# the raw ingredient itself. If the INGREDIENT is that dish, exact prefix still wins.
PREPARED_PREFIXES = {
    'bánh', 'kẹo', 'nước', 'mì', 'phở', 'bún', 'cháo', 'cơm', 'chả', 'giò',
    'xúc', 'snack', 'sốt', 'kem', 'bột', 'bỏng', 'cháy', 'bánhgiò',
}


class FoodAPIError(Exception):
    pass


def normal(text):
    return unicodedata.normalize('NFC', str(text or '')).casefold().strip()


def tokens(text):
    return re.findall(r'\w+', normal(text), flags=re.UNICODE)


def matches_food(item_name, ingredient_name):
    """Accent-sensitive whole tokens, with prepared-food exclusion.

    This is deliberately conservative. 'trứng' in 'bánh giò trứng cút' is
    not evidence for the price of a raw egg; 'cá' never matches 'cà' or 'cái'.
    """
    item, target = tokens(item_name), tokens(ingredient_name)
    if not item or not target:
        return False
    matched_at = -1
    for i in range(len(item) - len(target) + 1):
        if item[i:i + len(target)] == target:
            matched_at = i
            break
    if matched_at < 0:
        return False
    if matched_at > 0 and any(t in PREPARED_PREFIXES for t in item[:matched_at]):
        return False
    # Prepared products with target at front but fundamentally different form.
    remainder = item[matched_at + len(target):]
    if remainder and remainder[0] in {'viên', 'chiên', 'rim', 'khô', 'tẩm', 'đóng', 'hộp'}:
        return False
    return True


def amount_number(value):
    try:
        n = Decimal(str(value))
        return n if n.is_finite() and n > 0 else None
    except (TypeError, InvalidOperation, ValueError):
        return None


def package_quantity(name, item_unit):
    """Price denominators must be explicit. Never assume a pack weighs 1 kg."""
    unit = normal(item_unit).strip('. ')
    title = normal(name).replace('lít', 'lit')
    if re.search(r'\b\d+\s*[x×]\s*\d+(?:[.,]\d+)?\s*(?:kg|g|ml|l|quả|trái)\b', title):
        return None  # combo is ambiguous until separately modelled
    captures = list(re.finditer(
        r'(?<![\w])(?P<num>\d+(?:[.,]\d+)?)\s*(?P<unit>kg|gram|gr|g|ml|lit|l|quả|trái|cái)\b',
        title, flags=re.UNICODE,
    ))
    if captures:
        result = captures[-1]
        n = amount_number(result.group('num').replace(',', '.'))
        u = result.group('unit')
        if n is None:
            return None
        if u == 'kg': return n * 1000, 'g'
        if u in ('gram', 'gr', 'g'): return n, 'g'
        if u in ('lit', 'l'): return n * 1000, 'ml'
        if u == 'ml': return n, 'ml'
        if u in ('quả', 'trái', 'cái'): return n, 'quả'
    direct = {'kg': (Decimal('1000'), 'g'), 'kilogram': (Decimal('1000'), 'g'),
              'g': (Decimal('1'), 'g'), 'gram': (Decimal('1'), 'g'),
              'lit': (Decimal('1000'), 'ml'), 'l': (Decimal('1000'), 'ml'),
              'ml': (Decimal('1'), 'ml'),
              'quả': (Decimal('1'), 'quả'), 'trái': (Decimal('1'), 'quả'), 'cái': (Decimal('1'), 'quả')}
    return direct.get(unit)


def observation_month(row):
    raw = str(row.get('month', '') or '')
    if not re.fullmatch(r'\d{4}-\d{2}', raw):
        return None
    try:
        y, m = map(int, raw.split('-'))
        date(y, m, 1)
    except ValueError:
        return None
    today = timezone.localdate()
    age = (today.year - y) * 12 + today.month - m
    return raw if 0 <= age <= MAX_MONTH_AGE else None


def row_candidate(row, ingredient_name):
    if not isinstance(row, dict) or row.get('kind') != 'observed':
        return None
    place, price, item = row.get('place'), row.get('price'), row.get('item')
    if not isinstance(place, dict) or not isinstance(price, dict) or not isinstance(item, dict):
        return None
    if str(place.get('country', '')).upper() != 'VN' or price.get('currency') != 'VND':
        return None
    month = observation_month(row)
    if month is None:
        return None
    item_name = str(item.get('name', '')).strip()
    if not matches_food(item_name, ingredient_name):
        return None
    p = amount_number(price.get('local'))
    pack = package_quantity(item_name, item.get('unit'))
    if p is None or pack is None:
        return None
    quantity, base_unit = pack
    if quantity <= 0:
        return None
    unit_price = p / quantity
    if unit_price <= 0 or unit_price > Decimal('100000000'):
        return None
    item_id = str(item.get('id') or '').strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', item_id):
        item_id = ''
    return {'item': item_name[:255], 'item_id': item_id, 'unit': base_unit, 'unit_price': unit_price,
            'month': month, 'package_price': p}


def preferred_unit(ingredient):
    counts = Counter()
    for unit in ingredient.recipeingredient_set.values_list('unit', flat=True):
        raw = normal(unit)
        if raw in ('g', 'gr', 'gam', 'gram', 'kg', 'mg'):
            counts['g'] += 1
        elif raw in ('ml', 'l', 'lít', 'lit'):
            counts['ml'] += 1
        elif raw in ('quả', 'trái', 'cái'):
            counts['quả'] += 1
    return counts.most_common(1)[0][0] if counts else None


def select_market_price(rows, ingredient):
    candidates = [r for row in rows if (r := row_candidate(row, ingredient.name))]
    if not candidates:
        # Giải thích đúng nguyên nhân bỏ qua thay vì quy tất cả thành 'không có hàng'.
        named = [r for r in rows if isinstance(r, dict) and isinstance(r.get('item'), dict)
                 and matches_food(r['item'].get('name', ''), ingredient.name)]
        if not named:
            return None, 'Không có hàng khớp tên nguyên liệu; kết quả FoodAPI chỉ có sản phẩm không liên quan (đã chặn).'
        valid = [r for r in named if isinstance(r.get('place'), dict) and isinstance(r.get('price'), dict)
                 and str(r['place'].get('country', '')).upper() == 'VN'
                 and r['price'].get('currency') == 'VND' and r.get('kind') == 'observed'
                 and observation_month(r)]
        if not valid:
            return None, f'{len(named)} sản phẩm đúng tên nhưng giá không phải quan sát VN/VND còn hạn.'
        no_pack = [r for r in valid if not package_quantity(r['item'].get('name', ''), r['item'].get('unit'))]
        if len(no_pack) == len(valid):
            return None, f'{len(valid)} sản phẩm đúng tên nhưng thiếu quy cách g/ml/quả để tính giá.'
        return None, 'Sản phẩm đúng tên nhưng thiếu giá hợp lệ hoặc không rõ đơn vị.'
    target_unit = preferred_unit(ingredient)
    if target_unit:
        candidates = [r for r in candidates if r['unit'] == target_unit]
    if not candidates:
        return None, 'Dữ liệu có hàng đúng tên nhưng khác đơn vị nguyên liệu công thức.'
    # Do not blend different months or g/ml/piece in a single average.
    newest = max(c['month'] for c in candidates)
    candidates = [c for c in candidates if c['month'] == newest]
    units = Counter(c['unit'] for c in candidates)
    base = target_unit or units.most_common(1)[0][0]
    candidates = [c for c in candidates if c['unit'] == base]
    unit_price = Decimal(str(median([c['unit_price'] for c in candidates]))).quantize(Decimal('.000001'))
    representative = min(candidates, key=lambda c: abs(c['unit_price'] - unit_price))
    return {
        'unit_price': unit_price, 'base_unit': base, 'month': newest,
        'item_name': representative['item'], 'item_id': representative['item_id'], 'sample_count': len(candidates),
    }, ''


def fetch_prices(*, key, food, opener=urlopen, timeout=20, limit=QUERY_LIMIT,
                 ingredient_name=None, max_pages=MAX_PAGES_PER_INGREDIENT):
    """Retrieve up to 2 FoodAPI pages. Each page consumes a provider API call.

    Continue to a second page only when the first has no eligible rows for
    this ingredient and the provider supplies a cursor. This prevents a
    broad search's first 50 irrelevant results from hiding eligible products.
    """
    if not key or not key.strip():
        raise FoodAPIError('Chưa khai báo FOODAPI_API_KEY trong .env.')
    params = {'country': 'VN', 'food': food, 'kind': 'observed',
              'limit': min(50, max(1, limit)), 'max_age': MAX_MONTH_AGE}
    rows = []
    for page_no in range(max(1, min(5, max_pages))):
        request = Request(API_ENDPOINT + '?' + urlencode(params), headers={
            'Authorization': 'Bearer ' + key.strip(),
            'Accept': 'application/json',
            'User-Agent': 'HOAN-KITCHEN-StudentProject-FoodAPI/1.0',
        })
        try:
            with opener(request, timeout=timeout) as response:
                if response.status != 200:
                    raise FoodAPIError(f'HTTP {response.status} từ FoodAPI.')
                raw = response.read(2 * 1024 * 1024 + 1)
        except HTTPError as exc:
            if exc.code == 401: raise FoodAPIError('HTTP 401: cần cấp lại khóa FoodAPI.') from None
            if exc.code == 403: raise FoodAPIError('HTTP 403: tài khoản không có quyền truy cập dữ liệu VN.') from None
            if exc.code == 429: raise FoodAPIError('HTTP 429: hết hạn mức API; dừng đồng bộ để giữ dữ liệu.') from None
            raise FoodAPIError(f'HTTP {exc.code} từ FoodAPI.') from None
        except (TimeoutError, URLError, OSError):
            raise FoodAPIError('FoodAPI không kết nối được; giữ nguyên giá cũ.') from None
        if len(raw) > 2 * 1024 * 1024:
            raise FoodAPIError('Phản hồi FoodAPI quá lớn.')
        try:
            payload = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            raise FoodAPIError('FoodAPI trả dữ liệu JSON không hợp lệ.') from None
        if not isinstance(payload, dict) or not isinstance(payload.get('data'), list):
            raise FoodAPIError('FoodAPI thiếu mảng data trong phản hồi.')
        rows.extend(payload['data'])
        if ingredient_name and any(row_candidate(row, ingredient_name) for row in rows):
            break
        next_cursor = payload.get('next')
        if not isinstance(next_cursor, str) or not next_cursor or len(next_cursor) > 250:
            break
        params['cursor'] = next_cursor
    return rows


def sync_market(*, key=None, limit=None, ingredient_query=None, deep_search=False, dry_run=False, stdout=None, fetcher=fetch_prices):
    """Only touches foodapi_market tables, never recipes/users/WinMart tables."""
    key = os.getenv('FOODAPI_API_KEY', '') if key is None else key
    if not key.strip():
        raise FoodAPIError('Thiếu FOODAPI_API_KEY trong .env.')
    if deep_search and not ingredient_query:
        raise FoodAPIError("--deep-search chỉ dùng kèm --ingredient để tránh tốn hạn mức API.")
    stats = {'checked': 0, 'matched': 0, 'skipped': 0, 'errors': 0}
    issues = []
    run = None if dry_run else MarketSyncRun.objects.create()
    # Xử lý các nguyên liệu ít được kiểm tra gần đây nhất trước; với --limit
    # sẽ tự luân chuyển qua toàn bộ danh sách, không lặp 20 hàng đầu mỗi ngày.
    ingredients = Ingredient.objects.order_by('market_price__checked_at', 'pk')
    if ingredient_query:
        # Lọc trong Python để tránh MySQL collation gộp cá/cà; không dùng so khớp mơ hồ.
        needle = normal(ingredient_query)
        ids = [obj.pk for obj in Ingredient.objects.only('pk', 'name')
               if needle in normal(obj.name)]
        ingredients = ingredients.filter(pk__in=ids)
        if not ids:
            raise FoodAPIError('Không tìm thấy nguyên liệu có tên khớp: ' + ingredient_query[:80])
    if limit is not None:
        ingredients = ingredients[:max(1, limit)]
    try:
        for ingredient in ingredients:
            stats['checked'] += 1
            try:
                rows = fetcher(key=key, food=ingredient.name, ingredient_name=ingredient.name, max_pages=(4 if deep_search else 2))
                selected, message = select_market_price(rows, ingredient)
                if not selected and FOOD_ALIASES.get(normal(ingredient.name)):
                    rows = fetcher(key=key, food=FOOD_ALIASES[normal(ingredient.name)], ingredient_name=ingredient.name, max_pages=(4 if deep_search else 2))
                    selected, message = select_market_price(rows, ingredient)
                if selected:
                    stats['matched'] += 1
                    if stdout:
                        stdout.write(f"[OK] {ingredient.name}: {selected['unit_price']} VND/{selected['base_unit']} ({selected['month']}; {selected['sample_count']} mẫu)")
                    if not dry_run:
                        link, _ = MarketPrice.objects.get_or_create(ingredient=ingredient)
                        link.status = 'ok'
                        link.item_name = selected['item_name']
                        link.source_item_id = selected['item_id']
                        link.unit_price = selected['unit_price']
                        link.base_unit = selected['base_unit']
                        link.observed_month = selected['month']
                        link.sample_count = selected['sample_count']
                        link.checked_at = timezone.now()
                        link.details = f"Trung vị {selected['sample_count']} hàng quan sát tháng {selected['month']}; không phải giá WinMart."
                        link.save()
                        MarketPriceHistory.objects.get_or_create(
                            price=link, observed_month=selected['month'],
                            base_unit=selected['base_unit'], unit_price=selected['unit_price'],
                            defaults={'sample_count': selected['sample_count'],
                                      'representative_item': selected['item_name']},
                        )
                else:
                    stats['skipped'] += 1
                    issues.append(f'{ingredient.name}: {message}')
                    if stdout: stdout.write(f'[BỎ QUA] {ingredient.name}: {message}')
                    if not dry_run:
                        link, _ = MarketPrice.objects.get_or_create(ingredient=ingredient)
                        link.status = 'unmatched'
                        link.checked_at = timezone.now()
                        link.details = message[:350]
                        link.save(update_fields=['status', 'checked_at', 'details'])
            except FoodAPIError as exc:
                stats['errors'] += 1
                issues.append(f'{ingredient.name}: {exc}')
                if stdout: stdout.write(f'[LỖI] {ingredient.name}: {exc}')
                if not dry_run:
                    link, _ = MarketPrice.objects.get_or_create(ingredient=ingredient)
                    link.status = 'error'
                    link.checked_at = timezone.now()
                    link.details = str(exc)[:350]
                    link.save(update_fields=['status', 'checked_at', 'details'])
                if '401' in str(exc) or '403' in str(exc) or '429' in str(exc):
                    break
    finally:
        if run is not None:
            run.checked, run.matched, run.skipped, run.errors = (
                stats['checked'], stats['matched'], stats['skipped'], stats['errors'])
            run.report = '\n'.join(issues)[:12000]
            run.finished_at = timezone.now()
            run.save()
    return stats


def recipe_market_rows(recipe):
    """Market costs per original recipe; displayed costs scale by servings JS."""
    items = list(recipe.items.select_related('ingredient').all())
    prices = {p.ingredient_id: p for p in MarketPrice.objects.filter(
        ingredient_id__in=[i.ingredient_id for i in items], status='ok'
    )}
    now = timezone.localdate()
    rows, count, total = [], 0, Decimal('0')
    for item in items:
        price = prices.get(item.ingredient_id)
        valid = False
        if price and price.unit_price is not None:
            try:
                y, m = (int(i) for i in price.observed_month.split('-'))
                age = (now.year - y) * 12 + now.month - m
                valid = 0 <= age <= MAX_MONTH_AGE
            except (ValueError, TypeError):
                pass
        amount = convert_recipe_amount(item.amount, item.unit, price.base_unit) if valid else None
        cost = (amount * price.unit_price).quantize(Decimal('.01'), rounding=ROUND_HALF_UP) if amount is not None else None
        rows.append({'ingredient': item.ingredient, 'amount': item.amount, 'unit': item.unit,
                     'price_total': cost, 'market_source': 'FoodAPI' if cost is not None else '',
                     'observed_month': price.observed_month if cost is not None else ''})
        if cost is not None:
            count += 1
            total += cost
    return {'price_items': rows, 'market_priced': count, 'market_total': len(rows),
            'market_partial_cost': total, 'market_complete': bool(rows) and count == len(rows)}


def fetch_item_details(item_id, *, key=None, opener=urlopen, timeout=12):
    """Lấy 1 sản phẩm từ endpoint có tài liệu của FoodAPI, chỉ phía server."""
    from django.core.cache import cache
    from urllib.parse import quote
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', str(item_id or '')):
        raise FoodAPIError('ID FoodAPI không hợp lệ.')
    key = os.getenv('FOODAPI_API_KEY', '') if key is None else key
    if not key.strip():
        raise FoodAPIError('Chưa cấu hình khóa FoodAPI.')
    cache_key = 'foodapi_item_detail_' + item_id
    if opener is urlopen:
        cached = cache.get(cache_key)
        if isinstance(cached, dict):
            return cached
    url = 'https://api.foodapi.net/v1/items/' + quote(item_id, safe='')
    req = Request(url, headers={'Authorization': 'Bearer ' + key.strip(),
                                'Accept': 'application/json', 'User-Agent': 'HOAN-KITCHEN/1.0'})
    try:
        with opener(req, timeout=timeout) as response:
            if response.status != 200:
                raise FoodAPIError(f'FoodAPI trả HTTP {response.status}.')
            raw = response.read(256 * 1024 + 1)
    except HTTPError as exc:
        raise FoodAPIError(f'FoodAPI trả HTTP {exc.code}; không ảnh hưởng giá đã lưu.') from None
    except (URLError, TimeoutError, OSError):
        raise FoodAPIError('Không truy cập được chi tiết FoodAPI; giá đã lưu vẫn giữ nguyên.') from None
    if len(raw) > 256 * 1024:
        raise FoodAPIError('Dữ liệu chi tiết quá lớn.')
    try:
        obj = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise FoodAPIError('Dữ liệu chi tiết không hợp lệ.') from None
    if not isinstance(obj, dict):
        raise FoodAPIError('Dữ liệu chi tiết không đúng cấu trúc.')
    if opener is urlopen:
        cache.set(cache_key, obj, 86400)
    return obj
