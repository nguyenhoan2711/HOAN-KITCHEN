from datetime import timedelta
from decimal import Decimal
from urllib.parse import urlparse
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db import transaction
from django.db.models import Q, Count, F
from django.http import JsonResponse, Http404, HttpResponseBadRequest, HttpResponseRedirect
from django.shortcuts import get_object_or_404, render, redirect
from django.core.paginator import Paginator
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.views.decorators.cache import never_cache
from .forms import (CheckoutForm, SupplierForm, ProductForm, BannerForm, PremiumPlanForm,
                    WheelPrizeForm, FinanceEntryForm, NutritionFactForm, PartnerConversionForm)
from .models import (Supplier, Product, Banner, PartnerClick, PartnerConversion, Order, OrderItem,
                     PremiumPlan, PremiumSubscription, FinanceEntry, WheelPrize, WheelSpin, VisitorDay, NutritionFact)
from .services import (active_premium, spin_once, confirm_order, confirm_premium, finance_summary, recipe_nutrition)

administrator=user_passes_test(lambda u: u.is_authenticated and u.is_active and u.is_superuser,login_url='login')

def _cart(request):
    return request.session.get('hk_cart') or {}

def _cart_data(request):
    cart=_cart(request)
    ids=[int(k) for k in cart if str(k).isdigit()]
    products={p.pk:p for p in Product.objects.filter(pk__in=ids,is_published=True)}
    rows=[];total=Decimal('0')
    for key,raw_qty in cart.items():
        try:pid=int(key);qty=min(max(int(raw_qty),0),20)
        except (ValueError,TypeError):continue
        if pid in products and qty:
            product=products[pid];line_total=product.price*qty
            rows.append({'product':product,'quantity':qty,'line_total':line_total});total+=line_total
    return rows,total

def shop(request):
    products=Product.objects.filter(is_published=True).select_related('supplier','ingredient')
    category=request.GET.get('category','')
    if category in dict(Product.CATEGORIES):products=products.filter(category=category)
    term=request.GET.get('q','').strip()[:80]
    if term:products=products.filter(Q(name__icontains=term)|Q(description__icontains=term)|Q(supplier__name__icontains=term))
    sort=request.GET.get('sort','new')
    products=products.order_by('price','id') if sort=='price' else products.order_by('-created_at','-id')
    page=Paginator(products,12).get_page(request.GET.get('page'))
    now=timezone.now()
    banner=Banner.objects.filter(active=True).filter(Q(starts_at__isnull=True)|Q(starts_at__lte=now)).filter(Q(ends_at__isnull=True)|Q(ends_at__gte=now)).order_by('-id').first()
    category_counts={key:Product.objects.filter(is_published=True,category=key).count() for key,_label in Product.CATEGORIES}
    return render(request,'commerce/shop.html',{'page':page,'q':term,'category':category,'sort':sort,'banner':banner,
        'category_counts':category_counts,'all_product_count':Product.objects.filter(is_published=True).count(),
        'premium':active_premium(request.user)})

def product_detail(request,pk):
    product=get_object_or_404(Product.objects.select_related('supplier','ingredient'),pk=pk,is_published=True)
    return render(request,'commerce/product_detail.html',{'product':product})

@require_POST
def cart_add(request,pk):
    item=get_object_or_404(Product,pk=pk,is_published=True)
    try:qty=int(request.POST.get('quantity','1'))
    except (TypeError,ValueError):qty=0
    if not 1<=qty<=20:
        messages.error(request,'Số lượng phải từ 1 đến 20.')
        return redirect('shop_cart')
    if item.quantity_available<=0:
        messages.error(request,'Sản phẩm đang hết hàng.');return redirect('shop_cart')
    current=_cart(request)
    next_qty=min(qty+int(current.get(str(item.pk),0)),20)
    if next_qty>item.quantity_available:
        messages.error(request,'Số lượng vượt tồn kho.');return redirect('shop_cart')
    current[str(item.pk)]=next_qty;request.session['hk_cart']=current;request.session.modified=True
    messages.success(request,'Đã thêm sản phẩm vào giỏ hàng.')
    return redirect('shop_cart')

def cart_view(request):
    rows,total=_cart_data(request)
    form=CheckoutForm(initial={'recipient_name':request.user.get_full_name()} if request.user.is_authenticated else None)
    return render(request,'commerce/cart.html',{'rows':rows,'total':total,'form':form})

