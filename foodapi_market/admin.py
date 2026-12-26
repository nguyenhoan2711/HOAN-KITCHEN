from django.contrib import admin
from .models import MarketPrice, MarketPriceHistory, MarketSyncRun


class MarketPriceHistoryInline(admin.TabularInline):
    model = MarketPriceHistory
    extra = 0
    can_delete = False
    readonly_fields = ('observed_month', 'base_unit', 'unit_price', 'sample_count', 'representative_item', 'recorded_at')

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(MarketPrice)
class MarketPriceAdmin(admin.ModelAdmin):
    list_display = ('ingredient', 'status', 'unit_price', 'base_unit', 'observed_month', 'sample_count', 'checked_at')
    list_filter = ('status', 'base_unit', 'observed_month')
    search_fields = ('ingredient__name', 'item_name')
    readonly_fields = ('ingredient', 'status', 'item_name', 'unit_price', 'base_unit', 'observed_month', 'sample_count', 'checked_at', 'details', 'source')
    inlines = [MarketPriceHistoryInline]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(MarketSyncRun)
class MarketSyncRunAdmin(admin.ModelAdmin):
    list_display = ('started_at', 'finished_at', 'checked', 'matched', 'skipped', 'errors')
    readonly_fields = ('started_at', 'finished_at', 'checked', 'matched', 'skipped', 'errors', 'report')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(MarketPriceHistory)
class MarketPriceHistoryAdmin(admin.ModelAdmin):
    list_display = ('price', 'observed_month', 'base_unit', 'unit_price', 'sample_count', 'recorded_at')
    readonly_fields = ('price', 'observed_month', 'base_unit', 'unit_price', 'sample_count', 'representative_item', 'recorded_at')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
