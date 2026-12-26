"""Bếp AI có dẫn nguồn từ MySQL: tra cứu công thức, nguyên liệu, giá thị trường và dữ liệu người dùng thực tế.

Ưu tiên truy vấn trực tiếp MySQL qua Django ORM với đối chiếu chính xác dấu tiếng Việt;
nếu có OPENAI_API_KEY sẽ dùng thêm mô hình ngôn ngữ để diễn đạt tự nhiên nhưng chỉ bám sát dữ liệu MySQL.
"""
import logging
import os
import re
import unicodedata
from decimal import Decimal

from django.db.models import Avg, Count, Q
from django.utils import timezone

from foodapi_market.models import MarketPrice
from foodapi_market.services import recipe_market_rows
from recipes.models import Category, Favorite, Ingredient, Recipe

logger = logging.getLogger(__name__)


def norm(value):
    text = unicodedata.normalize('NFD', str(value or '').casefold()).replace('đ', 'd')
    return re.sub(r'\s+', ' ', ''.join(c for c in text if unicodedata.category(c) != 'Mn')).strip()


def exact_text(value):
    return unicodedata.normalize('NFC', str(value or '').casefold()).strip()


def words(value):
    return re.findall(r'[^\W_]+', exact_text(value), flags=re.UNICODE)


def has_phrase(text, phrase):
    term = words(phrase)
    target = words(text)
    return bool(term) and any(target[i:i + len(term)] == term for i in range(len(target) - len(term) + 1))


def has_all_words(text, phrase_words):
    target = set(words(text))
    return bool(phrase_words) and all(w in target for w in phrase_words)


# Loại ngữ pháp hỏi, giữ nguyên các tên nguyên liệu 2 ký tự như cá, mì, bò, gà.
STOP_WORDS = set(
    'tôi mình bạn em anh chị có muốn đang tìm giúp cho hãy với và thì là của nấu làm món ăn gì nào nên từ còn chỉ những như thế này kia để được trong về xin một vài cách công thức hướng dẫn chuẩn bị nguyên liệu nhà ở tủ lạnh bao nhiêu khoảng cần phải không quá dưới tiết kiệm dễ nhanh phút giờ tiền giá chi phí ngân sách gợi ý đề xuất đơn giản hôm nay thực đơn thị trường tham khảo mua bán hết tầm trên loại vị theo'.split()
)

DETAIL_MARKERS = (
    'cach lam', 'cach nau', 'huong dan', 'cong thuc', 'cac buoc',
    'nguyen lieu', 'can gi', 'chuan bi',
    'bao nhieu phut', 'thoi gian', 'bao lau',
    'chi phi', 'gia tien', 'ngan sach', 'bao nhieu tien',
)
INSTRUCT_MARKERS = ('cach lam', 'cach nau', 'huong dan', 'cong thuc', 'cac buoc')
PRICE_MARKERS = (
    'gia thi truong', 'gia nguyen lieu', 'gia bao nhieu', 'bao nhieu tien',
    'gia ca ', 'gia thit', 'gia rau', 'gia trung', 'chi phi', 'ngan sach',
)

# Cụm từ ghép tiếng Việt thường gặp để tránh tách "thịt bò" thành "thịt" (trùng "thịt băm").
BUILTIN_COMPOUNDS = (
    'thịt bò', 'thịt heo', 'thịt lợn', 'thịt gà', 'thịt băm', 'thịt ba chỉ',
    'sườn non', 'sườn heo', 'cánh gà', 'ức gà', 'chân gà',
    'cá basa', 'cá lóc', 'cá thu', 'cá hồi', 'cá chép', 'cá diêu hồng',
    'tôm sú', 'tôm tươi', 'mực tươi', 'bạch tuộc',
    'cà chua', 'cà rốt', 'khoai tây', 'khoai lang', 'bí đỏ', 'bí xanh', 'bí đao',
    'rau muống', 'rau ngót', 'rau đay', 'bông cải xanh', 'bông cải', 'cải bó xôi',
    'đậu hũ', 'đậu phụ', 'hành tím', 'hành tây', 'hành lá', 'nước mắm', 'nước dừa',
    'hạt sen', 'bánh mì', 'bánh phở', 'bún tươi', 'bắp bò', 'bắp ngọt', 'bột gạo',
    'trứng gà', 'trứng vịt', 'trứng cút', 'miền bắc', 'miền trung', 'miền nam',
)


