"""Các giao dịch của đồ án: không ngụy tạo thanh toán hay hoa hồng đối tác."""
import secrets
from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, URLValidator, FileExtensionValidator
from django.db import models
from django.utils import timezone


def validate_web_url(url):
    if not url:
        return
    from urllib.parse import urlparse
    parsed = urlparse(str(url))
    if parsed.scheme not in ('https', 'http') or not parsed.netloc or parsed.username or parsed.password:
        raise ValidationError('Đường dẫn phải là URL HTTP/HTTPS hợp lệ, không có thông tin đăng nhập.')


class Supplier(models.Model):
    name = models.CharField('Nhà cung cấp', max_length=160)
    contact = models.CharField('Liên hệ', max_length=160, blank=True)
    website = models.URLField('Website', blank=True, validators=[validate_web_url])
    address = models.CharField('Địa chỉ', max_length=255, blank=True)
    active = models.BooleanField('Đang hợp tác', default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self): return self.name


class Product(models.Model):
    CATEGORIES = [('ingredient','Nguyên liệu'), ('food','Thực phẩm'), ('appliance','Đồ gia dụng')]
    name = models.CharField('Tên sản phẩm', max_length=180)
    category = models.CharField('Nhóm', max_length=20, choices=CATEGORIES)
    description = models.TextField('Mô tả', blank=True)
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name='products', verbose_name='Nhà cung cấp')
    ingredient = models.ForeignKey('recipes.Ingredient', blank=True, null=True, on_delete=models.SET_NULL, verbose_name='Liên kết nguyên liệu')
    price = models.DecimalField('Giá bán (VND)', max_digits=13, decimal_places=0, validators=[MinValueValidator(Decimal('0'))])
    unit = models.CharField('Đơn vị bán', max_length=50, default='sản phẩm')
    quantity_available = models.PositiveIntegerField('Tồn kho khả dụng', default=0)
    photo = models.ImageField('Ảnh sản phẩm', upload_to='shop/products/%Y/%m/', blank=True, validators=[FileExtensionValidator(['jpg','jpeg','png','webp'])])
    affiliate_url = models.URLField('Liên kết đối tác', blank=True, validators=[validate_web_url])
    is_published = models.BooleanField('Hiển thị công khai', default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self): return self.name


class Banner(models.Model):
    TYPES = [('house','Thông báo nội bộ'), ('ad','Quảng cáo trả phí'), ('partner','Hợp tác doanh nghiệp')]
    title = models.CharField('Tiêu đề', max_length=140)
    subtitle = models.CharField('Mô tả ngắn', max_length=255, blank=True)
    kind = models.CharField('Loại', max_length=16, choices=TYPES, default='house')
    link = models.URLField('Đường dẫn đích', blank=True, validators=[validate_web_url])
    image = models.ImageField('Ảnh banner', upload_to='shop/banners/%Y/%m/', blank=True, validators=[FileExtensionValidator(['jpg','jpeg','png','webp'])])
    active = models.BooleanField('Đang hiển thị', default=True)
    starts_at = models.DateTimeField('Bắt đầu', blank=True, null=True)
    ends_at = models.DateTimeField('Kết thúc', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    def clean(self):
        if self.starts_at and self.ends_at and self.starts_at > self.ends_at:
            raise ValidationError('Ngày bắt đầu phải trước ngày kết thúc.')
    def __str__(self): return self.title


class PartnerClick(models.Model):
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name='affiliate_clicks')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    session_hash = models.CharField(max_length=64, blank=True)
    occurred_at = models.DateTimeField(default=timezone.now, db_index=True)
    def __str__(self): return f'{self.product} · {self.occurred_at:%d/%m/%Y}'


class PartnerConversion(models.Model):
    """Chỉ nhập khi có báo cáo đối tác xác nhận, không tính từ click."""
    click = models.ForeignKey(PartnerClick, on_delete=models.PROTECT, related_name='conversions')
    partner_order_ref = models.CharField('Mã xác nhận đối tác', max_length=120, unique=True)
    sale_amount = models.DecimalField('Giá trị đơn hàng (VND)', max_digits=13, decimal_places=0, validators=[MinValueValidator(Decimal('0'))])
    commission_amount = models.DecimalField('Hoa hồng xác nhận (VND)', max_digits=13, decimal_places=0, validators=[MinValueValidator(Decimal('0'))])
    verified_at = models.DateTimeField('Ngày đối tác xác nhận', default=timezone.now)
    def __str__(self): return self.partner_order_ref


