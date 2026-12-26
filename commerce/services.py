"""Thuật toán kinh doanh: hóa đơn phải có xác minh, số mô phỏng tách khỏi dữ liệu thật."""
import hashlib
import secrets
from datetime import timedelta
from decimal import Decimal
from django.conf import settings
from django.db import transaction
from django.db.models import Sum, Q
from django.utils import timezone
from .models import (FinanceEntry, Order, PremiumSubscription, WheelPrize, WheelSpin,
                     VisitorDay, NutritionFact)


def active_premium(user):
    if not getattr(user,'is_authenticated',False):return False
    direct=PremiumSubscription.objects.filter(user=user,status='active',starts_at__lte=timezone.now(),ends_at__gt=timezone.now()).exists()
    if direct:return True
    from .models import FamilySeat
    return FamilySeat.objects.filter(user=user,accepted_at__isnull=False,subscription__status='active',subscription__starts_at__lte=timezone.now(),subscription__ends_at__gt=timezone.now()).exists()


def register_visit(request):
    if not request.session.session_key:request.session.create()
    seed=('user:'+str(request.user.pk)) if request.user.is_authenticated else ('session:'+request.session.session_key)
    hashed=hashlib.sha256((settings.SECRET_KEY+':'+seed).encode()).hexdigest()
    VisitorDay.objects.get_or_create(day=timezone.localdate(),key_hash=hashed, defaults={'user':request.user if request.user.is_authenticated else None})


def finance_summary(since=None):
    qs=FinanceEntry.objects.filter(verified=True)
    if since:qs=qs.filter(occurred_at__gte=since)
    income=qs.filter(direction='income').aggregate(v=Sum('amount'))['v'] or Decimal(0)
    expense=qs.filter(direction='expense').aggregate(v=Sum('amount'))['v'] or Decimal(0)
    sources={x['category']:x['v'] for x in qs.filter(direction='income').values('category').annotate(v=Sum('amount'))}
    return {'revenue':income, 'expense':expense, 'profit':income-expense, 'sources':sources}


def confirm_order(order, next_status, admin_user, reference=''):
    if next_status not in dict(Order.STATUSES):raise ValueError('Trạng thái không hợp lệ.')
    if next_status in ('paid','fulfilled') and not reference.strip():raise ValueError('Cần mã chứng từ đã đối chiếu để xác nhận thanh toán.')
    with transaction.atomic():
        locked=Order.objects.select_for_update().get(pk=order.pk)
        if locked.status=='cancelled' and next_status!='cancelled':raise ValueError('Không thể mở lại đơn đã hủy.')
        if locked.status=='fulfilled' and next_status!='fulfilled':
            raise ValueError('Đơn đã hoàn thành không thể hạ trạng thái; cần điều chỉnh bằng chứng từ riêng.')
        if locked.status=='paid' and next_status not in ('paid','fulfilled'):
            raise ValueError('Đơn đã xác minh thanh toán; muốn hoàn tiền phải lập chứng từ điều chỉnh riêng.')
        first_fulfilled=next_status=='fulfilled' and locked.status!='fulfilled'
        if first_fulfilled:
            for line in locked.lines.select_related('product').select_for_update():
                if line.product.quantity_available<line.quantity:raise ValueError('Không đủ hàng tồn kho cho '+line.product.name)
            for line in locked.lines.select_related('product').select_for_update():
                product=line.product;product.quantity_available-=line.quantity;product.save(update_fields=['quantity_available'])
        if next_status in ('paid','fulfilled'):
            locked.verified_by=admin_user;locked.payment_reference=reference.strip();locked.confirmed_at=timezone.now()
            FinanceEntry.objects.get_or_create(reference=f'HK_ORDER_{locked.pk}',direction='income',defaults={
                'category':'product','amount':locked.total_amount,'verified':True,'note':'Đơn bán hàng đã đối chiếu: '+locked.payment_reference,'created_by':admin_user})
        locked.status=next_status
        locked.save(update_fields=['status','payment_reference','verified_by','confirmed_at'])
    return locked


def confirm_premium(subscription, admin_user, reference):
    if not reference.strip():raise ValueError('Cần mã xác nhận thanh toán Premium.')
    with transaction.atomic():
        s=PremiumSubscription.objects.select_for_update().get(pk=subscription.pk)
        if s.status!='pending':raise ValueError('Chỉ xác nhận yêu cầu đang chờ.')
        s.status='active';s.starts_at=timezone.now();s.ends_at=s.starts_at+timedelta(days=30)
        s.verified_by=admin_user;s.payment_reference=reference.strip()
        s.save(update_fields=['status','starts_at','ends_at','verified_by','payment_reference'])
        FinanceEntry.objects.get_or_create(reference=f'HK_PREMIUM_{s.pk}',direction='income',defaults={
            'category':'premium','amount':s.amount_snapshot,'note':'Đã đối chiếu: '+reference.strip(),'verified':True,'created_by':admin_user})
    return s