def _format_amount(amount):
    try:
        dec = Decimal(amount)
        if dec == dec.to_integral_value():
            return str(int(dec))
        return f'{float(dec):g}'
    except Exception:
        return str(amount)


def _recipe_sources(items):
    return [{'title': r.title, 'url': r.get_absolute_url()} for r in items]


def _allergy_answer(query):
    mentioned = [
        t for t in ('cá', 'tôm', 'cua', 'trứng', 'sữa', 'đậu phộng', 'lạc', 'bột mì', 'gluten', 'đậu nành')
        if has_phrase(query, t)
    ]
    text = (
        'Nếu bạn bị dị ứng thực phẩm, hãy tránh đúng thành phần gây dị ứng; kiểm tra nhãn, '
        'nước dùng, gia vị và nguy cơ nhiễm chéo. HOAN KITCHEN không thể xác nhận món ăn '
        'an toàn chỉ dựa vào tên hoặc công thức lưu trên website.'
    )
    if mentioned:
        text += ' Thành phần bạn nêu: ' + ', '.join(mentioned) + '.'
    return {
        'answer': text + ' Nếu từng phản ứng nặng hoặc chưa rõ dị nguyên, hãy tham khảo bác sĩ trước khi thử món mới.',
        'sources': [],
        'mode': 'allergy-safety',
    }


def _constraints(query):
    query_fold = norm(query)
    raw = exact_text(query)
    minutes = None
    budget = None

    m = re.search(r'(?:dưới|không quá|tối đa|trong|tầm)\s*(\d{1,3})\s*phút', raw)
    if m:
        minutes = int(m.group(1))

    b = re.search(r'(?:dưới|không quá|tối đa|tầm|khoảng)\s*(\d{1,9}(?:[.,]\d{3})?)\s*(k|nghìn|ngàn|đồng|vnđ|đ)?\b', raw)
    if b and (b.group(2) or any(w in query_fold for w in ('tien', 'gia', 'ngan sach', 'chi phi', 're'))):
        value = int(re.sub(r'[.,]', '', b.group(1)))
        budget = value * 1000 if b.group(2) in ('k', 'nghìn', 'ngàn') else value

    diet = None
    if has_phrase(query, 'ăn chay') or has_phrase(query, 'món chay') or has_phrase(query, 'chay'):
        diet = 'vegetarian'
    elif has_phrase(query, 'giàu đạm') or has_phrase(query, 'nhiều đạm'):
        diet = 'high_protein'
    elif has_phrase(query, 'thanh đạm') or has_phrase(query, 'nhẹ bụng'):
        diet = 'light'

    difficulty = None
    if has_phrase(query, 'dễ làm') or has_phrase(query, 'món dễ') or has_phrase(query, 'đơn giản'):
        difficulty = 'easy'
    elif has_phrase(query, 'trung bình'):
        difficulty = 'medium'
    elif has_phrase(query, 'nâng cao') or has_phrase(query, 'cầu kỳ'):
        difficulty = 'hard'

    season = None
    if has_phrase(query, 'mùa xuân'):
        season = 'spring'
    elif has_phrase(query, 'mùa hè') or has_phrase(query, 'mùa hạ') or has_phrase(query, 'trời nóng'):
        season = 'summer'
    elif has_phrase(query, 'mùa thu'):
        season = 'autumn'
    elif has_phrase(query, 'mùa đông') or has_phrase(query, 'trời lạnh'):
        season = 'winter'

    region = None
    if has_phrase(query, 'miền bắc') or has_phrase(query, 'vị bắc'):
        region = 'Miền Bắc'
    elif has_phrase(query, 'miền trung') or has_phrase(query, 'vị trung'):
        region = 'Miền Trung'
    elif has_phrase(query, 'miền nam') or has_phrase(query, 'vị nam'):
        region = 'Miền Nam'

    return {
        'minutes': minutes,
        'budget': budget,
        'diet': diet,
        'difficulty': difficulty,
        'season': season,
        'region': region,
    }