class Order(models.Model):
    STATUSES = [('pending','Chờ xác nhận'), ('confirmed','Đã xác nhận'), ('paid','Đã xác minh thanh toán'), ('fulfilled','Hoàn thành'), ('cancelled','Đã hủy')]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='shop_orders')
    status = models.CharField('Trạng thái', max_length=12, choices=STATUSES, default='pending')
    recipient_name = models.CharField('Người nhận', max_length=150)
    phone = models.CharField('Số điện thoại', max_length=30)
    address = models.CharField('Địa chỉ giao hàng', max_length=300)
    note = models.TextField('Ghi chú', blank=True)
    total_amount = models.DecimalField('Tổng tiền', max_digits=14, decimal_places=0, default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    confirmed_at = models.DateTimeField(blank=True, null=True)
    payment_reference = models.CharField('Mã xác nhận thanh toán', max_length=140, blank=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='verified_orders')
    def __str__(self): return f'Đơn #{self.pk} – {self.user.username}'


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='lines')
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    name_snapshot = models.CharField(max_length=180)
    unit_price = models.DecimalField(max_digits=13, decimal_places=0)
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    def __str__(self): return self.name_snapshot
    @property
    def line_total(self): return self.unit_price * self.quantity


class PremiumPlan(models.Model):
    name = models.CharField('Tên gói', max_length=80)
    description = models.TextField('Quyền lợi', blank=True)
    monthly_price = models.DecimalField('Phí tháng (VND)', max_digits=12, decimal_places=0, validators=[MinValueValidator(Decimal('0'))])
    active = models.BooleanField('Đang mở đăng ký', default=True)
    AUDIENCES = [('personal','Cá nhân'),('family','Gia đình'),('student','Sinh viên'),('other','Gói khác')]
    audience = models.CharField('Đối tượng', max_length=12, choices=AUDIENCES, default='other')
    seats = models.PositiveSmallIntegerField('Số tài khoản tối đa', default=1)
    def __str__(self): return self.name


class PremiumSubscription(models.Model):
    STATUSES = [('pending','Đăng ký chờ xác nhận'), ('active','Đã xác minh thanh toán'), ('rejected','Không xác nhận'), ('expired','Hết hạn')]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='premium_requests')
    plan = models.ForeignKey(PremiumPlan, on_delete=models.PROTECT)
    status = models.CharField('Trạng thái', max_length=16, choices=STATUSES, default='pending')
    amount_snapshot = models.DecimalField('Phí đăng ký', max_digits=12, decimal_places=0, default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, related_name='premium_approvals', on_delete=models.SET_NULL)
    payment_reference = models.CharField('Mã chứng từ thanh toán', max_length=140, blank=True)
    reminder_sent_at = models.DateTimeField(null=True,blank=True)
    def __str__(self): return f'{self.user} – {self.plan} ({self.status})'


