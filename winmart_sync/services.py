"""WinMart shelf prices via the independently operated DuLieu.dev Pro API.

Only source-data observations are stored. No fallback to invented WinMart prices.
If the API is missing/stale, the existing observed price is preserved and clearly marked.
"""
import json
import os
import re
import unicodedata
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

from django.utils import timezone
from recipes.models import Ingredient
from .models import WinmartPrice, WinmartPriceHistory, WinmartSyncRun

API_HOST = 'https://dulieu.dev'
SOURCE_STORE = 'winmart'
MAX_STALE_DAYS = 2


class PriceProviderError(Exception):
    pass


def api_get(path, *, params=None, key=None):
    key = key or os.getenv('DULIEU_API_KEY', '')
    if not key:
        raise PriceProviderError('Thiếu DULIEU_API_KEY (dữ liệu giá thực phẩm thuộc gói Pro).')
    url = f'{API_HOST}{path}'
    if params:
        url += '?' + urlencode(params)
    request = Request(url, headers={'Authorization': f'Bearer {key}', 'Accept': 'application/json',
                                    'User-Agent': 'HoanKitchenPriceSync/1.0'})
    try:
        with urlopen(request, timeout=20) as response:
            payload = json.load(response)
    except HTTPError as exc:
        if exc.code in (401, 403):
            raise PriceProviderError('API từ chối khóa hoặc gói tài khoản chưa cho phép truy cập giá thực phẩm (Pro).') from exc
        if exc.code == 429:
            raise PriceProviderError('API đã hết hạn mức, giữ nguyên giá đã cập nhật trước.') from exc
        raise PriceProviderError(f'API trả lỗi HTTP {exc.code}.') from exc
    except (URLError, TimeoutError, json.JSONDecodeError, ValueError) as exc:
        raise PriceProviderError('Không lấy được dữ liệu giá, giữ nguyên dữ liệu cũ.') from exc
    if not isinstance(payload, dict) or not isinstance(payload.get('data'), (list, dict)):
        raise PriceProviderError('API trả dữ liệu không đúng cấu trúc.')
    return payload['data']


def normalize(value):
    """Accent-sensitive: cá and cà must not be confused."""
    return unicodedata.normalize('NFC', str(value or '')).casefold().strip()


def product_matches(name, ingredient_name):
    tokens = re.findall(r'\w+', normalize(ingredient_name), re.UNICODE)
    if not tokens:
        return False
    haystack = normalize(name)
    return all(re.search(r'(?<!\w)' + re.escape(token) + r'(?!\w)', haystack) for token in tokens)


def safe_auto_product_name(product_name, ingredient_name):
    """Do not auto-map processed cuts/types to a generic ingredient."""
    product, ingredient = normalize(product_name), normalize(ingredient_name)
    if not product.startswith(ingredient):
        return False
    rest = product[len(ingredient):]
    if rest and rest[0].isalnum():
        return False
    rest = re.sub(r'\d+(?:[.,]\d+)?', ' ', rest)
    tokens = re.findall(r'\w+', rest, re.UNICODE)
    safe = {'tươi', 'sạch', 'khay', 'gói', 'túi', 'loại', 'g', 'kg', 'ml', 'l',
            'lit', 'lít', 'quả', 'cái', 'trái', 'hộp'}
    return all(token in safe for token in tokens)


def number(value):
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount <= 0:
            return None
        return amount
    except (TypeError, ValueError, InvalidOperation):
        return None


def parse_package(product_name):
    """Parse only explicit package quantities; do not guess weight of a fruit/egg."""
    name = normalize(product_name).replace('lít', 'lit')
    matches = list(re.finditer(r'(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|gram|gr|g|ml|lit|l|quả|trái|cái)\b', name))
    if not matches:
        return None
    match = matches[-1]
    amount = number(match.group(1).replace(',', '.'))
    if amount is None:
        return None
    unit = match.group(2)
    if unit == 'kg': return amount * 1000, 'g'
    if unit in ('g', 'gr', 'gram'): return amount, 'g'
    if unit in ('lit', 'l'): return amount * 1000, 'ml'
    if unit == 'ml': return amount, 'ml'
    if unit in ('quả', 'trái', 'cái'): return amount, 'quả'
    return None