def _describe_recipe(recipe, question):
    rows = list(recipe.items.all())
    ingredients = ', '.join(f'{r.ingredient.name} {_format_amount(r.amount)} {r.unit}' for r in rows)
    steps = '; '.join(f'Bước {r.number}: {r.instruction}' for r in recipe.steps.all())
    prefix = 'Đây là công thức DEMO chưa được kiểm nghiệm. ' if recipe.slug.startswith('v8-demo-') else ''
    q = norm(question)

    if any(s in q for s in ('nguyen lieu', 'can gi', 'chuan bi')):
        message = f'Nguyên liệu cho {recipe.title} ({recipe.servings} khẩu phần): ' + (ingredients or 'Chưa nhập nguyên liệu.')
    elif any(s in q for s in ('bao nhieu phut', 'thoi gian', 'bao lau')):
        message = f'{recipe.title}: thời gian dự kiến {recipe.minutes} phút (độ khó: {recipe.get_difficulty_display()}, vùng miền: {recipe.region}).'
    elif any(s in q for s in ('chi phi', 'gia tien', 'ngan sach', 'bao nhieu tien')):
        market = recipe_market_rows(recipe)
        lines = [
            f'Ngân sách công thức lưu sẵn của {recipe.title}: {recipe.budget:,} ₫ cho {recipe.servings} khẩu phần.'
        ]
        if market['market_priced'] > 0:
            priced_list = [
                f"{item['ingredient'].name}: {item['price_total']:,.0f} ₫"
                for item in market['price_items']
                if item['price_total'] is not None
            ]
            lines.append(
                f"Giá thị trường FoodAPI trong MySQL ({market['market_priced']}/{market['market_total']} nguyên liệu): "
                f"tạm tính {market['market_partial_cost']:,.0f} ₫ ({', '.join(priced_list)})."
            )
        else:
            lines.append('Chưa có giá thị trường FoodAPI khớp đủ cho các nguyên liệu của món này; ngân sách trên là ước tính lưu cùng công thức.')
        message = '\n'.join(lines)
    else:
        message = f'Cách nấu {recipe.title} ({recipe.minutes} phút, {recipe.servings} khẩu phần): ' + (
            steps or 'Chưa có các bước chế biến chi tiết.'
        )
        if ingredients:
            message += '\nNguyên liệu: ' + ingredients + '.'
    return {'answer': prefix + message, 'sources': _recipe_sources([recipe]), 'mode': 'recipe-data'}


def _format_market_price(mp):
    if mp.status == 'ok' and mp.unit_price is not None:
        up = mp.unit_price
        if mp.base_unit == 'g':
            per_kg = up * Decimal('1000')
            price_str = f'{float(up):g} ₫/g (~{per_kg:,.0f} ₫/kg)'
        elif mp.base_unit == 'ml':
            per_l = up * Decimal('1000')
            price_str = f'{float(up):g} ₫/ml (~{per_l:,.0f} ₫/lít)'
        else:
            price_str = f'{up:,.0f} ₫/{mp.base_unit}'
        detail = f' (mẫu: {mp.item_name}, tháng {mp.observed_month}, {mp.sample_count} mẫu)' if mp.item_name else ''
        return f'• {mp.ingredient.name}: {price_str}{detail}'
    reason = f' — {mp.details}' if mp.details else ''
    return f'• {mp.ingredient.name}: {mp.get_status_display()}{reason}'


def _known_phrases_from_db():
    """Tải cụm từ nguyên liệu và danh mục từ MySQL để tách từ khóa ghép chính xác."""
    phrases = set(BUILTIN_COMPOUNDS)
    for name in Ingredient.objects.values_list('name', flat=True):
        if len(words(name)) >= 2:
            phrases.add(exact_text(name))
    for name in Category.objects.values_list('name', flat=True):
        if len(words(name)) >= 2:
            phrases.add(exact_text(name))
    return sorted(phrases, key=lambda p: len(words(p)), reverse=True)


