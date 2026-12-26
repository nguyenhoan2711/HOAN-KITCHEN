def inbox_context(request):
    if request.user.is_authenticated:
        from .models import Notification
        notifications = Notification.objects.filter(
            recipient=request.user,
            read_at__isnull=True,
        )
        return {
            'hk_unread_notifications': notifications.exclude(kind='message').count(),
            'hk_unread_messages': notifications.filter(kind='message').count(),
        }
    return {'hk_unread_notifications': 0, 'hk_unread_messages': 0}