def spin_once(user):
    with transaction.atomic():
        if WheelSpin.objects.filter(user=user,spin_date=timezone.localdate()).exists():raise ValueError('Bạn đã quay một lần hôm nay.')
        prizes=list(WheelPrize.objects.select_for_update().filter(active=True,weight__gt=0).order_by('pk'))
        available=[p for p in prizes if p.max_awards==0 or p.awarded_count<p.max_awards]
        total=sum(p.weight for p in available)
        if not total:raise ValueError('Vòng quay chưa có phần thưởng.')
        draw=secrets.randbelow(total)
        selected=available[-1]
        for prize in available:
            if draw<prize.weight:selected=prize;break
            draw-=prize.weight
        selected.awarded_count+=1;selected.save(update_fields=['awarded_count'])
        return WheelSpin.objects.create(user=user,spin_date=timezone.localdate(),prize=selected)


def recipe_nutrition(recipe, servings=1):
    """Chỉ trả kết quả khi MỌI nguyên liệu có nguồn xác minh và đơn vị g."""
    lines=list(recipe.items.select_related('ingredient').all())
    if not lines:return None
    ids=[x.ingredient_id for x in lines]
    facts={f.ingredient_id:f for f in NutritionFact.objects.filter(ingredient_id__in=ids,verified=True)}
    if any(x.ingredient_id not in facts or x.unit.strip().lower() not in ('g','gram','gam') for x in lines):return None
    totals={'calories':Decimal('0'),'protein':Decimal('0'),'fat':Decimal('0'),'carbohydrate':Decimal('0')}
    for line in lines:
        factor=(line.amount/Decimal('100'))*Decimal(servings)/Decimal(recipe.servings)
        fact=facts[line.ingredient_id]
        for key in totals:totals[key]+=getattr(fact,key)*factor
    return {k:v.quantize(Decimal('0.1')) for k,v in totals.items()}



def compare_recipe_offers(recipe, max_offers=6):
    """So sánh giá/g hoặc giá/ml khi sản phẩm có quy cách xác định.

    Mua hàng luôn làm tròn số gói; chỉ so đơn giá với FoodAPI khi đúng
    nguyên liệu, đơn vị và thời gian quan sát còn hiệu lực.
    """
    import re
    from decimal import ROUND_CEILING
    from .models import Product
    from foodapi_market.models import MarketPrice
    from foodapi_market.services import MAX_MONTH_AGE
    from winmart_sync.services import convert_recipe_amount
    lines={x.ingredient_id:x for x in recipe.items.select_related('ingredient')}
    if not lines:return []
    market={p.ingredient_id:p for p in MarketPrice.objects.filter(
        ingredient_id__in=lines,status='ok')}
    today=timezone.localdate()
    offers=[]
    for product in Product.objects.filter(is_published=True,ingredient_id__in=lines).select_related('ingredient','supplier').order_by('price','pk')[:max_offers]:
        row={'product':product,'normalized_unit_cost':None,'market_unit_cost':None,
             'required_packages':None,'purchase_total':None,'market_cost':None,'savings_pct':None,
             'base_unit':'','observed_month':''}
        match=re.fullmatch(r'\s*(\d+(?:[,.]\d+)?)\s*(kg|g|ml|l|quả|trái|cái)\s*',product.unit.lower())
        if not match:
            offers.append(row);continue
        qty=Decimal(match.group(1).replace(',','.'));unit=match.group(2)
        if unit=='kg':qty*=1000;unit='g'
        elif unit=='l':qty*=1000;unit='ml'
        elif unit in ('trái','cái'):unit='quả'
        if qty<=0:
            offers.append(row);continue
        amount=convert_recipe_amount(lines[product.ingredient_id].amount,lines[product.ingredient_id].unit,unit)
        row['normalized_unit_cost']=(product.price/qty).quantize(Decimal('0.01'))
        row['base_unit']=unit
        if amount is not None:
            packages=(amount/qty).to_integral_value(rounding=ROUND_CEILING)
            row['required_packages']=int(packages)
            row['purchase_total']=packages*product.price
        observed=market.get(product.ingredient_id)
        if observed and observed.unit_price is not None and observed.base_unit==unit:
            try:
                y,m=[int(x) for x in observed.observed_month.split('-')]
                age=(today.year-y)*12+today.month-m
                if 0<=age<=MAX_MONTH_AGE:
                    row['market_unit_cost']=observed.unit_price.quantize(Decimal('0.01'))
                    row['observed_month']=observed.observed_month
                    if amount is not None:
                        row['market_cost']=(amount*observed.unit_price).quantize(Decimal('1'))
                    if observed.unit_price>0:
                        row['savings_pct']=round((Decimal('1')-row['normalized_unit_cost']/observed.unit_price)*100,1)
            except (ValueError,TypeError):pass
        offers.append(row)
    return offers
