from django.conf import settings
from django.db import models
from django.urls import reverse
from urllib.parse import urlparse, parse_qs
from django.core.validators import FileExtensionValidator
from django.core.exceptions import ValidationError


def validate_recipe_video_size(value):
    """Giới hạn video hướng dẫn tải lên ở mức 200 MB."""
    if value and value.size > 200 * 1024 * 1024:
        raise ValidationError('Video không được vượt quá 200 MB.')

class Category(models.Model):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(unique=True)
    def __str__(self): return self.name

class Ingredient(models.Model):
    name = models.CharField(max_length=100, unique=True)
    def __str__(self): return self.name

class Recipe(models.Model):
    DIFFICULTY = [('easy', 'Dễ'), ('medium', 'Trung bình'), ('hard', 'Nâng cao')]
    SEASONS = [('all', 'Quanh năm'), ('spring', 'Xuân'), ('summer', 'Hạ'), ('autumn', 'Thu'), ('winter', 'Đông')]
    DIETS = [('normal', 'Thông thường'), ('vegetarian', 'Ăn chay'), ('high_protein', 'Giàu đạm'), ('light', 'Thanh đạm')]
    title = models.CharField(max_length=180)
    slug = models.SlugField(unique=True, max_length=200)
    summary = models.TextField()
    image_file = models.ImageField(upload_to='recipe_photos/%Y/%m/', blank=True, null=True, validators=[FileExtensionValidator(['jpg', 'jpeg', 'png', 'webp'])], help_text='Tải ảnh món ăn do bạn sở hữu hoặc được phép sử dụng (tối đa 5 MB)')
    # Giữ media_credit để tương thích dữ liệu cũ; trường này không còn xuất hiện trong giao diện.
    media_credit = models.CharField(max_length=255, blank=True, help_text='Nguồn ảnh/video hoặc tác giả; chỉ dùng tư liệu có quyền sử dụng')
    image = models.URLField(blank=True, help_text='Ảnh từ nguồn hợp pháp; để trống sẽ dùng ảnh mặc định')
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='recipes')
    region = models.CharField(max_length=80, default='Toàn quốc')
    season = models.CharField(max_length=12, choices=SEASONS, default='all')
    diet = models.CharField(max_length=20, choices=DIETS, default='normal')
    difficulty = models.CharField(max_length=10, choices=DIFFICULTY, default='easy')
    minutes = models.PositiveIntegerField(default=30)
    budget = models.PositiveIntegerField(default=50000, help_text='Ước tính VNĐ cho toàn bộ món')
    servings = models.PositiveIntegerField(default=2)
    # video_url được giữ lại để không làm mất dữ liệu phiên bản cũ; giao diện mới chỉ dùng video_file.
    video_url = models.URLField(blank=True, help_text='URL nhúng YouTube hoặc video hướng dẫn công khai')
    video_file = models.FileField(
        upload_to='recipe_videos/%Y/%m/', blank=True, null=True,
        validators=[FileExtensionValidator(['mp4', 'webm', 'ogv']), validate_recipe_video_size],
        help_text='Chọn video MP4, WebM hoặc OGV từ máy tính. Dung lượng tối đa 200 MB.'
    )
    published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    @property
    def photo_url(self):
        if self.image_file:
            return self.image_file.url
        return self.image or ''

    @property
    def video_embed_url(self):
        """Chỉ cho nhúng YouTube/Vimeo để tránh iframe tới website tùy ý."""
        if not self.video_url:
            return ''
        url = urlparse(self.video_url)
        host = (url.hostname or '').lower()
        if url.scheme != 'https':
            return ''
        if host in ('youtube.com', 'www.youtube.com', 'm.youtube.com', 'youtube-nocookie.com', 'www.youtube-nocookie.com'):
            if url.path == '/watch':
                identifier = parse_qs(url.query).get('v', [''])[0]
            elif url.path.startswith(('/shorts/', '/embed/', '/live/')):
                identifier = url.path.split('/')[2]
            else:
                return ''
            if len(identifier) == 11 and all(x.isalnum() or x in '-_' for x in identifier):
                return 'https://www.youtube-nocookie.com/embed/' + identifier
        if host == 'youtu.be':
            identifier = url.path.strip('/').split('/')[0]
            if len(identifier) == 11 and all(x.isalnum() or x in '-_' for x in identifier):
                return 'https://www.youtube-nocookie.com/embed/' + identifier
        if host in ('vimeo.com', 'www.vimeo.com', 'player.vimeo.com'):
            identifier = url.path.strip('/').split('/')[-1]
            if identifier.isdecimal():
                return 'https://player.vimeo.com/video/' + identifier
        return ''

    def get_absolute_url(self): return reverse('recipe_detail', args=[self.slug])
    def __str__(self): return self.title

class RecipeIngredient(models.Model):
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name='items')
    ingredient = models.ForeignKey(Ingredient, on_delete=models.PROTECT)
    amount = models.DecimalField(max_digits=9, decimal_places=2)
    unit = models.CharField(max_length=40)
    class Meta: unique_together = [('recipe', 'ingredient')]

    def __str__(self):
        return f"{self.recipe.title} • {self.ingredient.name} • {self.amount} {self.unit}"

class Step(models.Model):
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name='steps')
    number = models.PositiveSmallIntegerField()
    instruction = models.TextField()
    class Meta:
        ordering = ['number']
        unique_together = [('recipe', 'number')]

    def __str__(self):
        return f"{self.recipe.title} • Bước {self.number}"

class Favorite(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: unique_together = [('user', 'recipe')]

    def __str__(self):
        return f"{self.user.username} yêu thích {self.recipe.title}"

class Review(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, related_name='reviews')
    rating = models.PositiveSmallIntegerField()
    comment = models.TextField(max_length=2000)
    approved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: unique_together = [('user', 'recipe')]

    def __str__(self):
        return f"{self.user.username} • {self.recipe.title} • {self.rating}/5"

class Activity(models.Model):
    KIND = [('view', 'Xem'), ('search', 'Tìm kiếm'), ('save', 'Lưu'), ('share', 'Chia sẻ')]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    recipe = models.ForeignKey(Recipe, on_delete=models.CASCADE, null=True, blank=True)
    kind = models.CharField(max_length=10, choices=KIND)
    query = models.CharField(max_length=200, blank=True)
    occurred_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        target = self.recipe.title if self.recipe_id else (self.query or 'Không xác định')
        return f"{self.get_kind_display()} • {target}"
