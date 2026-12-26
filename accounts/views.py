from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.shortcuts import render,redirect
from django.http import JsonResponse
from .forms import RegisterForm,ProfileForm,AccountInfoForm,AvatarForm,SettingsForm
from .models import Profile
from recipes.models import Favorite

def register(request):
 form=RegisterForm(request.POST or None)
 if request.method=='POST' and form.is_valid():
  user=form.save();Profile.objects.get_or_create(user=user);login(request,user);return redirect('profile')
 return render(request,'accounts/form.html',{'form':form,'heading':'Tạo tài khoản','submit':'Đăng ký'})
@login_required
def profile(request):
 obj,_=Profile.objects.get_or_create(user=request.user)
 form=ProfileForm(request.POST if request.method=='POST' and request.POST.get('form_kind')=='preferences' else None,instance=obj)
 account_form=AccountInfoForm(request.POST if request.method=='POST' and request.POST.get('form_kind')=='account' else None,instance=request.user)
 if request.method=='POST' and request.POST.get('form_kind')=='account' and account_form.is_valid():
  account_form.save();return JsonResponse({'ok':True,'message':'Đã lưu thông tin cá nhân.'}) if request.headers.get('X-Requested-With')=='PartialAction' else redirect('profile')
 if request.method=='POST' and request.POST.get('form_kind')=='preferences' and form.is_valid():
  form.save()
  return JsonResponse({'ok':True,'message':'Đã lưu sở thích.'}) if request.headers.get('X-Requested-With')=='PartialAction' else redirect('profile')
 if request.method=='POST' and request.headers.get('X-Requested-With')=='PartialAction':
  invalid=account_form if request.POST.get('form_kind')=='account' else form
  return JsonResponse({'ok':False,'message':'Thông tin chưa hợp lệ.','errors':invalid.errors.get_json_data()},status=400)
 if request.method=='POST' and request.POST.get('form_kind')=='avatar':
  avatar_form=AvatarForm(request.POST,request.FILES,instance=obj)
  if avatar_form.is_valid():
   avatar_form.save();return redirect('profile')
 else:avatar_form=AvatarForm(instance=obj)
 favorites=Favorite.objects.filter(user=request.user).select_related('recipe')
 return render(request,'accounts/profile.html',{'form':form,'account_form':account_form,'favorites':favorites,'avatar_form':avatar_form,'profile_obj':obj})

@login_required
def settings_page(request):
 obj,_=Profile.objects.get_or_create(user=request.user)
 form=SettingsForm(request.POST or None,request.FILES or None,instance=obj)
 if request.method=='POST' and form.is_valid():
  form.save();return redirect('settings_page')
 return render(request,'accounts/settings.html',{'settings_form':form,'profile_obj':obj})