class FinanceEntry(models.Model):
    DIRECTIONS = [('income','Doanh thu đã xác minh'), ('expense','Chi phí')]
    CATEGORIES = [('premium','Gói Premium'), ('affiliate','Hoa hồng Affiliate'), ('advertisement','Quảng cáo'), ('business','Hợp tác B2B'), ('product','Bán hàng'), ('operating','Vận hành'), ('other','Khác')]
    direction = models.CharField('Loại', choices=DIRECTIONS, max_length=12)
    category = models.CharField('Hạng mục', choices=CATEGORIES, max_length=15)
    amount = models.DecimalField('Số tiền VND', max_digits=14, decimal_places=0, validators=[MinValueValidator(Decimal('1'))])
    occurred_at = models.DateTimeField('Ngày ghi nhận', default=timezone.now)
    reference = models.CharField('Chứng từ / mã giao dịch', max_length=150, blank=True)
    note = models.TextField('Ghi chú', blank=True)
    verified = models.BooleanField('Đã đối chiếu chứng từ', default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    def __str__(self): return f'{self.get_direction_display()} – {self.amount} đ'


class WheelPrize(models.Model):
    name = models.CharField('Phần thưởng', max_length=100)
    description = models.CharField('Điều kiện sử dụng', max_length=255, blank=True)
    weight = models.PositiveIntegerField('Trọng số quay', default=1)
    max_awards = models.PositiveIntegerField('Tổng lượt trúng tối đa (0 = không giới hạn)', default=0)
    awarded_count = models.PositiveIntegerField(default=0)
    active = models.BooleanField(default=True)
    def __str__(self): return self.name


class WheelSpin(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    prize = models.ForeignKey(WheelPrize, on_delete=models.PROTECT)
    spin_date = models.DateField(default=timezone.localdate)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: constraints=[models.UniqueConstraint(fields=['user','spin_date'],name='hk_one_spin_per_user_day')]
    def __str__(self): return f'{self.user} – {self.prize}'


class VisitorDay(models.Model):
    """Một người/trình duyệt mỗi ngày. Chỉ lưu hash session, không lưu IP."""
    key_hash = models.CharField(max_length=64)
    day = models.DateField(default=timezone.localdate, db_index=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, blank=True, null=True)
    class Meta: constraints=[models.UniqueConstraint(fields=['day','key_hash'],name='hk_unique_visitor_day')]


class NutritionFact(models.Model):
    """Thông tin dinh dưỡng có nguồn; không suy đoán từ tên nguyên liệu."""
    ingredient = models.OneToOneField('recipes.Ingredient', on_delete=models.CASCADE, related_name='nutrition')
    calories = models.DecimalField('Kcal/100g', max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])
    protein = models.DecimalField('Đạm g/100g', max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])
    fat = models.DecimalField('Chất béo g/100g', max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])
    carbohydrate = models.DecimalField('Carb g/100g', max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])
    source = models.CharField('Nguồn số liệu', max_length=255)
    verified = models.BooleanField('Đã đối chiếu', default=False)
    def __str__(self): return str(self.ingredient)


class PremiumPayment(models.Model):
    """Yêu cầu chuyển khoản; tuyệt đối không tự coi QR là biên lai thanh toán."""
    subscription = models.OneToOneField(PremiumSubscription, on_delete=models.PROTECT, related_name='payment')
    order_code = models.CharField(max_length=42, unique=True, db_index=True)
    amount = models.DecimalField(max_digits=12, decimal_places=0)
    STATUS = [('pending','Chờ giao dịch'),('paid','Đã xác minh'),('demo','Kiểm thử'),('expired','Hết hạn')]
    status = models.CharField(max_length=12, choices=STATUS, default='pending', db_index=True)
    transaction_id = models.CharField(max_length=128, unique=True, null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    def __str__(self):return self.order_code


class OrderPayment(models.Model):
    """Yêu cầu thanh toán đơn hàng qua VietQR; chỉ webhook hợp lệ mới xác nhận."""
    STATUSES = [('pending', 'Chờ giao dịch'), ('paid', 'Đã xác minh'), ('expired', 'Hết hạn')]
    order = models.OneToOneField(Order, on_delete=models.PROTECT, related_name='payment')
    order_code = models.CharField(max_length=42, unique=True, db_index=True)
    amount = models.DecimalField(max_digits=14, decimal_places=0)
    status = models.CharField(max_length=12, choices=STATUSES, default='pending', db_index=True)
    transaction_id = models.CharField(max_length=128, unique=True, null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    def __str__(self):
        return self.order_code



class FamilySeat(models.Model):
    """Một ghế thành viên gói gia đình; phải được chính tài khoản nhận xác nhận."""
    subscription = models.ForeignKey(PremiumSubscription, on_delete=models.CASCADE, related_name='family_seats')
    email = models.EmailField()
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='family_seats',null=True,blank=True)
    accepted_at = models.DateTimeField(null=True,blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:constraints=[models.UniqueConstraint(fields=['subscription','email'],name='hk_family_email_unique')]