def _extract_concepts(query, constraints):
    """Tách khái niệm tìm kiếm: ưu tiên cụm nguyên liệu/danh mục ghép trước từ đơn."""
    raw = exact_text(query)
    phrases = _known_phrases_from_db()

    # Bỏ các cụm từ ràng buộc đã được xử lý ở bước lọc SQL.
    cleaned_raw = raw
    if constraints['region']:
        cleaned_raw = re.sub(r'\b(?:miền|vị)\s+(?:bắc|trung|nam)\b', ' ', cleaned_raw)
    if constraints['season']:
        cleaned_raw = re.sub(r'\bmùa\s+(?:xuân|hè|hạ|thu|đông)\b|\btrời\s+(?:nóng|lạnh)\b', ' ', cleaned_raw)
    if constraints['difficulty']:
        cleaned_raw = re.sub(r'\bdễ làm\b|\bmón dễ\b|\bđơn giản\b|\btrung bình\b|\bnâng cao\b|\bcầu kỳ\b', ' ', cleaned_raw)

    concepts = []
    remaining_tokens = words(cleaned_raw)

    # Tìm cụm ghép xuất hiện nguyên vẹn trong câu hỏi và loại token đã ghép khỏi remaining_tokens.
    for phrase in phrases:
        p_words = words(phrase)
        if not p_words or len(p_words) < 2:
            continue
        # Không xem các từ dừng thuần túy là cụm nguyên liệu.
        if all(w in STOP_WORDS for w in p_words):
            continue
        for i in range(len(remaining_tokens) - len(p_words) + 1):
            if remaining_tokens[i:i + len(p_words)] == p_words:
                concepts.append(phrase)
                remaining_tokens = remaining_tokens[:i] + remaining_tokens[i + len(p_words):]
                break

    single_tokens = [t for t in remaining_tokens if t not in STOP_WORDS and not any(ch.isdigit() for ch in t)]
    if constraints['minutes'] is not None:
        single_tokens = [t for t in single_tokens if t not in ('phút', 'tối', 'đa', 'dưới', 'trong')]
    if constraints['budget'] is not None:
        single_tokens = [t for t in single_tokens if t not in ('k', 'nghìn', 'ngàn', 'đ', 'vnđ', 'đồng')]
    if constraints['diet']:
        single_tokens = [t for t in single_tokens if t not in ('chay', 'ăn', 'đạm', 'giàu', 'nhiều', 'thanh')]

    for tok in single_tokens:
        if tok not in concepts:
            concepts.append(tok)
    return concepts[:10]


def _match_recipe_titles(raw, query_fold, recipes):
    """Tìm công thức khớp tên món chính xác hoặc theo cụm tên món sau động từ hướng dẫn."""
    exact_titles = [r for r in recipes if has_phrase(raw, r.title)]
    if exact_titles:
        # Nếu nhiều bản ghi có cùng tiêu đề chuẩn hóa, ưu tiên bản có nhiều bước/chi tiết hơn.
        best_len = max(len(words(r.title)) for r in exact_titles)
        top_exact = [r for r in exact_titles if len(words(r.title)) == best_len]
        return top_exact, True

    # Hỗ trợ dạng câu hỏi rút gọn như "Cách làm phở bò" cho món "Phở bò Hà Nội".
    stripped = raw
    for prefix in (
        'cách làm', 'cách nấu', 'hướng dẫn làm', 'hướng dẫn nấu', 'hướng dẫn',
        'công thức làm', 'công thức nấu', 'công thức', 'các bước làm', 'các bước nấu',
        'nguyên liệu làm', 'nguyên liệu nấu', 'nguyên liệu của', 'nguyên liệu món', 'nguyên liệu',
        'chi phí làm', 'chi phí nấu', 'chi phí món', 'chi phí',
        'ngân sách món', 'ngân sách', 'thời gian nấu', 'món',
    ):
        stripped = re.sub(r'\b' + re.escape(prefix) + r'\b', ' ', stripped)
    dish_words = [w for w in words(stripped) if w not in STOP_WORDS and not any(ch.isdigit() for ch in w)]
    if len(dish_words) >= 2:
        dish_phrase = ' '.join(dish_words)
        partial = [
            r for r in recipes
            if has_phrase(r.title, dish_phrase) or has_all_words(r.title, dish_words)
        ]
        if partial:
            return partial, False
    return [], False


def _pick_best_recipe(candidates):
    """Chọn bản ghi đầy đủ nhất khi có nhiều bản ghi trùng tên món trong DB."""
    return max(
        candidates,
        key=lambda r: (
            0 if r.slug.startswith('v8-demo-') else 1,
            r.steps.count() if hasattr(r, '_prefetched_objects_cache') else len(list(r.steps.all())),
            len(list(r.items.all())),
            len(words(r.title)),
            -r.pk,
        ),
    )


