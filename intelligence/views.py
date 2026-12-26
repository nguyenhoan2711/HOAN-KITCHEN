from datetime import timedelta
from django.utils import timezone
from django.db.models import Count
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import render
from django.http import HttpResponse
from recipes.models import Activity,Recipe,Favorite

def trends(request):
 period=request.GET.get('period','week')
 if period not in ('day','week','month'):
  period='week'
 days={'day':1,'week':7,'month':30}.get(period,7)
 qs=Activity.objects.filter(occurred_at__gte=timezone.now()-timedelta(days=days))
 popular=list(qs.filter(kind='view',recipe__isnull=False).values('recipe__title','recipe__slug').annotate(total=Count('id')).order_by('-total')[:10])
 searched=list(qs.filter(kind='search').exclude(query='').values('query').annotate(total=Count('id')).order_by('-total')[:10])
 context={'popular':popular,'searched':searched,'period':period,'sample':not qs.exists()}
 if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
  return render(request,'intelligence/_trends_results.html',context)
 return render(request,'intelligence/trends.html',context)
@staff_member_required
def dashboard(request):
 return render(request,'intelligence/dashboard.html',{'recipe_count':Recipe.objects.count(),'view_count':Activity.objects.filter(kind='view').count(),'save_count':Favorite.objects.count(),'recent':Activity.objects.order_by('-occurred_at')[:20]})
