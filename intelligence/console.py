from datetime import timedelta, datetime, date
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.contrib.auth.models import User, Group, Permission
from django.db.models import Count
from django.db import transaction
from django.forms import inlineformset_factory
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from recipes.models import RecipeIngredient, Step
from django.core.paginator import Paginator
from django.http import JsonResponse, HttpResponseForbidden, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from recipes.models import Recipe, Category, Ingredient, Review, Favorite, Activity
from planner.models import MealPlan, ShoppingItem
from .models import AuditLog

staff_only = user_passes_test(lambda u: u.is_authenticated and u.is_active and u.is_staff, login_url='login')
admin_only = user_passes_test(lambda u: u.is_authenticated and u.is_active and u.is_superuser, login_url='login')

SECTIONS = {
    'cong-thuc': (Recipe, 'Công thức', ['title', 'slug', 'summary', 'image', 'image_file', 'category', 'region', 'season', 'diet', 'difficulty', 'minutes', 'budget', 'servings', 'video_file', 'published']),
    'danh-muc': (Category, 'Danh mục', ['name', 'slug']),
    'nguyen-lieu': (Ingredient, 'Nguyên liệu', ['name']),
    'binh-luan': (Review, 'Đánh giá & bình luận', ['user','recipe','rating','comment','approved']),
    'thuc-don': (MealPlan, 'Thực đơn của thành viên', ['user', 'recipe', 'date', 'meal', 'servings']),
}

FIELD_LABELS = {
    'title': 'Tên công thức',
    'slug': 'Slug / đường dẫn ngắn',
    'summary': 'Mô tả ngắn',
    'image': 'Liên kết ảnh',
    'image_file': 'Tải ảnh món ăn từ máy',
    'category': 'Danh mục',
    'region': 'Vùng miền',
    'season': 'Mùa phù hợp',
    'diet': 'Chế độ ăn',
    'difficulty': 'Độ khó',
    'minutes': 'Thời gian (phút)',
    'budget': 'Ngân sách (VNĐ)',
    'servings': 'Khẩu phần',
    'video_file': 'Video hướng dẫn (tải từ máy tính)',
    'published': 'Hiển thị công khai',
    'name': 'Tên',
    'approved': 'Duyệt hiển thị',
    'user': 'Thành viên',
    'recipe': 'Công thức',
    'date': 'Ngày',
    'meal': 'Bữa ăn',
    'username': 'Tên đăng nhập',
    'first_name': 'Họ',
    'last_name': 'Tên',
    'email': 'Email',
    'is_active': 'Trạng thái hoạt động',
    'password': 'Mật khẩu',
    'comment': 'Nội dung đánh giá',
    'rating': 'Số sao (1–5)',
    'amount': 'Định lượng',
    'unit': 'Đơn vị',
    'instruction': 'Cách thực hiện',
    'number': 'Bước số',
    'DELETE': 'Xóa dòng này',

}

FIELD_HELP = {
    'slug': 'Chỉ nên dùng chữ thường, số và dấu gạch ngang. Ví dụ: pho-bo-ha-noi.',
    'image': 'Dán đường dẫn ảnh có quyền sử dụng hoặc chọn tải ảnh bên dưới.',
    'image_file': 'Ảnh JPG/PNG/WebP tối đa 5 MB, ưu tiên ảnh tự chụp.',
    'video_file': 'Chọn video có sẵn trong máy tính (MP4, WebM hoặc OGV), tối đa 200 MB. Video sẽ hiển thị trên trang công thức, ngay phía trên các bước thực hiện.',
    'budget': 'Số tiền ước tính cho toàn bộ món ăn.',
}

def may_manage(user, model, action='view'):
    return user.is_superuser or user.has_perm(f'{model._meta.app_label}.{action}_{model._meta.model_name}')

def audit(request, action):
    AuditLog.objects.create(actor=request.user, action=action[:160])

def sidebar_items(request):
    content_items = []
    for key, (model, label, _) in SECTIONS.items():
        if may_manage(request.user, model):
            content_items.append({'key': key, 'label': label, 'url_name': 'console_records'})
    account_items = []
    if request.user.is_superuser:
        account_items = [
            {'key': 'nhan-vien', 'label': 'Nhân viên', 'url_name': 'console_employees'},
            {'key': 'tai-khoan', 'label': 'Tài khoản người dùng', 'url_name': 'console_users'},
            {'key': 'tuong-tac', 'label': 'Yêu thích & chia sẻ', 'url_name': 'console_engagement'},
        ]
    return {'content_items': content_items, 'account_items': account_items}

