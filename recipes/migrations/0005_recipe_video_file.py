"""Migration tương thích MySQL cũ từng được tạo video_file bởi V10.2.

Nếu cột đã tồn tại thì chỉ cập nhật lịch sử migration; nếu chưa có thì thêm
một lần. Tuyệt đối không xóa hay làm mất dữ liệu video.
"""
from django.core.validators import FileExtensionValidator
from django.db import migrations, models
import recipes.models


def add_video_column_if_missing(apps, schema_editor):
    Recipe = apps.get_model('recipes', 'Recipe')
    table = Recipe._meta.db_table
    with schema_editor.connection.cursor() as cursor:
        existing = {c.name.lower() for c in schema_editor.connection.introspection.get_table_description(cursor, table)}
    if 'video_file' in existing:
        return
    field = models.FileField(
        blank=True, null=True, upload_to='recipe_videos/%Y/%m/',
        validators=[FileExtensionValidator(['mp4', 'webm', 'ogv']), recipes.models.validate_recipe_video_size],
        help_text='Chọn video MP4, WebM hoặc OGV từ máy tính. Dung lượng tối đa 200 MB.',
    )
    field.contribute_to_class(Recipe, 'video_file')
    schema_editor.add_field(Recipe, field)


class Migration(migrations.Migration):
    dependencies = [('recipes', '0004_activity_share')]
    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[migrations.RunPython(add_video_column_if_missing, migrations.RunPython.noop)],
            state_operations=[migrations.AddField(
                model_name='recipe', name='video_file',
                field=models.FileField(
                    blank=True, null=True, upload_to='recipe_videos/%Y/%m/',
                    validators=[FileExtensionValidator(['mp4', 'webm', 'ogv']), recipes.models.validate_recipe_video_size],
                    help_text='Chọn video MP4, WebM hoặc OGV từ máy tính. Dung lượng tối đa 200 MB.',
                ),
            )],
        ),
    ]
