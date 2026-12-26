from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import render
from .models import WinmartPrice, WinmartSyncRun


@staff_member_required
def price_dashboard(request):
    entries = WinmartPrice.objects.select_related('ingredient').order_by('ingredient__name')
    return render(request, 'winmart_sync/dashboard.html', {
        'entries': entries,
        'count': entries.count(),
        'ready': entries.filter(status='ok').count(),
        'latest': WinmartSyncRun.objects.order_by('-started_at').first(),
    })