def _user_personal_response(query, query_fold, user):
    """Trả lời các câu hỏi về thực đơn, danh sách đi chợ, món yêu thích của người dùng từ MySQL."""
    if not user or not getattr(user, 'is_authenticated', False):
        return None

    if any(k in query_fold for k in ('thuc don cua toi', 'ke hoach bua an', 'hom nay an gi', 'thuc don hom nay', 'lich nau')):
        from planner.models import MealPlan
        today = timezone.localdate()
        plans = list(
            MealPlan.objects.filter(user=user, date__gte=today)
            .select_related('recipe')
            .order_by('date', 'meal', 'id')[:10]
        )
        if not plans:
            return {
                'answer': 'Bạn chưa lên thực đơn nào sắp tới trong MySQL. Bạn có thể vào mục Thực đơn để thêm món, hoặc nhờ Bếp AI gợi ý món theo nguyên liệu đang có.',
                'sources': [],
                'mode': 'user-data',
            }
        lines = [f'Thực đơn sắp tới của bạn ({user.username}):']
        sources = []
        seen_ids = set()
        for p in plans:
            lines.append(f'• {p.date:%d/%m/%Y} ({p.get_meal_display()}): {p.recipe.title} — {p.servings} khẩu phần')
            if p.recipe_id not in seen_ids:
                seen_ids.add(p.recipe_id)
                sources.append({'title': p.recipe.title, 'url': p.recipe.get_absolute_url()})
        return {'answer': '\n'.join(lines), 'sources': sources, 'mode': 'user-data'}

    if any(k in query_fold for k in ('danh sach di cho', 'can mua gi', 'di cho')):
        from planner.models import ShoppingItem
        items = list(
            ShoppingItem.objects.filter(user=user, purchased=False)
            .select_related('ingredient')
            .order_by('ingredient__name')[:20]
        )
        if not items:
            return {
                'answer': 'Danh sách đi chợ chưa mua của bạn hiện đang trống.',
                'sources': [],
                'mode': 'user-data',
            }
        lines = ['Nguyên liệu cần mua từ danh sách đi chợ của bạn:']
        for item in items:
            lines.append(f'• {item.ingredient.name}: {_format_amount(item.amount)} {item.unit}')
        return {'answer': '\n'.join(lines), 'sources': [], 'mode': 'user-data'}

    if any(k in query_fold for k in ('mon yeu thich cua toi', 'da luu', 'yeu thich cua toi')):
        favs = list(
            Favorite.objects.filter(user=user, recipe__published=True)
            .select_related('recipe')
            .order_by('-created_at')[:8]
        )
        if not favs:
            return {
                'answer': 'Bạn chưa lưu công thức yêu thích nào.',
                'sources': [],
                'mode': 'user-data',
            }
        recipes = [f.recipe for f in favs]
        lines = ['Các món bạn đã lưu yêu thích:'] + [
            f'• {r.title} — {r.minutes} phút; ngân sách dự kiến {r.budget:,} ₫/{r.servings} khẩu phần.'
            for r in recipes
        ]
        return {'answer': '\n'.join(lines), 'sources': _recipe_sources(recipes), 'mode': 'user-data'}

    return None