@require_POST
def cart_update(request,pk):
    cart=_cart(request);key=str(pk)
    if key not in cart:raise Http404()
    try:qty=int(request.POST.get('quantity','0'))
    except (ValueError,TypeError):return HttpResponseBadRequest('Số lượng không hợp lệ')
    if not 0<=qty<=20:return HttpResponseBadRequest('Số lượng phải từ 0 đến 20')
    if not qty:cart.pop(key,None)
    else:
        p=get_object_or_404(Product,pk=pk,is_published=True)
        if qty>p.quantity_available:return HttpResponseBadRequest('Số lượng vượt tồn kho')
        cart[key]=qty
    request.session['hk_cart']=cart;request.session.modified=True
    return redirect('shop_cart')

@login_required
@require_POST
def checkout(request):
    form=CheckoutForm(request.POST)
    rows,total=_cart_data(request)
    if not rows:
        messages.error(request,'Giỏ hàng trống.');return redirect('shop_cart')
    if not form.is_valid():return render(request,'commerce/cart.html',{'form':form,'rows':rows,'total':total},status=200)
    with transaction.atomic():
        product_ids=[row['product'].pk for row in rows]
        locked={p.pk:p for p in Product.objects.select_for_update().filter(pk__in=product_ids,is_published=True)}
        if any(row['product'].pk not in locked or locked[row['product'].pk].quantity_available<row['quantity'] for row in rows):
            messages.error(request,'Tồn kho vừa thay đổi, vui lòng kiểm tra lại giỏ hàng.');return redirect('shop_cart')
        # Không trừ kho hoặc xác nhận đã thanh toán khi người dùng chỉ gửi yêu cầu.
        order=Order.objects.create(user=request.user,total_amount=Decimal('0'),**form.cleaned_data)
        amount=Decimal('0')
        for row in rows:
            p=locked[row['product'].pk];qty=row['quantity'];amount+=p.price*qty
            OrderItem.objects.create(order=order,product=p,name_snapshot=p.name,unit_price=p.price,quantity=qty)
        order.total_amount=amount;order.save(update_fields=['total_amount'])
        from .premium_flow import new_order_payment
        payment=new_order_payment(order)
    request.session['hk_cart']={};request.session.modified=True
    messages.success(request,'Đã tạo đơn hàng. Quét mã QR để thanh toán; đơn chỉ được xác nhận sau khi ngân hàng báo giao dịch thành công.')
    return redirect('shop_order_payment',pk=payment.pk)

@login_required
def orders(request):
    page=Paginator(Order.objects.filter(user=request.user).order_by('-created_at').select_related('payment').prefetch_related('lines'),12).get_page(request.GET.get('page'))
    return render(request,'commerce/orders.html',{'page':page})

@require_POST
def partner_redirect(request,pk):
    product=get_object_or_404(Product,pk=pk,is_published=True)
    if not product.affiliate_url:return redirect('shop_detail',pk=product.pk)
    try:
        from .models import validate_web_url
        validate_web_url(product.affiliate_url)
    except Exception:return HttpResponseBadRequest('Liên kết đối tác không hợp lệ')
    import hashlib
    if not request.session.session_key:request.session.create()
    hashed=hashlib.sha256((request.session.session_key+str(pk)).encode()).hexdigest()
    PartnerClick.objects.create(product=product,user=request.user if request.user.is_authenticated else None,session_hash=hashed)
    return HttpResponseRedirect(product.affiliate_url)

@require_POST
def banner_redirect(request,pk):
    banner=get_object_or_404(Banner,pk=pk,active=True)
    if not banner.link:return redirect('shop')
    from .models import validate_web_url
    validate_web_url(banner.link)
    # Banner clicks logged to audit only for meaningful data; no automatic ad revenue.
    from intelligence.models import AuditLog
    AuditLog.objects.create(actor=request.user if request.user.is_authenticated else None,action=f'banner-click:{banner.pk}')
    return HttpResponseRedirect(banner.link)

def premium(request):
    plans=PremiumPlan.objects.filter(active=True).exclude(audience='other').order_by('monthly_price')
    if not plans.exists():plans=PremiumPlan.objects.filter(active=True).order_by('monthly_price')
    current=PremiumSubscription.objects.filter(user=request.user).select_related('plan').order_by('-created_at')[:8] if request.user.is_authenticated else []
    invites=[];seats=[];family_subscription=None
    if request.user.is_authenticated:
        from .models import FamilySeat
        if request.user.email:
            invites=FamilySeat.objects.filter(email__iexact=request.user.email,accepted_at__isnull=True,subscription__status='active',subscription__ends_at__gt=timezone.now()).select_related('subscription__user')
        family_subscription=PremiumSubscription.objects.filter(user=request.user,status='active',ends_at__gt=timezone.now(),plan__audience='family').select_related('plan').order_by('-ends_at').first()
        if family_subscription:seats=family_subscription.family_seats.all()
    return render(request,'commerce/premium.html',{'plans':plans,'current':current,'is_premium':active_premium(request.user),
        'invites':invites,'seats':seats,'family_subscription':family_subscription})

