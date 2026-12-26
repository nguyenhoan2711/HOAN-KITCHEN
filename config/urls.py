from django.contrib import admin
from django.urls import path,include
from django.conf import settings
from django.conf.urls.static import static
from recipes.views import home
from django.views.generic import RedirectView
from foodapi_market.views import market_dashboard
urlpatterns=[path('',home,name='home'),path('tai-khoan/',include('accounts.urls')),path('cong-thuc/',include('recipes.urls')),path('thuc-don/',include('planner.urls')),path('xu-huong/',include('intelligence.urls')),path('ai/',include('assistant_ai.urls')),path('gia-nguyen-lieu/',RedirectView.as_view(pattern_name='foodapi_market', permanent=False),name='winmart_prices'),path('gia-thi-truong/',market_dashboard,name='foodapi_market'),path('cua-hang/',include('commerce.urls')),path('hop-thu/',include('messaging.urls')),path('quan-tri/thuong-mai/',include('commerce.admin_urls')),path('quan-tri/',include('intelligence.admin_urls')),path('django-admin/',admin.site.urls)]
if settings.DEBUG: urlpatterns+=static(settings.MEDIA_URL,document_root=settings.MEDIA_ROOT)
