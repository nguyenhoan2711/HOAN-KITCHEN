from datetime import datetime
import re
import unicodedata
from django.db.models import Q,Count,Avg
from django.core.paginator import Paginator
from django.shortcuts import render,get_object_or_404,redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse
from django.template.loader import render_to_string
from django.views.decorators.http import require_POST
from django.db.models import Value
from django.urls import reverse
import os
from urllib.parse import quote_plus

from .models import Recipe,Favorite,Activity,Review
from .forms import ReviewForm
from .services import recommend
from .vision import (
    analyze_food_image,
    check_vision_rate_limit,
    FoodVisionError,
    InvalidFoodImage,
    prepare_food_image,
    get_vision_provider,
    vision_is_configured,
)

def with_social(qs):
 return qs.annotate(favorite_count=Count('favorite',distinct=True),review_count=Count('reviews',filter=Q(reviews__approved=True),distinct=True),rating_average=Avg('reviews__rating',filter=Q(reviews__approved=True)))

def season_now():
 m=datetime.now().month
 return 'spring' if m in (2,3,4) else 'summer' if m in (5,6,7) else 'autumn' if m in (8,9,10) else 'winter'
def home(request):
 recipes=with_social(Recipe.objects.filter(published=True).select_related('category'))
 seasonal=recipes.filter(Q(season=season_now())|Q(season='all'))[:4]
 return render(request,'recipes/home.html',{'featured':recipes[:6],'seasonal':seasonal,'suggested':recommend(request.user,limit=3) if request.user.is_authenticated else [],'total':recipes.count()})


def _normalize_search_text(value):
    text = unicodedata.normalize('NFD', str(value or '').casefold()).replace('đ', 'd')
    return ''.join(char for char in text if unicodedata.category(char) != 'Mn')


def _search_recipe_ids(query, limit=None):
    """Tìm từ khóa không phân biệt dấu tiếng Việt trong tên món/nguyên liệu."""
    raw_tokens = re.findall(r"\w+", unicodedata.normalize('NFC', query.casefold()), re.UNICODE)[:8]
    tokens = []
    for token in raw_tokens:
        has_diacritics = any(unicodedata.category(char) == 'Mn'
                             for char in unicodedata.normalize('NFD', token))
        normalized = token.replace('đ', 'd')
        tokens.append((unicodedata.normalize('NFC', normalized) if has_diacritics
                       else _normalize_search_text(token), has_diacritics))
    if not tokens:
        return []

    # Unaccented terms use folded matching; explicitly accented terms remain precise.
    candidates = Recipe.objects.filter(published=True).only('pk', 'title').prefetch_related('items__ingredient')
    patterns = [(re.compile(r'(?<!\w)' + re.escape(token) + r'(?!\w)', re.UNICODE), exact)
                for token, exact in tokens]
    found = []
    for recipe in candidates.iterator(chunk_size=200):
        names = [recipe.title]
        names.extend(item.ingredient.name for item in recipe.items.all())
        exact_names = [unicodedata.normalize('NFC', name.casefold()).replace('đ', 'd')
                       for name in names]
        folded_names = [_normalize_search_text(name) for name in names]
        if all(any(pattern.search(name) for name in (exact_names if exact else folded_names))
               for pattern, exact in patterns):
            found.append(recipe.pk)
            if limit is not None and len(found) >= limit:
                break
    return found


def recipe_list(request):
 qs=with_social(Recipe.objects.filter(published=True).select_related('category'))
 q=request.GET.get('q','').strip()[:100]
 if q:
  # Lọc kết quả có dấu chính xác, tránh nhầm "cá" với "cà", "cánh".
  matched_ids=_search_recipe_ids(q)
  qs=qs.filter(pk__in=matched_ids) if matched_ids else qs.none()
  if request.headers.get('X-Requested-With') != 'XMLHttpRequest':
   Activity.objects.create(user=request.user if request.user.is_authenticated else None,kind='search',query=q)
 for attr in ('difficulty','season','diet','region'):
  value=request.GET.get(attr,'')
  if value:qs=qs.filter(**{attr+('__icontains' if attr=='region' else ''):value})
 for attr,field in [('minutes','minutes__lte'),('budget','budget__lte')]:
  raw=request.GET.get(attr,'')
  if raw.isdecimal():qs=qs.filter(**{field:int(raw)})
 # Phân trang ở mức database, không tải hàng nghìn thẻ HTML trong một lần.
 from django.db.models import Case, When, Value, IntegerField
 qs=qs.annotate(_demo_rank=Case(When(slug__startswith='v8-demo-',then=Value(1)),default=Value(0),output_field=IntegerField())).order_by('_demo_rank','-created_at','-pk')
 paginator=Paginator(qs,18)
 page_obj=paginator.get_page(request.GET.get('page','1'))
 context={'recipes':page_obj.object_list,'page_obj':page_obj,'page_range':paginator.get_elided_page_range(page_obj.number,on_each_side=2,on_ends=1),'q':q,'params':request.GET}

 if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
  return render(request,'recipes/_cards.html',context)
 return render(request,'recipes/list.html',context)
