from django import forms
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib.auth.models import User
from .models import Profile

class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=True, label='Email')

    class Meta:
        model = User
        fields = ['username', 'email', 'password1', 'password2']
        labels = {
            'username': 'Tên đăng nhập',
            'password1': 'Mật khẩu',
            'password2': 'Xác nhận mật khẩu',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].help_text = 'Dùng để đăng nhập vào HOAN KITCHEN.'
        self.fields['password1'].help_text = 'Mật khẩu nên có chữ, số và ký tự đặc biệt.'
        self.fields['password2'].help_text = 'Nhập lại mật khẩu để xác nhận.'
        self.fields['password1'].error_messages['required'] = 'Vui lòng nhập mật khẩu.'
        self.fields['password2'].error_messages['required'] = 'Vui lòng xác nhận mật khẩu.'

    def clean_email(self):
        email = self.cleaned_data['email'].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('Email đã được sử dụng.')
        return email

class ProfileForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ['group', 'region', 'preferences', 'avoid_ingredients', 'budget', 'max_minutes']
        labels = {
            'group': 'Nhóm người dùng',
            'region': 'Khu vực / nơi sinh sống',
            'preferences': 'Sở thích ẩm thực',
            'avoid_ingredients': 'Nguyên liệu cần tránh',
            'budget': 'Ngân sách dự kiến cho một bữa (VNĐ)',
            'max_minutes': 'Thời gian nấu tối đa (phút)',
        }
        help_texts = {
            'region': 'Ví dụ: Thái Nguyên, Hà Nội, TP. Hồ Chí Minh.',
            'preferences': 'Nhập các món hoặc khẩu vị yêu thích, phân cách bằng dấu phẩy.',
            'avoid_ingredients': 'Nhập dị ứng hoặc nguyên liệu không dùng, phân cách bằng dấu phẩy.',
            'budget': 'Số tiền tối đa bạn muốn chi cho một món hoặc một bữa.',
            'max_minutes': 'Giúp hệ thống ưu tiên món ăn phù hợp quỹ thời gian của bạn.',
        }
        widgets = {
            'group': forms.Select(attrs={'class': 'form-select'}),
            'region': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ví dụ: Thái Nguyên'}),
            'preferences': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Ví dụ: món thanh đạm, ít dầu mỡ, thích nấm...'}),
            'avoid_ingredients': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Ví dụ: hải sản, đậu phộng...'}),
            'budget': forms.NumberInput(attrs={'class': 'form-control', 'min': 0, 'step': 1000}),
            'max_minutes': forms.NumberInput(attrs={'class': 'form-control', 'min': 1, 'max': 300}),
        }

class AccountInfoForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email']
        labels = {
            'first_name': 'Họ',
            'last_name': 'Tên',
            'email': 'Email',
        }
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Nhập họ'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Nhập tên'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'tenban@example.com'}),
        }

    def clean_email(self):
        value = self.cleaned_data.get('email', '').strip().lower()
        if value and User.objects.filter(email__iexact=value).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Email đã được sử dụng.')
        return value


class EmailOrUsernameAuthenticationForm(AuthenticationForm):
    """Cho phép đăng nhập bằng tên tài khoản hoặc email."""
    username = forms.CharField(
        label='Tên đăng nhập hoặc email',
        widget=forms.TextInput(attrs={
            'autofocus': True,
            'autocomplete': 'username',
            'class': 'form-control',
            'placeholder': 'Nhập tên đăng nhập hoặc email',
        }),
    )

    def clean(self):
        username = (self.cleaned_data.get('username') or '').strip()
        if username:
            # Tra cứu bằng model User mặc định của Django, trước khi gọi backend.
            from django.contrib.auth import get_user_model
            UserModel = get_user_model()
            lookup = {'email__iexact': username} if '@' in username else {'username__iexact': username}
            matches = UserModel._default_manager.filter(**lookup)
            if matches.count() == 1:
                self.cleaned_data['username'] = matches.first().get_username()
            elif matches.count() > 1:
                raise forms.ValidationError(
                    'Email này đang được dùng cho nhiều tài khoản. Vui lòng đăng nhập bằng tên tài khoản.'
                )
        return super().clean()


class AvatarForm(forms.ModelForm):
    class Meta:
        model=Profile
        fields=['avatar']
        widgets={'avatar':forms.ClearableFileInput(attrs={'accept':'image/jpeg,image/png,image/webp','class':'form-control'})}
    def clean_avatar(self):
        value=self.cleaned_data.get('avatar')
        if value and value.size>3*1024*1024:raise forms.ValidationError('Ảnh đại diện tối đa 3 MB.')
        if value and value.name.rsplit('.',1)[-1].lower() not in ('jpg','jpeg','png','webp'):raise forms.ValidationError('Chỉ nhận JPG, PNG hoặc WebP.')
        return value

class SettingsForm(forms.ModelForm):
    class Meta:
        model=Profile
        fields=['cover','theme','language','email_notifications']
        labels={'cover':'Ảnh bìa hồ sơ','theme':'Chế độ hiển thị','language':'Ngôn ngữ','email_notifications':'Email thông báo'}
        widgets={'cover':forms.ClearableFileInput(attrs={'accept':'image/jpeg,image/png,image/webp','class':'form-control'}),
                 'theme':forms.Select(attrs={'class':'form-select'}),
                 'language':forms.Select(attrs={'class':'form-select'}),
                 'email_notifications':forms.CheckboxInput(attrs={'class':'form-check-input'})}
    def clean_cover(self):
        value=self.cleaned_data.get('cover')
        if value and value.size>5*1024*1024:raise forms.ValidationError('Ảnh bìa tối đa 5 MB.')
        if value and value.name.rsplit('.',1)[-1].lower() not in ('jpg','jpeg','png','webp'):raise forms.ValidationError('Chỉ nhận JPG, PNG hoặc WebP.')
        return value
