from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import render
from .models import MarketPrice, MarketSyncRun


@staff_member_required
def market_dashboard(request):
    prices = MarketPrice.objects.select_related('ingredient').order_by('ingredient__name')
    return render(request, 'foodapi_market/dashboard.html', {
        'prices': prices, 'total': prices.count(),
        'priced': prices.filter(status='ok').count(),
        'latest': MarketSyncRun.objects.order_by('-started_at').first(),
    })