def _market_price_response(query, query_fold, recipes):
    """Tra cứu giá nguyên liệu từ bảng foodapi_market_marketprice trong MySQL."""
    is_price_query = (
        any(m in query_fold for m in PRICE_MARKERS)
        or (re.search(r'\bgiá\b', exact_text(query)) and not re.search(r'(?:dưới|không quá|tối đa)\s*\d', exact_text(query)))
    )
    if not is_price_query:
        return None

    # Nếu câu hỏi nhắc tới một công thức cụ thể + chi phí/giá -> trả về phân tích chi phí công thức đó.
    matched_titles, _ = _match_recipe_titles(exact_text(query), query_fold, recipes)
    if matched_titles and any(k in query_fold for k in ('chi phi', 'ngan sach', 'lam mon', 'nau mon')):
        return _describe_recipe(_pick_best_recipe(matched_titles), query)

    # Tìm nguyên liệu khớp trong MarketPrice MySQL.
    concepts = _extract_concepts(query, {'minutes': None, 'budget': None, 'diet': None, 'difficulty': None, 'season': None, 'region': None})
    # Loại từ chung không phải tên nguyên liệu nếu còn sót.
    concepts = [c for c in concepts if c not in ('thị trường', 'hiện tại', 'hôm nay')]
    if not concepts:
        return None

    all_prices = list(MarketPrice.objects.select_related('ingredient').order_by('ingredient__name'))
    matched_prices = []
    for mp in all_prices:
        ing_name = exact_text(mp.ingredient.name)
        score = 0
        for c in concepts:
            if exact_text(c) == ing_name:
                score += 20
            elif has_phrase(ing_name, c) or has_phrase(c, ing_name):
                score += 10
        if score > 0:
            matched_prices.append((score, mp))

    if not matched_prices:
        return None

    matched_prices.sort(key=lambda x: (-x[0], 0 if x[1].status == 'ok' else 1, x[1].ingredient.name))
    top_prices = [mp for _, mp in matched_prices[:6]]
    lines = ['Giá nguyên liệu tham khảo từ dữ liệu MySQL (FoodAPI - Giá thị trường VN):']
    lines.extend(_format_market_price(mp) for mp in top_prices)
    return {'answer': '\n'.join(lines), 'sources': [], 'mode': 'market-price'}


def _maybe_synthesize_with_openai(query, base_result, candidates):
    """Nếu đã cấu hình OPENAI_API_KEY, dùng OpenAI diễn đạt tự nhiên dựa hoàn toàn trên dữ liệu MySQL."""
    key = (os.getenv('OPENAI_API_KEY') or '').strip()
    if not key or base_result.get('mode') in ('allergy-safety', 'empty'):
        return base_result

    try:
        from openai import OpenAI
        context_lines = [f"Kết quả truy vấn trực tiếp từ MySQL:\n{base_result['answer']}"]
        if candidates:
            context_lines.append('\nChi tiết công thức liên quan trong MySQL:')
            for r in candidates[:5]:
                ings = ', '.join(f'{i.ingredient.name} {_format_amount(i.amount)} {i.unit}' for i in r.items.all())
                context_lines.append(
                    f'- {r.title} ({r.category.name}, {r.region}, {r.minutes} phút, ngân sách {r.budget:,}₫/{r.servings} phần): {r.summary} | Nguyên liệu: {ings}'
                )

        response = OpenAI(api_key=key, timeout=12).chat.completions.create(
            model=os.getenv('OPENAI_MODEL', 'gpt-4o-mini'),
            messages=[
                {
                    'role': 'system',
                    'content': (
                        'Bạn là Bếp AI của HOAN KITCHEN. CHỈ trả lời dựa trên dữ liệu MySQL được cung cấp dưới đây. '
                        'Tuyệt đối KHÔNG bịa thêm tên món, công thức, bước nấu hay giá cả ngoài dữ liệu. '
                        'Trả lời ngắn gọn, thân thiện bằng tiếng Việt.'
                    ),
                },
                {
                    'role': 'user',
                    'content': f'Câu hỏi người dùng: {query}\n\n' + '\n'.join(context_lines),
                },
            ],
            max_tokens=450,
            temperature=0.2,
        )
        content = (response.choices[0].message.content or '').strip()
        if content:
            return {
                'answer': content,
                'sources': base_result.get('sources', []),
                'mode': base_result.get('mode', 'suggestions') + '+openai',
            }
    except Exception:
        logger.warning('OpenAI synthesis fallback to deterministic MySQL response.', exc_info=True)
    return base_result


