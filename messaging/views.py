from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, render, redirect
from django.utils import timezone
from django.views.decorators.http import require_POST
from .models import Conversation, ChatMessage, Notification
from commerce.premium_flow import notify

@login_required
def inbox(request):
    # Giữ URL cũ và nội dung thông báo cho các liên kết/kiểm thử phiên bản trước.
    return notifications_inbox(request)


@login_required
def messages_inbox(request):
    conversations=Conversation.objects.select_related('customer').order_by('-updated_at')
    if not request.user.is_staff:
        conversations=conversations.filter(customer=request.user)
    return render(request,'messaging/messages.html',{'conversations':conversations[:80]})


@login_required
def notifications_inbox(request):
    notices=Notification.objects.filter(recipient=request.user).exclude(kind='message').order_by('-created_at')[:100]
    email_history=Notification.objects.filter(title__icontains='Premium').select_related('recipient').order_by('-created_at')[:40] if request.user.is_staff else []
    return render(request,'messaging/inbox.html',{'notices':notices,'email_history':email_history})


@login_required
@require_POST
def create_conversation(request):
    subject=request.POST.get('subject','').strip()[:160] or 'Hỗ trợ HOAN KITCHEN'
    if request.user.is_staff and request.POST.get('username'):
        target=get_user_model().objects.filter(username__iexact=request.POST['username'].strip()).first()
        if not target:return JsonResponse({'ok':False,'message':'Không tìm thấy tài khoản'},status=400)
    else:target=request.user
    conversation=Conversation.objects.create(customer=target,subject=subject)
    if target!=request.user:notify(target,'Tin nhắn mới từ HOAN KITCHEN',subject,'/hop-thu/hoi-thoai/'+str(conversation.pk)+'/',kind='message')
    return redirect('hk_conversation',pk=conversation.pk)

@login_required
def conversation(request,pk):
    thread=get_object_or_404(Conversation.objects.select_related('customer'),pk=pk)
    if not request.user.is_staff and thread.customer_id!=request.user.pk:raise Http404()
    Notification.objects.filter(
        recipient=request.user,
        kind='message',
        url=f'/hop-thu/hoi-thoai/{pk}/',
        read_at__isnull=True,
    ).update(read_at=timezone.now())
    return render(request,'messaging/thread.html',{'thread':thread,'lines':thread.messages.select_related('sender').order_by('created_at')[:200], 'last_message_id':(thread.messages.order_by('-pk').values_list('pk',flat=True).first() or 0)})

@login_required
@require_POST
def send_message(request,pk):
    thread=get_object_or_404(Conversation,pk=pk)
    if not request.user.is_staff and thread.customer_id!=request.user.pk:raise Http404()
    body=request.POST.get('text','').strip()
    if not body or len(body)>3000:
        return JsonResponse({'ok':False,'message':'Tin nhắn từ 1 đến 3000 ký tự'},status=400)
    ChatMessage.objects.create(conversation=thread,sender=request.user,text=body)
    thread.save(update_fields=['updated_at'])
    if request.user.pk!=thread.customer_id:
        notify(thread.customer,'Bạn có tin nhắn hỗ trợ mới',body[:180],f'/hop-thu/hoi-thoai/{pk}/',kind='message')
    else:
        staff=get_user_model().objects.filter(is_staff=True,is_active=True).exclude(pk=request.user.pk)[:20]
        for u in staff:notify(u,'Khách hàng gửi tin nhắn',f'{request.user.username}: {body[:150]}',f'/hop-thu/hoi-thoai/{pk}/',kind='message')
    return redirect('hk_conversation',pk=pk)

@login_required
@require_POST
def mark_notification(request,pk):
    obj=get_object_or_404(Notification,pk=pk,recipient=request.user)
    if not obj.read_at:obj.read_at=timezone.now();obj.save(update_fields=['read_at'])
    if request.headers.get('Accept')=='application/json':return JsonResponse({'ok':True})
    return redirect('hk_notifications')

@user_passes_test(lambda u: u.is_authenticated and u.is_staff)
@require_POST
def admin_announcement(request):
    username=request.POST.get('username','').strip()
    title=request.POST.get('title','').strip()[:180]
    body=request.POST.get('body','').strip()[:2000]
    if not title or not body:return JsonResponse({'ok':False,'message':'Thiếu tiêu đề/nội dung'},status=400)
    if username:
        user=get_user_model().objects.filter(username__iexact=username).first()
        if not user:
            return JsonResponse({'ok':False,'message':'Không tìm thấy tài khoản'},status=400)
        notify(user,title,body,send_email=True,kind='event')
        messages.success(request,'Đã gửi thông báo cho tài khoản '+user.username+'.')
    else:
        recipients=get_user_model().objects.filter(is_active=True,is_staff=False)
        sent=0
        for user in recipients.iterator():
            notify(user,title,body,kind='event')
            sent+=1
        messages.success(request,f'Đã gửi thông báo trên website cho {sent} khách hàng.')
    return redirect('hk_notifications')

@login_required
def thread_updates(request,pk):
    thread=get_object_or_404(Conversation,pk=pk)
    if not request.user.is_staff and thread.customer_id!=request.user.pk:raise Http404()
    try:last=max(0,int(request.GET.get('after','0')))
    except (ValueError,TypeError):last=0
    Notification.objects.filter(
        recipient=request.user,
        kind='message',
        url=f'/hop-thu/hoi-thoai/{pk}/',
        read_at__isnull=True,
    ).update(read_at=timezone.now())
    messages=thread.messages.filter(pk__gt=last).select_related('sender').order_by('pk')[:50]
    return JsonResponse({'messages':[{'id':m.pk,'sender':m.sender.username,'mine':m.sender_id==request.user.pk,
                            'text':m.text,'time':timezone.localtime(m.created_at).strftime('%d/%m/%Y %H:%M')}
                           for m in messages]})

@login_required
def unread_notification_count(request):
    unread=Notification.objects.filter(recipient=request.user,read_at__isnull=True)
    return JsonResponse({
        'unread':unread.exclude(kind='message').count(),
        'unread_messages':unread.filter(kind='message').count(),
    })
