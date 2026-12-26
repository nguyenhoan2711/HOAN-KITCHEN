from django import forms
from .models import (Supplier, Product, Banner, PremiumPlan, WheelPrize, FinanceEntry,
                     NutritionFact, PartnerConversion)

class StyledModelForm(forms.ModelForm):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        for field in self.fields.values():
            if isinstance(field.widget,forms.CheckboxInput):field.widget.attrs['class']='form-check-input'
            else:field.widget.attrs['class']='form-select' if isinstance(field.widget,forms.Select) else 'form-control'

class SupplierForm(StyledModelForm):
    class Meta: model=Supplier;fields=['name','contact','website','address','active']
class ProductForm(StyledModelForm):
    class Meta: model=Product;fields=['name','category','description','supplier','ingredient','price','unit','quantity_available','photo','affiliate_url','is_published']
    def clean_photo(self):
        value=self.cleaned_data.get('photo')
        if value and value.size>5*1024*1024:raise forms.ValidationError('Ảnh tối đa 5 MB.')
        return value
class BannerForm(StyledModelForm):
    class Meta: model=Banner;fields=['title','subtitle','kind','link','image','active','starts_at','ends_at'];widgets={'starts_at':forms.DateTimeInput(attrs={'type':'datetime-local'}),'ends_at':forms.DateTimeInput(attrs={'type':'datetime-local'})}
    def clean_image(self):
        value=self.cleaned_data.get('image')
        if value and value.size>5*1024*1024:raise forms.ValidationError('Ảnh tối đa 5 MB.')
        return value
class PremiumPlanForm(StyledModelForm):
    class Meta: model=PremiumPlan;fields=['name','audience','seats','description','monthly_price','active']
class WheelPrizeForm(StyledModelForm):
    class Meta:
        model=WheelPrize
        fields=['name','description','weight','max_awards','active']
        labels={'max_awards':'Số lượt phát tối đa'}
        help_texts={
            'weight':'Số càng lớn thì xác suất trúng càng cao so với các phần thưởng còn lại.',
            'max_awards':'Nhập số lượng phần thưởng. Khi phát hết, phần thưởng tự ẩn khỏi vòng quay. Nhập 0 nếu không giới hạn.',
            'active':'Bỏ chọn để tạm ẩn phần thưởng khỏi vòng quay.',
        }
class FinanceEntryForm(StyledModelForm):
    class Meta: model=FinanceEntry;fields=['direction','category','amount','occurred_at','reference','note','verified'];widgets={'occurred_at':forms.DateTimeInput(attrs={'type':'datetime-local'})}
class NutritionFactForm(StyledModelForm):
    class Meta: model=NutritionFact;fields=['ingredient','calories','protein','fat','carbohydrate','source','verified']
class PartnerConversionForm(StyledModelForm):
    class Meta: model=PartnerConversion;fields=['click','partner_order_ref','sale_amount','commission_amount','verified_at'];widgets={'verified_at':forms.DateTimeInput(attrs={'type':'datetime-local'})}
    def clean(self):
        data=super().clean()
        if data.get('sale_amount') is not None and data.get('commission_amount') is not None and data['commission_amount']>data['sale_amount']:
            self.add_error('commission_amount','Hoa hồng không thể lớn hơn giá trị đơn hàng.')
        return data
class CheckoutForm(forms.Form):
    recipient_name=forms.CharField(label='Tên người nhận',max_length=150)
    phone=forms.CharField(label='Số điện thoại',max_length=30)
    address=forms.CharField(label='Địa chỉ nhận hàng',max_length=300)
    note=forms.CharField(label='Ghi chú (nếu có)',required=False,widget=forms.Textarea(attrs={'rows':2}))
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        for f in self.fields.values():f.widget.attrs['class']='form-control'