def base_console_context(request, title='Điều hành'):
    return {
        'console_title': title,
        **sidebar_items(request),
        'section_counts': {
            'cong-thuc': Recipe.objects.count(),
            'danh-muc': Category.objects.count(),
            'nguyen-lieu': Ingredient.objects.count(),
            'binh-luan': Review.objects.count(),
            'thuc-don': MealPlan.objects.count(),
            'nhan-vien': User.objects.filter(is_staff=True, is_superuser=False).count(),
            'tai-khoan': User.objects.count(),
            'tuong-tac': Favorite.objects.count() + Activity.objects.filter(kind='share').count(),
        }
    }

def period_info(request):
    value = request.GET.get('period', 'week')
    days = {'day': 1, 'week': 7, 'month': 30, 'quarter': 90}.get(value, 7)
    return value if value in ('day', 'week', 'month', 'quarter') else 'week', days

def _favorite_date_key(value):
    """Đưa thời điểm về ngày địa phương, bỏ qua giá trị ngày thiếu/hỏng.

    MySQL có thể trả NULL cho phép đổi múi giờ trong truy vấn theo ngày nếu
    máy chủ chưa nạp bảng timezone. Không phụ thuộc vào chuyển đổi đó.
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        if timezone.is_aware(value):
            value = timezone.localtime(value)
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return None


def report_data(request):
    period, days = period_info(request)
    since = timezone.now() - timedelta(days=days)
    favorites = Favorite.objects.filter(created_at__gte=since)
    activities = Activity.objects.filter(occurred_at__gte=since)
    # Gom ngày ở Python để hoạt động cả khi MySQL chưa cấu hình timezone tables.
    by_date = {}
    for created_at in favorites.values_list('created_at', flat=True).iterator(chunk_size=2000):
        key = _favorite_date_key(created_at)
        if key is not None:
            by_date[key] = by_date.get(key, 0) + 1
    dates = [(timezone.localdate() - timedelta(days=i)).isoformat() for i in range(days - 1, -1, -1)]
    daily = [{'date': d, 'total': by_date.get(d, 0)} for d in dates]
    top = list(favorites.values('recipe__title').annotate(total=Count('id')).order_by('-total', 'recipe__title')[:8])
    return {'period': period, 'days': days, 'favorites': favorites.count(), 'views': activities.filter(kind='view').count(), 'searches': activities.filter(kind='search').count(), 'daily': daily, 'top': top}

@staff_only
def dashboard(request):
    ctx = {
        'data': report_data(request),
        'recipe_count': Recipe.objects.count(),
        'published_recipe_count': Recipe.objects.filter(published=True).count(),
        'draft_recipe_count': Recipe.objects.filter(published=False).count(),
        'latest_recipes': Recipe.objects.select_related('category').order_by('-created_at')[:8],
        'member_count': User.objects.filter(is_staff=False).count(),
        'staff_count': User.objects.filter(is_staff=True).count(),
        'pending': Review.objects.filter(approved=False).count(),
        'recent': AuditLog.objects.order_by('-occurred_at')[:12],
        'favorite_count': Favorite.objects.count(),
        'category_count': Category.objects.count(),
        'ingredient_count': Ingredient.objects.count(),
        'mealplan_count': MealPlan.objects.count(),
        'shopping_count': ShoppingItem.objects.count(),
    }
    ctx.update(base_console_context(request, 'Bảng điều hành quản trị'))
    return render(request, 'intelligence/console_dashboard.html', ctx)

@staff_only
def engagement(request):
    if not request.user.is_superuser:
        return HttpResponseForbidden('Chỉ quản trị viên có quyền xem lịch sử người dùng.')
    term = (request.GET.get('q') or '').strip()[:80]
    kind = request.GET.get('kind', 'favorites')
    if kind == 'shares':
        qs = Activity.objects.filter(kind='share').select_related('user', 'recipe').order_by('-occurred_at')
        if term:
            from django.db.models import Q
            qs = qs.filter(Q(recipe__title__icontains=term) | Q(user__username__icontains=term))
    else:
        kind = 'favorites'
        qs = Favorite.objects.select_related('user', 'recipe').order_by('-created_at')
        if term:
            from django.db.models import Q
            qs = qs.filter(Q(recipe__title__icontains=term) | Q(user__username__icontains=term))
    page = Paginator(qs, 30).get_page(request.GET.get('page', 1))
    ctx = {'kind': kind, 'entries': page, 'page_obj': page, 'q': term,
           'total_records': qs.count(), 'total_favorites': Favorite.objects.count(),
           'total_shares': Activity.objects.filter(kind='share').count()}
    ctx.update(base_console_context(request, 'Lượt yêu thích và chia sẻ'))
    return render(request, 'intelligence/console_engagement.html', ctx)

@staff_only
def metrics(request):
    return JsonResponse(report_data(request))

@staff_only
def records(request, section):
    if section not in SECTIONS:
        raise Http404()
    model, label, fields = SECTIONS[section]
    if not may_manage(request.user, model):
        return HttpResponseForbidden('Bạn không có quyền xem dữ liệu này.')
    qs = model.objects.all().order_by('pk' if section == 'cong-thuc' else '-pk')
    if section == 'cong-thuc':
        qs = qs.select_related('category')
    # Trang quản trị công thức mặc định hiển thị toàn bộ thư viện theo ID tăng dần.
    status = request.GET.get('status', 'all') if section == 'cong-thuc' else ''
    if section == 'cong-thuc':
        if status == 'published':
            qs = qs.filter(published=True)
        elif status == 'draft':
            qs = qs.filter(published=False)
        else:
            status = 'all'
    search = (request.GET.get('q') or '').strip()[:100]
    if search:
        from django.db.models import Q
        if section == 'cong-thuc':
            qs = qs.filter(Q(title__icontains=search) | Q(summary__icontains=search) | Q(items__ingredient__name__icontains=search)).distinct()
        elif section in ('danh-muc', 'nguyen-lieu'):
            qs = qs.filter(name__icontains=search)
        elif section == 'binh-luan':
            qs = qs.filter(Q(comment__icontains=search) | Q(recipe__title__icontains=search) | Q(user__username__icontains=search))
        elif section == 'thuc-don':
            qs = qs.filter(Q(recipe__title__icontains=search) | Q(user__username__icontains=search))
    page = Paginator(qs, 20).get_page(request.GET.get('page'))
    def date_value(item):
        # Không ngụy tạo thời điểm tạo cho các bảng không lưu thông tin này.
        if section == 'thuc-don':
            return item.date
        return getattr(item, 'created_at', None)
    items = [{
        'stt': page.start_index() + index,
        'object': item,
        'date': date_value(item),
        'image_url': (item.photo_url if section == 'cong-thuc' else ''),
        'category_name': (item.category.name if section == 'cong-thuc' and item.category_id else ''),
        'published': (item.published if section == 'cong-thuc' else None),
    } for index, item in enumerate(page.object_list)]
    dates_with_values = [x['date'] for x in items if x['date'] is not None]
    latest = max(dates_with_values) if dates_with_values else None
    ctx = {
        'section': section,
        'label': label,
        'rows': items, 'page_obj': page, 'page_range': page.paginator.get_elided_page_range(page.number, on_each_side=2, on_ends=1), 'total_records': qs.count(), 'latest_date': latest, 'q': search, 'status': status,
        'can_add': may_manage(request.user, model, 'add'),
        'can_change': may_manage(request.user, model, 'change'),
        'can_delete': may_manage(request.user, model, 'delete'),
        'model_name': model.__name__,
    }
    ctx.update(base_console_context(request, f'Quản lý {label}'))
    return render(request, 'intelligence/console_list.html', ctx)

@staff_only
def edit_record(request, section, pk=None):
    if section not in SECTIONS:
        raise Http404()
    model, label, fields = SECTIONS[section]
    action = 'change' if pk is not None else 'add'
    if not may_manage(request.user, model, action):
        return HttpResponseForbidden('Không đủ quyền thực hiện.')
    obj = get_object_or_404(model, pk=pk) if pk is not None else None
    if section == 'binh-luan' and not request.user.is_superuser:
        fields = ['approved']
    form_class = forms.modelform_factory(model, fields=fields)
    form = form_class(request.POST or None, request.FILES or None, instance=obj)
    if section == 'cong-thuc':
        from django.core.exceptions import ValidationError
        def validate_photo(value):
            if value and value.size > 5 * 1024 * 1024:
                raise ValidationError('Ảnh không được vượt quá 5 MB.')
        form.fields['image_file'].validators.append(validate_photo)
    for name, field in form.fields.items():
        field.label = FIELD_LABELS.get(name, field.label)
        if name in FIELD_HELP:
            field.help_text = FIELD_HELP[name]
        if isinstance(field.widget, forms.widgets.Select):
            field.widget.attrs['class'] = 'form-select'
        elif isinstance(field.widget, forms.widgets.CheckboxInput):
            field.widget.attrs['class'] = 'form-check-input'
        else:
            field.widget.attrs['class'] = 'form-control'
    ingredient_set = step_set = None
    if section == 'cong-thuc':
        IngredientSet = inlineformset_factory(
            Recipe, RecipeIngredient, fields=['ingredient', 'amount', 'unit'],
            extra=1, can_delete=True
        )
        StepSet = inlineformset_factory(
            Recipe, Step, fields=['number', 'instruction'],
            extra=1, can_delete=True
        )
        ingredient_set = IngredientSet(request.POST or None, instance=obj, prefix='nguyenlieu')
        step_set = StepSet(request.POST or None, instance=obj, prefix='buocnau')
        ingredient_labels = {'ingredient': 'Tên nguyên liệu', 'amount': 'Số lượng', 'unit': 'Đơn vị tính', 'DELETE': 'Xóa nguyên liệu này'}
        step_labels = {'number': 'Bước số', 'instruction': 'Hướng dẫn từng bước', 'DELETE': 'Xóa bước này'}
        for group, labels in ((ingredient_set, ingredient_labels), (step_set, step_labels)):
            for row in group:
                for field in row.visible_fields():
                    field.field.label = labels.get(field.name, field.field.label)
                    field.field.widget.attrs.setdefault('class', 'form-control')
                    if field.name == 'amount':
                        field.field.widget.attrs.setdefault('placeholder', 'Ví dụ: 200')
                    elif field.name == 'unit':
                        field.field.widget.attrs.setdefault('placeholder', 'g, ml, thìa cà phê...')
                    elif field.name == 'instruction':
                        field.field.widget.attrs.setdefault('rows', 3)
                        field.field.widget.attrs.setdefault('placeholder', 'Mô tả rõ thao tác, thời gian và dấu hiệu món đã chín...')
    if request.method == 'POST' and form.is_valid():
        if section != 'cong-thuc' or (ingredient_set.is_valid() and step_set.is_valid()):
            with transaction.atomic():
                item = form.save()
                if section == 'cong-thuc':
                    ingredient_set.instance = item
                    step_set.instance = item
                    ingredient_set.save()
                    step_set.save()
                audit(request, f'{action} {label}: {item.pk}')
            messages.success(request, 'Đã lưu dữ liệu.')
            return redirect('console_records', section)
    ctx = {'form': form, 'label': label, 'section': section, 'is_edit': pk is not None,
           'record': obj, 'ingredient_set': ingredient_set, 'step_set': step_set}

    ctx.update(base_console_context(request, ('Sửa ' if pk is not None else 'Thêm ') + label.lower()))
    return render(request, 'intelligence/console_form.html', ctx)

@staff_only
@require_POST
def delete_record(request, section, pk):
    if section not in SECTIONS:
        raise Http404()
    model, label, fields = SECTIONS[section]
    if not may_manage(request.user, model, 'delete'):
        return HttpResponseForbidden('Không đủ quyền xóa.')
    obj = get_object_or_404(model, pk=pk)
    try:
        obj.delete()
        audit(request, f'delete {label}: {pk}')
        messages.success(request, 'Đã xóa bản ghi.')
    except Exception:
        messages.error(request, 'Không thể xóa vì dữ liệu đang được sử dụng. Hãy kiểm tra các liên kết trước.')
    return redirect('console_records', section)

ROLE_PERMISSIONS = {
    'viewer': [(Recipe, ['view']), (Category, ['view']), (Ingredient, ['view']), (Review, ['view']), (MealPlan, ['view'])],
    'content': [(Recipe, ['view','add','change']), (Category, ['view','add','change']), (Ingredient, ['view','add','change'])],
    'moderator': [(Recipe, ['view']), (Review, ['view','change'])],
    'planner': [(Recipe, ['view']), (MealPlan, ['view','add','change','delete'])],
    'full': [(model, ['view','add','change','delete']) for model in (Recipe,Category,Ingredient,Review,MealPlan)],
}

def assign_employee_role(person, role):
    roles = {'viewer':'Chỉ xem nội dung', 'content':'Biên tập nội dung',
             'moderator':'Kiểm duyệt đánh giá', 'planner':'Quản lý thực đơn',
             'full':'Quản lý toàn bộ nội dung'}
    if role not in roles:
        raise ValueError('Nhóm phân quyền không hợp lệ')
    all_names = ['HK - ' + value for value in roles.values()] + ['Nhân viên nội dung']
    for name in all_names:
        person.groups.remove(*Group.objects.filter(name=name))
    group, _ = Group.objects.get_or_create(name='HK - ' + roles[role])
    permissions = []
    for model, actions in ROLE_PERMISSIONS[role]:
        for action in actions:
            permissions.append(f'{action}_{model._meta.model_name}')
    from django.contrib.contenttypes.models import ContentType
    permission_objects=[]
    for model, actions in ROLE_PERMISSIONS[role]:
        content_type = ContentType.objects.get_for_model(model)
        permission_objects.extend(Permission.objects.filter(content_type=content_type, codename__in=[f'{action}_{model._meta.model_name}' for action in actions]))
    group.permissions.set(permission_objects)
    person.groups.add(group)
    person.user_permissions.clear()
    if hasattr(person, '_perm_cache'): del person._perm_cache


def employee_role(person):
    for value, label in EmployeeForm.ROLE_CHOICES:
        names = {'viewer':'Chỉ xem nội dung', 'content':'Biên tập nội dung',
                 'moderator':'Kiểm duyệt đánh giá', 'planner':'Quản lý thực đơn',
                 'full':'Quản lý toàn bộ nội dung'}
        if person.groups.filter(name='HK - ' + names[value]).exists():
            return value, label
    return '', 'Chưa phân quyền'

def ensure_editor_group():
    group, _ = Group.objects.get_or_create(name='Nhân viên nội dung')
    codes = []
    for model in (Recipe, Category, Ingredient, Review, MealPlan):
        codes += [f'{action}_{model._meta.model_name}' for action in ('view', 'add', 'change', 'delete')]
    group.permissions.set(Permission.objects.filter(codename__in=codes, content_type__app_label__in=['recipes', 'planner']))
    return group

class EmployeeForm(forms.ModelForm):
    ROLE_CHOICES = [
        ('viewer', 'Chỉ xem nội dung'),
        ('content', 'Biên tập công thức và danh mục'),
        ('moderator', 'Kiểm duyệt đánh giá'),
        ('planner', 'Quản lý thực đơn'),
        ('full', 'Quản lý toàn bộ nội dung'),
    ]
    role = forms.ChoiceField(choices=ROLE_CHOICES, label='Nhóm phân quyền', initial='content')
    password = forms.CharField(required=False, widget=forms.PasswordInput(attrs={'autocomplete':'new-password'}), label='Đặt / đổi mật khẩu', help_text='Tài khoản mới bắt buộc đặt mật khẩu từ 8 ký tự; khi sửa bỏ trống để giữ nguyên.')
    password_confirm = forms.CharField(required=False, widget=forms.PasswordInput(attrs={'autocomplete':'new-password'}), label='Nhập lại mật khẩu')
    class Meta:
        model = User
        fields = ['username', 'first_name', 'last_name', 'email', 'is_active']
        labels = {'username': 'Tên đăng nhập', 'first_name': 'Họ', 'last_name': 'Tên', 'email': 'Email', 'is_active': 'Cho phép hoạt động'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if isinstance(field.widget, forms.widgets.CheckboxInput):
                field.widget.attrs['class'] = 'form-check-input'
            else:
                field.widget.attrs['class'] = 'form-control'

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if email and User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Email này đã được sử dụng.')
        return email

    def clean_password(self):
        password = self.cleaned_data.get('password')
        if not self.instance.pk and not password:
            raise forms.ValidationError('Cần nhập mật khẩu cho nhân viên mới.')
        if password:
            from django.core.exceptions import ValidationError
            try:
                validate_password(password, self.instance)
            except ValidationError as exc:
                if len(password) < 8:
                    raise forms.ValidationError('Mật khẩu phải có ít nhất 8 ký tự. Ví dụ: sử dụng chữ hoa, chữ thường, số và ký tự đặc biệt.')
                raise forms.ValidationError(exc.messages)
        return password

    def clean(self):
        data=super().clean()
        password=data.get('password') or ''
        confirm=data.get('password_confirm') or ''
        # Các API POST cũ chưa có trường xác nhận vẫn tương thích.
        # Biểu mẫu giao diện mới luôn gửi trường này và bắt buộc nhập khớp.
        if password and 'password_confirm' in self.data and not confirm:
            self.add_error('password_confirm','Vui lòng nhập lại mật khẩu nhân viên.')
        elif password and confirm and password!=confirm:
            self.add_error('password_confirm','Hai mật khẩu không trùng nhau.')
        return data

@admin_only
def employees(request):
    staff = User.objects.filter(is_staff=True, is_superuser=False).prefetch_related('groups').order_by('username')
    search=(request.GET.get('q') or '').strip()[:80]
    if search:
        from django.db.models import Q
        staff=staff.filter(Q(username__icontains=search)|Q(email__icontains=search)|Q(first_name__icontains=search)|Q(last_name__icontains=search))
    page = Paginator(staff, 20).get_page(request.GET.get('page'))
    ctx = {'q': search, 'staff': [{'person': item, 'role': employee_role(item)[1]} for item in page.object_list],
           'page_obj': page, 'page_range': page.paginator.get_elided_page_range(page.number, on_each_side=2, on_ends=1),
           'total_records': staff.count()}
    ctx.update(base_console_context(request, 'Quản lý nhân viên'))
    return render(request, 'intelligence/console_employees.html', ctx)

@admin_only
def employee_edit(request, pk=None):
    user = get_object_or_404(User, pk=pk, is_staff=True, is_superuser=False) if pk else None
    form = EmployeeForm(request.POST or None, instance=user, initial={'role': employee_role(user)[0] if user else 'content'})
    if request.method == 'POST' and form.is_valid():
        person = form.save(commit=False)
        person.is_staff = True
        person.is_superuser = False
        if form.cleaned_data.get('password'):
            person.set_password(form.cleaned_data['password'])
        person.save()
        assign_employee_role(person, form.cleaned_data['role'])
        audit(request, f'employee saved: {person.pk}')
        messages.success(request, 'Đã lưu thông tin nhân viên.')
        return redirect('console_employees')
    ctx = {'form': form, 'label': 'Thêm nhân viên' if pk is None else 'Sửa nhân viên', 'section': 'nhan-vien', 'is_edit': pk is not None, 'return_url': '/quan-tri/nhan-vien/'}
    ctx.update(base_console_context(request, 'Quản lý nhân viên'))
    return render(request, 'intelligence/console_form.html', ctx)

@admin_only
@require_POST
def employee_delete(request, pk):
    person = get_object_or_404(User, pk=pk, is_staff=True, is_superuser=False)
    person.is_active = False
    person.is_staff = False
    person.groups.clear()
    person.save(update_fields=['is_active', 'is_staff'])
    audit(request, f'employee disabled: {pk}')
    messages.success(request, 'Đã xóa quyền nhân viên và khóa tài khoản.')
    return redirect('console_employees')

class AccountForm(forms.ModelForm):
    ROLE_CHOICES = [('member', 'Thành viên'), ('viewer','Nhân viên - chỉ xem'),
                    ('content','Nhân viên - biên tập'),('moderator','Nhân viên - kiểm duyệt'),
                    ('planner','Nhân viên - thực đơn'),('full','Nhân viên - toàn quyền nội dung'),
                    ('admin','Quản trị viên')]
    role = forms.ChoiceField(choices=ROLE_CHOICES, label='Vai trò & phân quyền')
    password = forms.CharField(required=False, widget=forms.PasswordInput(render_value=False),
                               label='Đặt mật khẩu mới', help_text='Để trống khi không thay đổi mật khẩu. Bắt buộc khi tạo tài khoản.')
    class Meta:
        model=User
        fields=['username','first_name','last_name','email','is_active']
        labels={'username':'Tên đăng nhập','first_name':'Họ','last_name':'Tên','email':'Email','is_active':'Đang hoạt động'}
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class','form-control')
        if self.instance.pk:
            if self.instance.is_superuser: role='admin'
            elif self.instance.is_staff: role=employee_role(self.instance)[0] or 'viewer'
            else: role='member'
            self.fields['role'].initial=role
        else:
            self.fields['role'].initial='member'
    def clean_email(self):
        value=(self.cleaned_data.get('email') or '').strip().lower()
        if value and User.objects.filter(email__iexact=value).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Email này đã được sử dụng.')
        return value
    def clean_password(self):
        value=self.cleaned_data.get('password')
        if not self.instance.pk and not value:
            raise forms.ValidationError('Vui lòng đặt mật khẩu cho tài khoản mới.')
        if value:
            try:
                validate_password(value, self.instance)
            except ValidationError as error:
                if len(value) < 8:
                    raise forms.ValidationError('Mật khẩu phải có ít nhất 8 ký tự.')
                raise forms.ValidationError('Mật khẩu chưa đủ an toàn: hãy dùng kết hợp chữ và số, không dùng mật khẩu quá phổ biến hoặc giống tên tài khoản.')
        return value

@admin_only
def users(request):
    qs=User.objects.order_by('-date_joined')
    search=(request.GET.get('q') or '').strip()[:80]
    if search:
        from django.db.models import Q
        qs=qs.filter(Q(username__icontains=search)|Q(email__icontains=search)|Q(first_name__icontains=search)|Q(last_name__icontains=search))
    page=Paginator(qs,20).get_page(request.GET.get('page'))
    ctx={'users':page.object_list,'page_obj':page,'page_range':page.paginator.get_elided_page_range(page.number, on_each_side=2, on_ends=1),'total_records':qs.count(),'q':search}
    ctx.update(base_console_context(request,'Quản lý tài khoản người dùng'))
    return render(request,'intelligence/console_users.html',ctx)

@admin_only
def user_edit(request,pk=None):
    person=get_object_or_404(User,pk=pk) if pk else None
    form=AccountForm(request.POST or None,instance=person)
    if request.method=='POST' and form.is_valid():
        choice=form.cleaned_data['role']
        # Không thay quyền, khóa chính mình; không hạ quyền quản trị viên đang hoạt động cuối cùng.
        if person and person.pk==request.user.pk and (choice!='admin' or not form.cleaned_data['is_active']):
            form.add_error('role','Không được tự hạ quyền hoặc khóa tài khoản đang dùng.')
        elif person and person.is_superuser and choice!='admin' and User.objects.filter(is_superuser=True,is_active=True).count()<=1:
            form.add_error('role','Phải giữ ít nhất một quản trị viên đang hoạt động.')
        else:
            with transaction.atomic():
                account=form.save(commit=False)
                account.is_staff=choice!='member'
                account.is_superuser=choice=='admin'
                if form.cleaned_data['password']:
                    account.set_password(form.cleaned_data['password'])
                account.save()
                # Khi đổi vai trò, xóa nhóm quyền HOAN KITCHEN cũ; không đụng nhóm khác của quản trị viên.
                for group in list(account.groups.filter(name__startswith='HK -')):
                    account.groups.remove(group)
                account.groups.remove(*Group.objects.filter(name='Nhân viên nội dung'))
                account.user_permissions.clear()
                if choice not in ('member','admin'):
                    assign_employee_role(account,choice)
                audit(request,f'Cập nhật tài khoản {account.pk}: {choice}')
            messages.success(request,'Đã lưu tài khoản và phân quyền.')
            return redirect('console_users')
    ctx={'form':form,'person':person,'is_new':pk is None}
    ctx.update(base_console_context(request,'Thêm tài khoản' if pk is None else f'Sửa tài khoản {person.username}'))
    return render(request,'intelligence/console_user_edit.html',ctx)

@admin_only
@require_POST
def user_delete(request,pk):
    person=get_object_or_404(User,pk=pk)
    if person.pk==request.user.pk or person.is_superuser:
        messages.error(request,'Không thể xóa tài khoản đang đăng nhập hoặc tài khoản quản trị viên. Hãy phân quyền lại trước.')
    else:
        # Xóa mềm để bảo toàn lịch sử công thức, bình luận, thực đơn.
        person.is_active=False
        person.is_staff=False
        person.groups.clear()
        person.user_permissions.clear()
        person.save(update_fields=['is_active','is_staff'])
        audit(request,f'Vô hiệu hóa tài khoản {person.pk}')
        messages.success(request,'Đã vô hiệu hóa tài khoản; dữ liệu liên quan được giữ nguyên.')
    return redirect('console_users')


@staff_only
def price_center(request):
    """Đơn giản hóa admin: duy nhất giá thị trường FoodAPI; chỉ đọc."""
    from django.db.models import Q
    from foodapi_market.models import MarketPrice, MarketPriceHistory, MarketSyncRun
    term = (request.GET.get('q') or '').strip()[:100]
    status = (request.GET.get('status') or 'all')[:30]
    choices = dict(MarketPrice._meta.get_field('status').choices)
    if status != 'all' and status not in choices:
        status = 'all'
    queryset = MarketPrice.objects.select_related('ingredient').order_by('ingredient__name', 'pk')
    if term:
        queryset = queryset.filter(Q(ingredient__name__icontains=term) | Q(item_name__icontains=term))
    if status != 'all':
        queryset = queryset.filter(status=status)
    page = Paginator(queryset, 20).get_page(request.GET.get('page'))
    detail = None
    history = []
    detail_id = request.GET.get('detail', '')
    if detail_id.isdecimal():
        detail = MarketPrice.objects.select_related('ingredient').filter(pk=int(detail_id)).first()
        if detail:
            history = MarketPriceHistory.objects.filter(price=detail).order_by('-recorded_at')[:15]
    now = timezone.localdate()
    n = now.year * 12 + now.month - 3
    fresh_month = f'{(n - 1) // 12:04d}-{(n - 1) % 12 + 1:02d}'
    ctx = {
        'price_query': term, 'price_status': status,
        'price_status_choices': choices, 'price_rows': page, 'price_page': page,
        'price_count': queryset.count(), 'price_detail': detail, 'price_history': history,
        'all_ingredients': Ingredient.objects.count(),
        'vn_count': MarketPrice.objects.filter(status='ok', observed_month__gte=fresh_month).count(),
        'unpriced_count': Ingredient.objects.count() - MarketPrice.objects.filter(status='ok', observed_month__gte=fresh_month).count(),
        'price_fresh_month': fresh_month,
        'latest_vn': MarketSyncRun.objects.order_by('-started_at').first(),
    }
    ctx.update(base_console_context(request, 'Giá nguyên liệu'))
    return render(request, 'intelligence/console_prices.html', ctx)


@staff_only
def foodapi_item_detail(request, pk):
    """Chi tiết mặt hàng FoodAPI. Chỉ backend gọi API có khóa; không lộ key ra URL."""
    from foodapi_market.models import MarketPrice
    from foodapi_market.services import fetch_item_details, FoodAPIError
    price = get_object_or_404(MarketPrice.objects.select_related('ingredient'), pk=pk)
    product = None
    message = ''
    if price.source_item_id:
        try:
            product = fetch_item_details(price.source_item_id)
        except FoodAPIError as exc:
            message = str(exc)
    else:
        message = 'Bản ghi cũ chưa lưu ID sản phẩm FoodAPI. Đồng bộ lại nguyên liệu để xem chi tiết từ nguồn.'
    ctx = {'price': price, 'product': product, 'source_error': message}
    ctx.update(base_console_context(request, f'Chi tiết giá: {price.ingredient.name}'))
    return render(request, 'intelligence/console_foodapi_item.html', ctx)


@staff_only
def business_dashboard(request):
    """Chỉ số kinh doanh dựa trên dữ liệu thật; không dựng số lượt mua/truy cập giả."""
    from .models import BusinessEvent
    period, days = period_info(request)
    now = timezone.now()
    since = now - timedelta(days=days)
    previous_since = since - timedelta(days=days)
    member = {'user__is_staff': False, 'user__is_active': True}
    current = Activity.objects.filter(occurred_at__gte=since, **member)
    previous = Activity.objects.filter(occurred_at__gte=previous_since, occurred_at__lt=since, **member)
    current_events = BusinessEvent.objects.filter(occurred_at__gte=since, **member)
    previous_events = BusinessEvent.objects.filter(occurred_at__gte=previous_since, occurred_at__lt=since, **member)
    active_ids = set(current.exclude(user_id=None).values_list('user_id', flat=True)) | set(current_events.exclude(user_id=None).values_list('user_id', flat=True))
    prev_ids = set(previous.exclude(user_id=None).values_list('user_id', flat=True)) | set(previous_events.exclude(user_id=None).values_list('user_id', flat=True))
    returned_ids = active_ids & prev_ids
    planners = set(current_events.filter(event_type='meal_added').values_list('user_id', flat=True))
    shoppers = set(current_events.filter(event_type='shopping_generated').values_list('user_id', flat=True))
    def pct(numerator, denominator):
        return round(numerator * 100 / denominator, 1) if denominator else None
    top_views = list(Activity.objects.filter(occurred_at__gte=since, kind='view', recipe__isnull=False)
                     .values('recipe__title').annotate(total=Count('id')).order_by('-total', 'recipe__title')[:8])
    events_exist = BusinessEvent.objects.exists()
    ctx = {
        'period': period, 'days': days,
        'new_users': User.objects.filter(is_staff=False, date_joined__gte=since).count(),
        'active_users': len(active_ids), 'returning_users': len(returned_ids),
        'previous_active': len(prev_ids), 'retention_rate': pct(len(returned_ids), len(prev_ids)),
        'recipe_views': Activity.objects.filter(kind='view', occurred_at__gte=since).count(),
        'viewers': current.filter(kind='view').exclude(user_id=None).values('user_id').distinct().count(),
        'saved_in_period': Favorite.objects.filter(created_at__gte=since).count(),
        'plans_created': current_events.filter(event_type='meal_added').count(),
        'planners_in_period': len(planners),
        'shopping_generated': current_events.filter(event_type='shopping_generated').count(),
        'shoppers_in_period': len(shoppers),
        'planner_conversion': pct(len(active_ids & planners), len(active_ids)),
        'shopping_conversion': pct(len(active_ids & shoppers), len(active_ids)),
        'plan_total': MealPlan.objects.count(),
        'shopping_users_total': ShoppingItem.objects.values('user_id').distinct().count(),
        'shopping_item_total': ShoppingItem.objects.count(),
        'purchased_check_users': ShoppingItem.objects.filter(purchased=True).values('user_id').distinct().count(),
        'top_views': top_views,
        'tracking_is_new': not events_exist,
    }
    ctx.update(base_console_context(request, 'Dashboard kinh doanh'))
    return render(request, 'intelligence/console_business.html', ctx)