@login_required
@require_POST
def premium_register(request,pk):
    from .premium_flow import new_payment
    plan=get_object_or_404(PremiumPlan,pk=pk,active=True)
    old=PremiumSubscription.objects.filter(user=request.user,status='pending').order_by('-created_at').first()
    if old:
        previous_payment=getattr(old,'payment',None)
        if old.plan_id==plan.pk and previous_payment and previous_payment.status=='pending' and previous_payment.expires_at>timezone.now():
            return redirect('premium_payment',pk=previous_payment.pk)
        if old.plan_id==plan.pk and previous_payment is None:
            return redirect('premium_payment',pk=new_payment(old).pk)
        # Đổi gói hoặc yêu cầu cũ hết hạn: giữ lịch sử, đóng yêu cầu cũ trước khi tạo yêu cầu mới.
        if previous_payment and previous_payment.status=='pending':
            previous_payment.status='expired'
            previous_payment.save(update_fields=['status'])
        old.status='rejected'
        old.save(update_fields=['status'])
    with transaction.atomic():
        s=PremiumSubscription.objects.create(user=request.user,plan=plan,amount_snapshot=plan.monthly_price)
        p=new_payment(s)
    return redirect('premium_payment',pk=p.pk)

def _available_wheel_prizes():
    return WheelPrize.objects.filter(
        active=True,
        weight__gt=0,
    ).filter(
        Q(max_awards=0) | Q(awarded_count__lt=F('max_awards'))
    ).order_by('pk')


@login_required
@never_cache
def wheel(request):
    prize_list=list(_available_wheel_prizes())
    today=WheelSpin.objects.filter(
        user=request.user,
        spin_date=timezone.localdate()
    ).select_related('prize').first()
    return render(request,'commerce/wheel.html',{
        'prizes':prize_list,
        'today_spin':today,
    })


@login_required
@never_cache
def wheel_prizes(request):
    # API để trang vòng quay tự đồng bộ khi admin thêm/sửa/xóa phần thưởng.
    prizes=list(_available_wheel_prizes().values('id','name','description'))
    return JsonResponse({
        'ok':True,
        'prizes':prizes,
        'remaining_count':len(prizes),
    })


@login_required
@require_POST
def wheel_spin(request):
    try:
        spin=spin_once(request.user)
        from .premium_flow import notify
        description=spin.prize.description.strip()
        body=f'Bạn đã nhận được phần thưởng: {spin.prize.name}.'
        if description:
            body+=' Điều kiện sử dụng: '+description
        body+=' Vui lòng xem chi tiết trong mục Thông báo hoặc liên hệ cửa hàng để nhận hướng dẫn.'
        notify(
            request.user,
            'Chúc mừng! Bạn đã trúng thưởng',
            body,
            '/hop-thu/thong-bao/',
            send_email=True,
            kind='reward',
        )
        for staff in get_user_model().objects.filter(is_staff=True,is_active=True):
            notify(
                staff,
                'Khách hàng vừa trúng thưởng',
                f'{request.user.username} nhận được phần thưởng: {spin.prize.name}.',
                '/quan-tri/thuong-mai/phan-thuong/',
                send_email=False,
                kind='reward',
            )
        remaining=list(_available_wheel_prizes().values('id','name','description'))
        return JsonResponse({
            'ok':True,
            'prize':spin.prize.name,
            'prize_id':spin.prize_id,
            'description':description,
            'remaining_prizes':remaining,
            'remaining_count':len(remaining),
            'notification_url':'/hop-thu/thong-bao/',
        })
    except ValueError as exc:
        return JsonResponse({'ok':False,'message':str(exc)},status=400)

# ===== Quản trị: không dùng Django admin reload trang =====
ADMIN_SECTIONS={
    'san-pham':(Product,ProductForm,'Sản phẩm'),
    'nha-cung-cap':(Supplier,SupplierForm,'Nhà cung cấp'),
    'banner':(Banner,BannerForm,'Banner & quảng cáo'),
    'goi-premium':(PremiumPlan,PremiumPlanForm,'Gói Premium'),
    'phan-thuong':(WheelPrize,WheelPrizeForm,'Phần thưởng vòng quay'),
    'thu-chi':(FinanceEntry,FinanceEntryForm,'Sổ thu – chi'),
    'dinh-duong':(NutritionFact,NutritionFactForm,'Dữ liệu dinh dưỡng'),
    'hoa-hong':(PartnerConversion,PartnerConversionForm,'Hoa hồng đối tác đã xác minh'),
}