def recipe_detail(request,slug):
 recipe=get_object_or_404(with_social(Recipe.objects.prefetch_related('items__ingredient','steps','reviews__user')),slug=slug,published=True)
 Activity.objects.create(user=request.user if request.user.is_authenticated else None,recipe=recipe,kind='view')
 is_favorite=request.user.is_authenticated and Favorite.objects.filter(user=request.user,recipe=recipe).exists()
 related=with_social(Recipe.objects.filter(category=recipe.category,published=True).exclude(pk=recipe.pk))[:3]
 from foodapi_market.services import recipe_market_rows
 price_data=recipe_market_rows(recipe)
 from commerce.services import recipe_nutrition, compare_recipe_offers
 nutrition=recipe_nutrition(recipe,1)
 offers=compare_recipe_offers(recipe)
 return render(request,'recipes/detail.html',{'nutrition':nutrition,'offers':offers,**price_data,'recipe':recipe,'is_favorite':is_favorite,'related':related,'form':ReviewForm(),'reviews':recipe.reviews.filter(Q(approved=True)|Q(user=request.user)) .distinct() if request.user.is_authenticated else recipe.reviews.filter(approved=True),'my_review':recipe.reviews.filter(user=request.user).first() if request.user.is_authenticated else None})
def interaction_context(request, recipe, form=None):
 q = recipe.reviews.select_related('user')
 reviews = q.filter(Q(approved=True) | Q(user=request.user)).distinct() if request.user.is_authenticated else q.filter(approved=True)
 return {'recipe':recipe,'is_favorite':Favorite.objects.filter(user=request.user,recipe=recipe).exists() if request.user.is_authenticated else False,'reviews':reviews,'form':form or ReviewForm()}

def ajax_interaction(request, recipe, message, ok=True, form=None):
 ctx=interaction_context(request,recipe,form)
 fragments={'#favoriteAction':render_to_string('recipes/_favorite_action.html',ctx,request=request), '#reviewArea':render_to_string('recipes/_review_list.html',ctx,request=request)}
 return JsonResponse({'ok':ok,'message':message,'fragments':fragments,'favorite_count':Favorite.objects.filter(recipe=recipe).count()},status=200 if ok else 400)

@login_required
@require_POST
def favorite_toggle(request,pk):
 recipe=get_object_or_404(Recipe,pk=pk,published=True)
 fav,created=Favorite.objects.get_or_create(user=request.user,recipe=recipe)
 if not created:fav.delete()
 else:Activity.objects.create(user=request.user,recipe=recipe,kind='save')
 if request.headers.get('X-Requested-With')=='PartialAction':return ajax_interaction(request,recipe,'Đã cập nhật món yêu thích.')
 return redirect(recipe)
@login_required
@require_POST
def review_submit(request,pk):
 recipe=get_object_or_404(Recipe,pk=pk,published=True)
 form=ReviewForm(request.POST)
 if form.is_valid():
  Review.objects.update_or_create(user=request.user,recipe=recipe,defaults={**form.cleaned_data,'approved':False})
  if request.headers.get('X-Requested-With')=='PartialAction':return ajax_interaction(request,recipe,'Đã lưu đánh giá, đang chờ duyệt.')
  messages.success(request,'Đã lưu đánh giá. Bạn có thể xem ngay; đánh giá sẽ hiển thị công khai sau khi quản trị viên duyệt.')
 else:
  if request.headers.get('X-Requested-With')=='PartialAction':return ajax_interaction(request,recipe,'Đánh giá không hợp lệ.',False,form)
  messages.error(request,'Đánh giá không hợp lệ.')
 return redirect(recipe)


def suggestions(request):
    q = (request.GET.get('q') or '').strip()[:80]
    if len(q) < 1:
        return JsonResponse({'results': []})
    matched_ids = _search_recipe_ids(q, limit=100)
    recipes = Recipe.objects.filter(pk__in=matched_ids).order_by('title', 'pk').values('title', 'slug')[:10]
    from django.urls import reverse
    return JsonResponse({'results': [{'title': r['title'], 'url': reverse('recipe_detail', args=[r['slug']])} for r in recipes]})


def recipe_vision(request):
    return render(request, 'recipes/vision.html', {
        'enabled': vision_is_configured(),
        'provider': get_vision_provider(),
    })


@require_POST
def recipe_vision_analyze(request):
    try:
        image_bytes = prepare_food_image(request.FILES.get('image'))
    except InvalidFoodImage as exc:
        return JsonResponse({'error': str(exc)}, status=400)

    if check_vision_rate_limit(request, scope='recipe-food-vision'):
        return JsonResponse(
            {'error': 'Bạn đã gửi quá nhiều ảnh. Vui lòng đợi một phút rồi thử lại.'},
            status=429,
            headers={'Retry-After': '60'},
        )

    try:
        result = analyze_food_image(image_bytes)
    except FoodVisionError as exc:
        response = JsonResponse({'error': str(exc)}, status=exc.status_code)
        if exc.retry_after:
            response['Retry-After'] = exc.retry_after
        return response

    if result.get('recognized'):
        search_terms = [result.get('dish_name', '')]
        search_terms.extend(result.get('dish_suggestions', []))
        recipe_ids = []
        for term in search_terms[:6]:
            if term:
                recipe_ids.extend(_search_recipe_ids(term, limit=5))
            if len(set(recipe_ids)) >= 5:
                break
        matches = Recipe.objects.filter(pk__in=list(dict.fromkeys(recipe_ids)), published=True)
        result['recipe_matches'] = [
            {
                'title': recipe.title,
                'url': recipe.get_absolute_url(),
                'search_url': reverse('recipe_list') + '?q=' + quote_plus(recipe.title),
            }
            for recipe in matches[:5]
        ]
    return JsonResponse(result)


@require_POST
def share_recipe(request, pk):
    recipe = get_object_or_404(Recipe, pk=pk, published=True)
    Activity.objects.create(user=request.user if request.user.is_authenticated else None, recipe=recipe, kind='share')
    return JsonResponse({'ok': True})
