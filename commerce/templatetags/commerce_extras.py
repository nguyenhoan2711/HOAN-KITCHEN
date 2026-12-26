from decimal import Decimal,InvalidOperation
from django import template
register=template.Library()

@register.filter(name='vnd')
def vnd(value):
    """Định dạng tiền đồng ổn định với dấu chấm ngăn hàng nghìn."""
    try:return format(int(Decimal(str(value))),',').replace(',','.')
    except (ValueError,TypeError,InvalidOperation):return '—'
