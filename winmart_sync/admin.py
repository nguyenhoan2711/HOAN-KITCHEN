from django.contrib import admin
from .models import WinmartPrice, WinmartPriceHistory, WinmartSyncRun


@admin.register(WinmartPrice)
class WinmartPriceAdmin(admin.ModelAdmin):
    list_display = ('ingredient', 'product_name', 'package_price', 'unit_price', 'base_unit', 'observed_on', 'status')
    list_filter = ('status', 'base_unit')
    search_fields = ('ingredient__name', 'product_name', 'source_product_id')
    # Only the mapping fields are editable; prices are read-only data supplied by provider.
    fields = ('ingredient', 'search_term', 'source_product_id', 'product_name', 'package_price',
              'package_quantity', 'base_unit', 'unit_price', 'observed_on', 'checked_at', 'status', 'message', 'source')
    readonly_fields = ('product_name', 'package_price', 'package_quantity', 'base_unit', 'unit_price',
                       'observed_on', 'checked_at', 'status', 'message', 'source')
    list_select_related = ('ingredient',)


@admin.register(WinmartPriceHistory)
class WinmartPriceHistoryAdmin(admin.ModelAdmin):
    list_display = ('price_link', 'package_price', 'unit_price', 'base_unit', 'observed_on')
    readonly_fields = ('price_link', 'source_product_id', 'product_name', 'package_price', 'base_unit', 'unit_price', 'observed_on', 'recorded_at')
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False


@admin.register(WinmartSyncRun)
class WinmartSyncRunAdmin(admin.ModelAdmin):
    list_display = ('started_at', 'completed_at', 'matched', 'skipped', 'errors')
    readonly_fields = ('started_at', 'completed_at', 'matched', 'skipped', 'errors', 'message')
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False
