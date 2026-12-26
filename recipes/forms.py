from django import forms
from .models import Review
class ReviewForm(forms.ModelForm):
 rating=forms.TypedChoiceField(choices=[(i,f'{i} sao') for i in range(1,6)],coerce=int)
 class Meta:
  model=Review
  fields=['rating','comment']
  widgets={'comment':forms.Textarea(attrs={'rows':3,'placeholder':'Chia sẻ trải nghiệm của bạn'})}