def _console_ctx(request,title):
    from intelligence.console import base_console_context
    return base_console_context(request,title)

@administrator
def admin_list(request,section):
    if section not in ADMIN_SECTIONS:raise Http404()
    model,form_class,title=ADMIN_SECTIONS[section]
    q=request.GET.get('q','').strip()[:80]
    category=request.GET.get('category','') if section=='san-pham' else ''
    qs=model.objects.all().order_by('-pk')
    if category in dict(Product.CATEGORIES):
        qs=qs.filter(category=category)
    if q and section in ('san-pham','nha-cung-cap','banner','goi-premium','phan-thuong'):
        qs=qs.filter(Q(name__icontains=q) if section in ('san-pham','nha-cung-cap','goi-premium','phan-thuong') else Q(title__icontains=q))
    page=Paginator(qs,15).get_page(request.GET.get('page'))
    ctx={'section':section,'section_title':title,'q':q,'page':page,'category':category}
    ctx.update(_console_ctx(request,'Quản lý '+title))
    return render(request,'commerce/admin_list.html',ctx)

@administrator
def admin_edit(request,section,pk=None):
    if section not in ADMIN_SECTIONS:raise Http404()
    model,form_class,title=ADMIN_SECTIONS[section]
    obj=get_object_or_404(model,pk=pk) if pk is not None else None
    form=form_class(request.POST or None,request.FILES or None,instance=obj)
    if request.method=='POST' and form.is_valid():
        with transaction.atomic():
            record=form.save(commit=False)
            if isinstance(record,FinanceEntry): record.created_by=request.user
            record.save();form.save_m2m()
            if isinstance(record,PartnerConversion):
                FinanceEntry.objects.get_or_create(direction='income',reference='HK_AFF_'+record.partner_order_ref,defaults={
                    'category':'affiliate','amount':record.commission_amount,'occurred_at':record.verified_at,
                    'verified':True,'created_by':request.user,'note':'Báo cáo xác minh từ đối tác'})
        messages.success(request,'Đã lưu dữ liệu.')
        return redirect('commerce_admin_list',section=section)
    ctx={'section':section,'section_title':title,'form':form,'object':obj}
    ctx.update(_console_ctx(request,'Quản lý '+title))
    return render(request,'commerce/admin_form.html',ctx)


@administrator
@require_POST
def admin_delete_wheel_prize(request,pk):
    prize=get_object_or_404(WheelPrize,pk=pk)
    # Không xóa bản ghi đã có lịch sử trúng thưởng; chỉ ẩn khỏi vòng quay.
    if WheelSpin.objects.filter(prize=prize).exists() or prize.awarded_count > 0:
        prize.active=False
        prize.save(update_fields=['active'])
        messages.success(request,'Phần thưởng đã được ẩn khỏi vòng quay. Lịch sử trúng thưởng được giữ nguyên.')
    else:
        prize.delete()
        messages.success(request,'Đã xóa phần thưởng khỏi hệ thống.')
    return redirect('commerce_admin_list',section='phan-thuong')

@administrator
def admin_orders(request):
    page=Paginator(Order.objects.select_related('user','payment').prefetch_related('lines').order_by('-created_at'),15).get_page(request.GET.get('page'))
    ctx={'page':page};ctx.update(_console_ctx(request,'Đơn hàng'))
    return render(request,'commerce/admin_orders.html',ctx)

@administrator
@require_POST
def admin_order_status(request,pk):
    order=get_object_or_404(Order,pk=pk)
    next_status=request.POST.get('status','')
    reference=request.POST.get('payment_reference','')
    try:
        confirm_order(order,next_status,request.user,reference)
        payment=getattr(order,'payment',None)
        if payment and next_status in ('paid','fulfilled') and payment.status=='pending':
            payment.status='paid'
            payment.transaction_id=reference.strip() or None
            payment.received_at=timezone.now()
            payment.save(update_fields=['status','transaction_id','received_at'])
        elif payment and next_status=='cancelled' and payment.status=='pending':
            payment.status='expired'
            payment.save(update_fields=['status'])
    except ValueError as exc:messages.error(request,str(exc))
    else:messages.success(request,'Đã cập nhật trạng thái đơn hàng.')
    return redirect('commerce_admin_orders')

@administrator
def admin_subscriptions(request):
    page=Paginator(PremiumSubscription.objects.select_related('user','plan').order_by('-created_at'),15).get_page(request.GET.get('page'))
    ctx={'page':page};ctx.update(_console_ctx(request,'Đăng ký Premium'))
    return render(request,'commerce/admin_subscriptions.html',ctx)