def extract_price(row):
    """Return per g/ml/piece price only when provider supplies a unit rate or explicit pack size."""
    retail = number(row.get('price'))
    if retail is None:
        return None
    per_kg = number(row.get('unit_price_per_kg'))
    per_l = number(row.get('unit_price_per_l'))
    if per_kg is not None:
        per_unit, unit = per_kg / Decimal('1000'), 'g'
    elif per_l is not None:
        per_unit, unit = per_l / Decimal('1000'), 'ml'
    else:
        pack = parse_package(row.get('name', ''))
        if pack is None:
            return None
        quantity, unit = pack
        per_unit = retail / quantity
    if not per_unit.is_finite() or per_unit <= 0:
        return None
    return (retail, (retail / per_unit).quantize(Decimal('.001')), unit,
            per_unit.quantize(Decimal('.000001')))


def parse_observed(row):
    try:
        return date.fromisoformat(str(row['date'])[:10])
    except (TypeError, ValueError, KeyError):
        return None


def choose_row(rows, link, ingredient):
    valid = [r for r in rows if isinstance(r, dict) and normalize(r.get('store', SOURCE_STORE)) == SOURCE_STORE
             and r.get('in_stock') is not False and number(r.get('price')) is not None and extract_price(r) is not None and parse_observed(r) is not None]
    if link.source_product_id:
        selected = [r for r in valid if str(r.get('source_id', '')) == link.source_product_id]
        return (selected[0], None) if len(selected) == 1 else (None, 'Mã SKU được ghép không còn trong kết quả nguồn.')
    # Only commit a uniquely identified product. Generic ingredient searches often return many items.
    matching = [r for r in valid if product_matches(r.get('name', ''), ingredient.name)
                and safe_auto_product_name(r.get('name', ''), ingredient.name)]
    if len(matching) == 1:
        return matching[0], None
    if len(matching) > 1:
        return None, f'Có {len(matching)} sản phẩm gần giống; hãy ghép một SKU trong Django Admin một lần.'
    return None, 'Không có sản phẩm có quy cách g/ml/quả xác định, hoặc không khớp tên nguyên liệu.'


def save_row(link, row, *, allow_stale=False):
    observed = parse_observed(row)
    if observed is None:
        link.status, link.message = 'unavailable', 'Nguồn không có ngày ghi nhận.'
        link.checked_at = timezone.now()
        link.save(update_fields=['status', 'message', 'checked_at'])
        return False
    age = (timezone.localdate() - observed).days
    if (age > MAX_STALE_DAYS or age < 0) and not allow_stale:
        link.status = 'stale'
        link.message = f'Giá nguồn ngày {observed.isoformat()} đã quá cũ, không ghi đè.'
        link.checked_at = timezone.now()
        link.save(update_fields=['status', 'message', 'checked_at'])
        return False
    price = extract_price(row)
    if price is None:
        return False
    retail, pack_qty, unit, per_unit = price
    source_id = str(row.get('source_id', '')).strip()
    if not source_id:
        link.status, link.message = 'unavailable', 'Nguồn thiếu mã sản phẩm để theo dõi lịch sử.'
        link.save(update_fields=['status', 'message'])
        return False
    link.source_product_id = source_id
    link.product_name = str(row.get('name', ''))[:255]
    link.package_price = retail
    link.package_quantity = pack_qty
    link.base_unit = unit
    link.unit_price = per_unit
    link.observed_on = observed
    link.checked_at = timezone.now()
    link.status = 'ok' if 0 <= age <= MAX_STALE_DAYS else 'stale'
    link.message = '' if 0 <= age <= MAX_STALE_DAYS else 'Dữ liệu nguồn không thuộc khoảng hiện tại (cho phép lưu theo tùy chọn).'
    link.save()
    # One history row per observed day / product / price; reruns are idempotent.
    lookup = dict(price_link=link, source_product_id=source_id, observed_on=observed,
                  package_price=retail)
    if not WinmartPriceHistory.objects.filter(**lookup).exists():
        WinmartPriceHistory.objects.create(**lookup, product_name=link.product_name,
                                           base_unit=unit, unit_price=per_unit)
    return True