def answer(query, user=None):
    raw = exact_text(query)
    query_fold = norm(query)

    if any(phrase in query_fold for phrase in ('di ung', 'man cam', 'khong an duoc', 'tranh an')):
        return _allergy_answer(query)

    # 1. Dữ liệu cá nhân của người dùng trong MySQL (thực đơn, đi chợ, yêu thích).
    personal = _user_personal_response(query, query_fold, user)
    if personal is not None:
        return personal

    # 2. Tải công thức từ MySQL kèm ràng buộc SQL (thời gian, ngân sách, chế độ ăn, độ khó, mùa, vùng miền).
    constraints = _constraints(query)
    qs = (
        Recipe.objects.filter(published=True)
        .select_related('category')
        .prefetch_related('items__ingredient', 'steps')
        .annotate(
            fav_count=Count('favorite', distinct=True),
            rating_avg=Avg('reviews__rating', filter=Q(reviews__approved=True)),
        )
        .order_by('pk')
    )
    if constraints['minutes'] is not None:
        qs = qs.filter(minutes__lte=constraints['minutes'])
    if constraints['budget'] is not None:
        qs = qs.filter(budget__lte=constraints['budget'])
    if constraints['diet']:
        qs = qs.filter(diet=constraints['diet'])
    if constraints['difficulty']:
        qs = qs.filter(difficulty=constraints['difficulty'])
    if constraints['season']:
        qs = qs.filter(Q(season=constraints['season']) | Q(season='all'))
    if constraints['region']:
        qs = qs.filter(region__icontains=constraints['region'])

    candidates = list(qs)

    # 3. Kiểm tra câu hỏi về giá thị trường nguyên liệu hoặc chi phí món ăn từ MySQL MarketPrice.
    all_recipes_for_lookup = candidates if not any(constraints.values()) else list(
        Recipe.objects.filter(published=True)
        .select_related('category')
        .prefetch_related('items__ingredient', 'steps')
        .order_by('pk')
    )
    if not all_recipes_for_lookup:
        return {
            'answer': 'Thư viện chưa có công thức trong MySQL. Bạn có thể thêm món ở phần Điều hành.',
            'sources': [],
            'mode': 'empty',
        }

    price_reply = _market_price_response(query, query_fold, all_recipes_for_lookup)
    if price_reply is not None:
        return _maybe_synthesize_with_openai(query, price_reply, [])

    # 4. Nếu câu hỏi hỏi chi tiết/cách làm một món cụ thể.
    instruct = any(key in query_fold for key in INSTRUCT_MARKERS)
    detail = instruct or any(key in query_fold for key in DETAIL_MARKERS)
    matched_titles, is_exact_title = _match_recipe_titles(raw, query_fold, all_recipes_for_lookup)
    if matched_titles and detail:
        unique_titles = {exact_text(r.title) for r in matched_titles}
        if is_exact_title or len(unique_titles) == 1:
            best = _pick_best_recipe(matched_titles)
            base_detail = _describe_recipe(best, query)
            return _maybe_synthesize_with_openai(query, base_detail, [best])

    if not candidates:
        return {
            'answer': 'Chưa có món đáp ứng đồng thời các điều kiện bạn chọn trong thư viện. Hãy thử tăng giới hạn thời gian hoặc ngân sách.',
            'sources': [],
            'mode': 'not-found',
        }

    # 5. Lọc theo nguyên liệu tránh (nếu người dùng đã đăng nhập và cấu hình hồ sơ) — chỉ khi không tìm đích danh tên món.
    avoid_list = []
    if user and getattr(user, 'is_authenticated', False) and not matched_titles:
        profile = getattr(user, 'profile', None)
        if profile and profile.avoid_ingredients:
            avoid_list = [exact_text(x) for x in profile.avoid_ingredients.split(',') if x.strip()]

    # 6. Tách khái niệm (ưu tiên cụm từ ghép tiếng Việt) và chấm điểm các món từ MySQL.
    concepts = _extract_concepts(query, constraints)
    popular_intent = any(k in query_fold for k in ('yeu thich', 'noi bat', 'ngon nhat', 'pho bien', 'danh gia cao'))

    scored = []
    for recipe in candidates:
        ing_names = [exact_text(line.ingredient.name) for line in recipe.items.all()]
        if avoid_list and any(any(a in ing for ing in ing_names) for a in avoid_list):
            continue

        title_text = exact_text(recipe.title)
        cat_text = exact_text(recipe.category.name) if recipe.category_id else ''
        summary_text = exact_text(recipe.summary)

        title_word_set = set(words(title_text))
        cat_word_set = set(words(cat_text))
        ing_word_set = set(w for name in ing_names for w in words(name))

        matched = 0
        title_bonus = 0
        for concept in concepts:
            c_words = words(concept)
            if len(c_words) >= 2:
                # Khớp cụm nhiều từ trên tên món, nguyên liệu, danh mục hoặc mô tả.
                in_title = has_phrase(title_text, concept) or has_all_words(title_text, c_words)
                in_cat = has_phrase(cat_text, concept)
                in_ing = any(has_phrase(name, concept) or has_all_words(name, c_words) for name in ing_names)
                in_summary = has_phrase(summary_text, concept)
                # Nếu là nguyên liệu phổ biến như "thịt bò" mà món chỉ dùng "bò" trong tên ("Phở bò Hà Nội"), vẫn nhận diện "bò" nếu không phải "thịt băm".
                if not (in_title or in_cat or in_ing or in_summary) and c_words[0] in ('thịt', 'cá', 'rau') and len(c_words) == 2:
                    head = c_words[1]
                    in_title = head in title_word_set
                    in_ing = any(head in words(name) for name in ing_names)
                if in_title or in_cat or in_ing or in_summary:
                    matched += 1
                    if in_title:
                        title_bonus += 6
                    elif in_cat:
                        title_bonus += 5
                    elif in_ing:
                        title_bonus += 4
            else:
                w = c_words[0]
                in_title = w in title_word_set
                in_cat = w in cat_word_set
                in_ing = w in ing_word_set
                in_summary = has_phrase(summary_text, w)
                if in_title or in_cat or in_ing or in_summary:
                    matched += 1
                    if in_title:
                        title_bonus += 3
                    elif in_cat:
                        title_bonus += 2
                    elif in_ing:
                        title_bonus += 2

        if concepts and matched == 0:
            continue

        score = 10 * matched + title_bonus
        if matched_titles and recipe in matched_titles:
            score += 25
        if popular_intent:
            score += int((recipe.fav_count or 0) * 3 + (recipe.rating_avg or 0))
        if not recipe.slug.startswith('v8-demo-'):
            score += 1
        scored.append((matched, score, recipe))

    scored.sort(key=lambda x: (-x[0], -x[1], x[2].minutes, x[2].pk))

    if not scored:
        if not concepts:
            ordered = sorted(
                candidates,
                key=lambda r: (
                    -(r.fav_count or 0) if popular_intent else 0,
                    r.minutes,
                    r.pk,
                ),
            )
            scored = [(0, 0, r) for r in ordered[:8]]
        else:
            return {
                'answer': 'Chưa tìm thấy công thức có đúng nguyên liệu, danh mục hoặc tên món bạn hỏi trong MySQL. Hãy thử tên thực phẩm cụ thể (ví dụ “cá”, “trứng”, “thịt bò”, “cà chua”) hoặc hỏi “giá cá basa”.',
                'sources': [],
                'mode': 'not-found',
            }

    # Loại trùng tên món khi hiển thị danh sách gợi ý, giữ bản đầy đủ hơn.
    matches = []
    seen_titles = set()
    for _, _, r in scored:
        key_title = exact_text(r.title)
        if key_title in seen_titles:
            continue
        seen_titles.add(key_title)
        matches.append(r)
        if len(matches) >= 5:
            break

    if instruct:
        if len(matches) == 1:
            base_detail = _describe_recipe(matches[0], query)
            return _maybe_synthesize_with_openai(query, base_detail, [matches[0]])
        header = 'Tôi chưa xác định chính xác một món. Bạn hãy chọn công thức để xem từng bước:\n'
    else:
        header = 'Gợi ý món từ công thức HOAN KITCHEN (MySQL):\n'

    lines = [f'• {r.title} — {r.minutes} phút; ngân sách dự kiến {r.budget:,} ₫/{r.servings} khẩu phần.' for r in matches]
    if concepts and len(concepts) > 1 and scored[0][0] < len(concepts):
        lines.append('Lưu ý: chưa có món khớp đủ tất cả từ khóa; các món trên chỉ khớp một phần.')
    if any(constraints.values()):
        lines.append('Đã áp dụng điều kiện về thời gian/ngân sách/chế độ ăn/vùng miền bạn nhập. Ngân sách là ước tính lưu cùng công thức, không phải giá FoodAPI.')
    if avoid_list:
        lines.append('Đã lọc bớt các món chứa nguyên liệu cần tránh trong hồ sơ của bạn.')

    base_result = {'answer': header + '\n'.join(lines), 'sources': _recipe_sources(matches), 'mode': 'suggestions'}
    return _maybe_synthesize_with_openai(query, base_result, matches)
