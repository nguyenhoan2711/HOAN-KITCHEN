from datetime import date,timedelta
from decimal import Decimal
from django.contrib.auth.decorators import login_required
from django.shortcuts import render,redirect,get_object_or_404
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.http import JsonResponse
from django.views.decorators.http import require_GET
from django.template.loader import render_to_string
from recipes.models import Recipe
from .models import MealPlan,ShoppingItem
def ajax_result(request, message, ok=True):
 if request.headers.get('X-Requested-With') == 'PartialAction':
  ctx={
   'plans':MealPlan.objects.filter(user=request.user).select_related('recipe').order_by('date','meal'),
   'shopping':ShoppingItem.objects.filter(user=request.user).select_related('ingredient')
  }
  return JsonResponse({'ok':ok,'message':message,'fragments':{
   '#mealList':render_to_string('planner/_meal_list.html',ctx,request=request),
   '#shoppingList':render_to_string('planner/_shopping_list.html',ctx,request=request),
  }},status=200 if ok else 400)
 return redirect('planner')

@login_required
@require_GET
def recipe_choices(request):
    term = (request.GET.get('q') or '').strip()[:80]
    qs = Recipe.objects.filter(published=True)
    if term:
        qs = qs.filter(title__icontains=term)
    choices = list(qs.order_by('title').values('id', 'title')[:30])
    return JsonResponse({'results':choices})

@login_required
def index(request):
 plans=MealPlan.objects.filter(user=request.user).select_related('recipe').order_by('date','meal')
 return render(request,'planner/index.html',{'plans':plans,'recipes':Recipe.objects.filter(published=True).order_by('title')[:30],'shopping':ShoppingItem.objects.filter(user=request.user).select_related('ingredient'),'today':date.today()})
@login_required
@require_POST
def add_plan(request):
 try:
  r=get_object_or_404(Recipe,pk=int(request.POST.get('recipe',0)),published=True)
  d=date.fromisoformat(request.POST.get('date',''))
  if d<date.today() or d>date.today()+timedelta(days=365):raise ValueError()
  meal=request.POST.get('meal')
  if meal not in ('breakfast','lunch','dinner'):raise ValueError()
  servings=int(request.POST.get('servings','2'))
  if not 1<=servings<=30:raise ValueError()
  MealPlan.objects.create(user=request.user,date=d,meal=meal,recipe=r,servings=servings)
  from intelligence.models import BusinessEvent
  BusinessEvent.objects.create(user=request.user, event_type='meal_added')
  message='Đã lưu thực đơn.'
 except (ValueError,TypeError):message='Thông tin thực đơn không hợp lệ.'
 if request.headers.get('X-Requested-With') == 'PartialAction':return ajax_result(request,message,message=='Đã lưu thực đơn.')
 (messages.success if message=='Đã lưu thực đơn.' else messages.error)(request,message)
 return redirect('planner')
@login_required
@require_POST
def add_shopping(request):
 plan=get_object_or_404(MealPlan,pk=request.POST.get('plan'),user=request.user)
 for item in plan.recipe.items.select_related('ingredient'):
  amount=item.amount*Decimal(plan.servings)/Decimal(plan.recipe.servings)
  obj,_=ShoppingItem.objects.get_or_create(user=request.user,ingredient=item.ingredient,unit=item.unit,defaults={'amount':0})
  obj.amount+=amount;obj.save(update_fields=['amount'])
 from intelligence.models import BusinessEvent
 BusinessEvent.objects.create(user=request.user, event_type='shopping_generated')
 if request.headers.get('X-Requested-With') == 'PartialAction':return ajax_result(request,'Đã thêm nguyên liệu vào danh sách mua sắm.')
 messages.success(request,'Đã thêm nguyên liệu vào danh sách mua sắm.')
 return redirect('planner')
@login_required
@require_POST
def toggle_item(request,pk):
 item=get_object_or_404(ShoppingItem,pk=pk,user=request.user)
 item.purchased=not item.purchased;item.save(update_fields=['purchased'])
 if request.headers.get('X-Requested-With') == 'PartialAction':return ajax_result(request,'Đã cập nhật danh sách mua sắm.')
 return redirect('planner')

@login_required
@require_POST
def delete_plan(request,pk):
 plan=get_object_or_404(MealPlan,pk=pk,user=request.user)
 plan.delete()
 if request.headers.get('X-Requested-With') == 'PartialAction':return ajax_result(request,'Đã xóa món khỏi thực đơn.')
 messages.success(request,'Đã xóa món khỏi thực đơn.')
 return redirect('planner')


@login_required
@require_POST
def auto_plan(request):
    """Tạo thực đơn 7 hoặc 30 ngày dựa trên ngân sách và công thức thật.

    Không ghi đè lịch cũ, không gán chi phí FoodAPI thiếu vào mức ước tính.
    """
    from django.db import transaction
    from commerce.services import active_premium
    from intelligence.models import BusinessEvent
    from django.db.models import Q
    try:
        days=int(request.POST.get('days','7'))
        servings=int(request.POST.get('servings','2'))
        budget=int(request.POST.get('daily_budget','100000'))
        if days not in (7,30) or not 1<=servings<=12 or not 10000<=budget<=10000000:
            raise ValueError()
    except (ValueError,TypeError):
        messages.error(request,'Thời gian, khẩu phần hoặc ngân sách không hợp lệ.')
        return redirect('planner')
    if days==30 and not active_premium(request.user) and not request.user.is_superuser:
        messages.error(request,'Lập thực đơn 30 ngày cần gói Premium đã được xác minh.')
        return redirect('planner')
    diet=request.POST.get('diet','')
    candidates=Recipe.objects.filter(published=True).prefetch_related('items__ingredient').order_by('budget','pk')
    if diet=='vegetarian':candidates=candidates.filter(diet='vegetarian')
    avoid=''
    try:avoid=request.user.profile.avoid_ingredients
    except Exception:pass
    terms=[v.strip().lower() for v in avoid.split(',') if v.strip()]
    recipes=[]
    for r in candidates:
        # Chỉ dùng ngân sách ước tính được lưu cùng công thức, không ngụy tạo giá thị trường.
        if Decimal(r.budget)*Decimal(servings)/Decimal(max(1,r.servings))>Decimal(budget)/3:continue
        ingredients=[i.ingredient.name.lower() for i in r.items.all()]
        if any(term in ingredient for term in terms for ingredient in ingredients):continue
        recipes.append(r)
    if not recipes:
        messages.error(request,'Không có công thức phù hợp với ngân sách và chế độ ăn đã chọn.')
        return redirect('planner')
    added=0
    with transaction.atomic():
        for offset in range(days):
            day=date.today()+timedelta(days=offset)
            for j,meal in enumerate(('breakfast','lunch','dinner')):
                if MealPlan.objects.filter(user=request.user,date=day,meal=meal).exists():continue
                chosen=recipes[(offset*3+j)%len(recipes)]
                MealPlan.objects.create(user=request.user,recipe=chosen,date=day,meal=meal,servings=servings)
                BusinessEvent.objects.create(user=request.user,event_type='meal_added')
                added+=1
    messages.success(request,f'Đã tạo {added} bữa ăn trong {days} ngày từ công thức thật. Các bữa đã có được giữ nguyên.')
    if request.headers.get('X-Requested-With')=='PartialAction':return ajax_result(request,f'Đã bổ sung {added} bữa vào thực đơn.')
    return redirect('planner')