def sync_prices(*, limit=None, allow_stale=False, stdout=None):
    """Sync published ingredients; preserve all old data on provider/matching errors."""
    if not os.getenv('DULIEU_API_KEY', '').strip():
        raise PriceProviderError('Chưa cấu hình DULIEU_API_KEY gói Pro. Chưa thể tự lấy giá WinMart.')
    run = WinmartSyncRun.objects.create()
    stats = {'matched': 0, 'skipped': 0, 'errors': 0}
    details = []
    ingredients = Ingredient.objects.order_by('pk')
    if limit:
        ingredients = ingredients[:limit]
    try:
        freshness = api_get('/api/groceries/freshness')
        win = next((r for r in freshness if isinstance(r, dict) and normalize(r.get('store')) == SOURCE_STORE), None)
        if not win or win.get('stale') is True or int(win.get('days_stale', 0)) > MAX_STALE_DAYS:
            raise PriceProviderError('Dữ liệu WinMart của nhà cung cấp không mới; không đồng bộ giá cũ.')
        for ingredient in ingredients:
            link, _ = WinmartPrice.objects.get_or_create(ingredient=ingredient)
            query = (link.search_term or link.product_name or ingredient.name).strip()
            try:
                rows = api_get('/api/groceries/search', params={'q': query, 'store': SOURCE_STORE, 'limit': 100})
                row, message = choose_row(rows, link, ingredient)
                if row is None:
                    link.status = 'ambiguous' if message and 'gần giống' in message else 'unavailable'
                    link.message = message or 'Chưa có sản phẩm phù hợp.'
                    link.checked_at = timezone.now()
                    link.save(update_fields=['status', 'message', 'checked_at'])
                    stats['skipped'] += 1
                    details.append(f'{ingredient.name}: {message}')
                elif save_row(link, row, allow_stale=allow_stale):
                    stats['matched'] += 1
                else:
                    stats['skipped'] += 1
            except PriceProviderError as exc:
                stats['errors'] += 1
                link.status = 'error'
                link.message = str(exc)[:350]
                link.checked_at = timezone.now()
                link.save(update_fields=['status', 'message', 'checked_at'])
                details.append(f'{ingredient.name}: {exc}')
                # Authentication/rate-limit errors should abort, not consume more requests.
                if 'từ chối' in str(exc) or 'hạn mức' in str(exc):
                    raise
    except PriceProviderError as exc:
        details.append(str(exc))
        if stdout:
            stdout.write(str(exc))
        raise
    finally:
        run.matched, run.skipped, run.errors = stats['matched'], stats['skipped'], stats['errors']
        run.completed_at = timezone.now()
        run.message = '\n'.join(details)[:12000]
        run.save()
    return stats


def convert_recipe_amount(amount, unit, base_unit):
    v = number(amount)
    if v is None:
        return None
    u = normalize(unit).strip(' .')
    if base_unit == 'g':
        if u in ('g', 'gr', 'gam', 'gram'): return v
        if u in ('kg',): return v * 1000
        if u in ('mg',): return v / 1000
    if base_unit == 'ml':
        if u in ('ml',): return v
        if u in ('l', 'lit', 'lít'): return v * 1000
    if base_unit == 'quả':
        if u in ('quả', 'trái', 'cái'): return v
    return None


def recipe_price_rows(recipe):
    """Return ingredient rows with per-recipe-base cost; no guessed per-fruit weight."""
    today = timezone.localdate()
    rows = []
    priced = 0
    total = Decimal('0')
    for item in recipe.items.all():
        link = WinmartPrice.objects.filter(ingredient_id=item.ingredient_id, status='ok').first()
        amount = convert_recipe_amount(item.amount, item.unit, link.base_unit) if link else None
        ready = (link and amount is not None and link.observed_on and
                 timedelta(0) <= today - link.observed_on <= timedelta(days=MAX_STALE_DAYS))
        cost = ((amount * link.unit_price).quantize(Decimal('.01')) if ready else None)
        rows.append({'ingredient': item.ingredient, 'amount': item.amount, 'unit': item.unit,
                     'price_total': cost, 'winmart_name': link.product_name if ready else '',
                     'observed_on': link.observed_on if ready else None})
        if cost is not None:
            priced += 1
            total += cost
    return {'price_items': rows, 'winmart_priced': priced, 'winmart_total': len(rows),
            'winmart_partial_cost': total, 'winmart_complete': priced == len(rows) and bool(rows)}
