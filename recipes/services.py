"""Giải thích được; không đưa ra kết luận y tế/dinh dưỡng."""
from datetime import datetime
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from .models import Recipe,Activity,Favorite,Review

def recommend(user,limit=8,available='',budget=None,minutes=None):
 recipes=list(Recipe.objects.filter(published=True).prefetch_related('items__ingredient'))
 if not recipes:return []
 profile=getattr(user,'profile',None) if getattr(user,'is_authenticated',False) else None
 avoid=[x.strip().lower() for x in (profile.avoid_ingredients if profile else '').split(',') if x.strip()]
 candidates=[r for r in recipes if not any(a in item.ingredient.name.lower() for a in avoid for item in r.items.all())]
 if not candidates:return []
 season=('spring' if datetime.now().month in (2,3,4) else 'summer' if datetime.now().month in (5,6,7) else 'autumn' if datetime.now().month in (8,9,10) else 'winter')
 available_set={v.strip().lower() for v in available.split(',') if v.strip()}
 preference=(profile.preferences if profile else '')
 liked_ids=set(Favorite.objects.filter(user=user).values_list('recipe_id',flat=True)) if getattr(user,'is_authenticated',False) else set()
 histories=set(Activity.objects.filter(user=user,kind='view').values_list('recipe_id',flat=True)) if getattr(user,'is_authenticated',False) else set()
 ratings=dict(Review.objects.filter(user=user).values_list('recipe_id','rating')) if getattr(user,'is_authenticated',False) else {}
 documents=[f'{r.title} {r.summary} {r.category.name} '+ ' '.join(i.ingredient.name for i in r.items.all()) for r in candidates]
 corpus=documents+[preference or 'ẩm thực']
 try:
  matrix=TfidfVectorizer(ngram_range=(1,2)).fit_transform(corpus)
  sim=cosine_similarity(matrix[-1],matrix[:-1])[0]
 except ValueError:sim=[0]*len(candidates)
 cap_budget=budget if budget is not None else (profile.budget if profile else 100000)
 cap_time=minutes if minutes is not None else (profile.max_minutes if profile else 45)
 rows=[]
 for idx,r in enumerate(candidates):
  ing={i.ingredient.name.lower() for i in r.items.all()}
  ingredient_score=len(ing & available_set)/max(len(ing),1) if available_set else .5
  season_score=1 if r.season in ('all',season) else 0
  budget_score=min(1,cap_budget/max(r.budget,1))
  time_score=min(1,cap_time/max(r.minutes,1))
  preference_score=float(sim[idx])
  behavior_score=min(1,(.5 if r.pk in liked_ids else 0)+(.2 if r.pk in histories else 0)+(.3*ratings.get(r.pk,0)/5))
  score=.25*ingredient_score+.2*season_score+.15*budget_score+.15*time_score+.15*preference_score+.1*behavior_score
  explanations=[]
  if season_score:explanations.append('phù hợp mùa hiện tại')
  if budget_score==1:explanations.append('trong ngân sách')
  if time_score==1:explanations.append('đúng thời gian mong muốn')
  if available_set and ing & available_set:explanations.append('tận dụng nguyên liệu sẵn có')
  if preference_score>.1:explanations.append('gần với sở thích')
  rows.append({'recipe':r,'score':round(score,3),'reason':', '.join(explanations) or 'món đáng khám phá'})
 return sorted(rows,key=lambda r:r['score'],reverse=True)[:limit]
