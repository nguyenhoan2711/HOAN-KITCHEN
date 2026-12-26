from django.db import migrations, models


def classify_legacy_chat_notices(apps, schema_editor):
    Notification = apps.get_model('messaging', 'Notification')
    db_alias = schema_editor.connection.alias
    Notification.objects.using(db_alias).filter(
        title__in=[
            'Tin nhắn mới từ HOAN KITCHEN',
            'Bạn có tin nhắn hỗ trợ mới',
            'Khách hàng gửi tin nhắn',
        ]
    ).update(kind='message')


class Migration(migrations.Migration):
    dependencies = [
        ('messaging', '0002_notification_email_status'),
    ]

    operations = [
        migrations.AddField(
            model_name='notification',
            name='kind',
            field=models.CharField(
                choices=[
                    ('system', 'Hệ thống'),
                    ('event', 'Sự kiện'),
                    ('reward', 'Phần thưởng'),
                    ('message', 'Tin nhắn'),
                ],
                db_index=True,
                default='system',
                max_length=12,
            ),
        ),
        migrations.RunPython(classify_legacy_chat_notices, migrations.RunPython.noop),
    ]