@administrator
@require_POST
def admin_subscription_status(request,pk):
    item=get_object_or_404(PremiumSubscription,pk=pk)
    action=request.POST.get('action','')
    if action=='reject' and item.status=='pending':
        item.status='rejected';item.save(update_fields=['status'])
        from .premium_flow import notify
        notify(item.user,'Yêu cầu Premium không được thực hiện','Yêu cầu Premium đã bị hủy. Bạn có thể chọn một gói khác.', '/cua-hang/premium/',send_email=True)
        messages.success(request,'Đã hủy yêu cầu chưa thanh toán.')
    else:messages.error(request,'Chỉ hủy được yêu cầu chưa thanh toán; trạng thái trả phí phải do webhook xác minh.')
    return redirect('commerce_admin_subscriptions')

@administrator
def admin_partner_clicks(request):
    clicks=PartnerClick.objects.select_related('product','user').order_by('-occurred_at')
    page=Paginator(clicks,20).get_page(request.GET.get('page'))
    ctx={'page':page,'verified_sales':PartnerConversion.objects.count(),'click_count':clicks.count()}
    ctx.update(_console_ctx(request,'Theo dõi Affiliate'))
    return render(request,'commerce/admin_affiliate.html',ctx)

@administrator
def admin_business(request):
    period=request.GET.get('period','month')
    days={'week':7,'month':30,'quarter':90,'year':365}.get(period,30)
    since=timezone.now()-timedelta(days=days)
    finance=finance_summary(since)
    visitor_count=VisitorDay.objects.filter(day__gte=(timezone.localdate()-timedelta(days=days-1))).values('key_hash').distinct().count()
    orders=Order.objects.filter(created_at__gte=since)
    paid_orders=orders.filter(status__in=['paid','fulfilled']).count()
    buyers=orders.filter(status__in=['paid','fulfilled']).values('user_id').distinct().count()
    if visitor_count:conversion=round(buyers*100/visitor_count,2)
    else:conversion=None
    # Thu nhập theo tháng chỉ lấy dữ liệu chứng từ thực tế đã xác minh.
    from django.utils.dateparse import parse_date
    today=timezone.localdate()
    month_index=today.year*12+(today.month-1)
    months=[]
    for delta in range(5,-1,-1):
        key=month_index-delta
        year=key//12;month=key%12+1
        months.append({'year':year,'month':month,'label':f'T{month}/{year%100:02d}',
                       'premium':Decimal('0'),'affiliate':Decimal('0'),'ads':Decimal('0'),'other':Decimal('0'),'expense':Decimal('0'),'revenue':Decimal('0')})
    source_map={(m['year'],m['month']):m for m in months}
    from datetime import datetime
    first_date=timezone.make_aware(datetime(months[0]['year'],months[0]['month'],1))
    for entry in FinanceEntry.objects.filter(verified=True,occurred_at__gte=first_date).only('occurred_at','direction','category','amount'):
        item=source_map.get((timezone.localtime(entry.occurred_at).year,timezone.localtime(entry.occurred_at).month))
        if not item:continue
        if entry.direction=='expense':item['expense']+=entry.amount
        else:
            item['revenue']+=entry.amount
            category='ads' if entry.category=='advertisement' else entry.category
            item[category if category in ('premium','affiliate','ads') else 'other']+=entry.amount
    largest=max([m['revenue'] for m in months]+[Decimal('1')])
    for m in months:
        for key in ('premium','affiliate','ads','other'):
            m[key+'_pct']=round(m[key]*100/largest,2)
    ctx={'months':months,'period':period,'days':days,**finance,
         'visitor_count':visitor_count,'order_count':orders.count(),'paid_orders':paid_orders,
         'conversion':conversion,'buyers':buyers,
         'premium_active':PremiumSubscription.objects.filter(status='active',ends_at__gt=timezone.now()).count(),
         'premium_pending':PremiumSubscription.objects.filter(status='pending').count(),
         'affiliate_clicks':PartnerClick.objects.filter(occurred_at__gte=since).count(),
         'affiliate_verified':PartnerConversion.objects.filter(verified_at__gte=since).count(),
         'product_count':Product.objects.count(),'supplier_count':Supplier.objects.count(),
         'ad_count':Banner.objects.filter(active=True).count(),
         'wheel_spins':WheelSpin.objects.filter(created_at__gte=since).count(),
         }
    ctx.update(_console_ctx(request,'Kinh doanh và doanh thu'))
    return render(request,'commerce/admin_dashboard.html',ctx)
