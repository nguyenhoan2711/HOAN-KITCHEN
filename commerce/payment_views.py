import secrets
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponse, HttpResponseNotAllowed
from django.shortcuts import get_object_or_404,render,redirect
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.utils import timezone
from .models import PremiumPayment, PremiumSubscription, FamilySeat, OrderPayment
from .premium_flow import qr_url, confirm_verified_payment, handle_webhook, notify
from django.contrib.auth import get_user_model
from django.db import transaction

@login_required
def payment_page(request,pk):
    p=get_object_or_404(PremiumPayment.objects.select_related('subscription__plan'),pk=pk,subscription__user=request.user)
    return render(request,'commerce/payment.html',{'payment':p,'qr_url':qr_url(p),
        'bank_ready':bool(qr_url(p)), 'demo_enabled':settings.PREMIUM_DEMO_PAYMENTS})

@login_required
def payment_status(request,pk):
    p=get_object_or_404(PremiumPayment,pk=pk,subscription__user=request.user)
    return JsonResponse({'status':p.status,'verified':p.status in ('paid','demo'),'expires_at':p.expires_at.isoformat()})

@login_required
def order_payment_page(request,pk):
    payment=get_object_or_404(OrderPayment.objects.select_related('order','order__user'),pk=pk,order__user=request.user)
    if payment.status=='pending' and payment.expires_at<=timezone.now():
        payment.status='expired'
        payment.save(update_fields=['status'])
    return render(request,'commerce/order_payment.html',{'payment':payment,'order':payment.order,
        'qr_url':qr_url(payment),'bank_ready':bool(qr_url(payment))})


@login_required
def order_payment_status(request,pk):
    payment=get_object_or_404(OrderPayment,pk=pk,order__user=request.user)
    if payment.status=='pending' and payment.expires_at<=timezone.now():
        payment.status='expired'
        payment.save(update_fields=['status'])
    return JsonResponse({'status':payment.status,'verified':payment.status=='paid',
                         'expires_at':payment.expires_at.isoformat()})


@csrf_exempt
@require_POST
def signed_payment_callback(request):
    """Only provider-side events signed with a configured strong secret; not a user UI endpoint."""
    try:p=handle_webhook(request.body,request.headers.get('X-HK-Signature',''))
    except PermissionError:return JsonResponse({'ok':False,'error':'Unauthorized'},status=403)
    except ValueError as exc:return JsonResponse({'ok':False,'error':str(exc)},status=400)
    return JsonResponse({'ok':True,'order_code':p.order_code,'status':p.status})

@login_required
@require_POST
def demo_payment(request,pk):
    if not settings.PREMIUM_DEMO_PAYMENTS:return JsonResponse({'ok':False},status=404)
    p=get_object_or_404(PremiumPayment,pk=pk,subscription__user=request.user)
    try:confirm_verified_payment(p,'DEMO-'+p.order_code,demo=True)
    except ValueError as exc:return JsonResponse({'ok':False,'error':str(exc)},status=400)
    return redirect('premium')

@login_required
@require_POST
def invite_family(request):
    s=PremiumSubscription.objects.filter(user=request.user,status='active',ends_at__gt=timezone.now(),plan__audience='family').select_related('plan').order_by('-ends_at').first()
    if not s:return JsonResponse({'ok':False,'message':'Bạn chưa có gói gia đình đang sử dụng'},status=403)
    email=request.POST.get('email','').strip().lower()
    from django.core.validators import validate_email
    from django.core.exceptions import ValidationError
    try:validate_email(email)
    except ValidationError:return JsonResponse({'ok':False,'message':'Email không hợp lệ'},status=400)
    if email==request.user.email.lower():return JsonResponse({'ok':False,'message':'Bạn đã là chủ gói'},status=400)
    with transaction.atomic():
        sub=PremiumSubscription.objects.select_for_update().get(pk=s.pk)
        if sub.family_seats.count()>=max(0,sub.plan.seats-1):
            return JsonResponse({'ok':False,'message':'Đã đủ số thành viên'},status=400)
        seat,created=FamilySeat.objects.get_or_create(subscription=sub,email=email)
    users=get_user_model().objects.filter(email__iexact=email)
    for user in users:
        notify(user,'Lời mời tham gia gói Premium gia đình',
           f'{request.user.username} đã mời bạn tham gia gói {sub.plan.name}. Hãy vào Premium để xác nhận.', '/cua-hang/premium/',send_email=True)
    return redirect('premium')

@login_required
@require_POST
def accept_family(request,pk):
    seat=get_object_or_404(FamilySeat,pk=pk,email__iexact=request.user.email,
        subscription__status='active',subscription__ends_at__gt=timezone.now())
    if not seat.accepted_at:
        seat.user=request.user;seat.accepted_at=timezone.now();seat.save(update_fields=['user','accepted_at'])
    return redirect('premium')
