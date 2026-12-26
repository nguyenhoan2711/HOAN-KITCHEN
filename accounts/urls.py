from django.urls import path
from django.contrib.auth import views as auth_views
from . import views
from .forms import EmailOrUsernameAuthenticationForm
urlpatterns=[path('dang-ky/',views.register,name='register'),path('dang-nhap/',auth_views.LoginView.as_view(template_name='accounts/form.html', form_class=EmailOrUsernameAuthenticationForm, extra_context={'heading':'Đăng nhập','submit':'Đăng nhập'}),name='login'),path('dang-xuat/',auth_views.LogoutView.as_view(),name='logout'),path('doi-mat-khau/',auth_views.PasswordChangeView.as_view(template_name='accounts/form.html',extra_context={'heading':'Đổi mật khẩu','submit':'Cập nhật'},success_url='/tai-khoan/ho-so/'),name='password_change'),path('ho-so/',views.profile,name='profile'),path('cai-dat/',views.settings_page,name='settings_page')]
