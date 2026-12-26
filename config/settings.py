import os
from pathlib import Path
from dotenv import load_dotenv
BASE_DIR=Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR/'.env', override=True)
SECRET_KEY=os.getenv('SECRET_KEY','dev-only-replace-before-deploy')
DEBUG=os.getenv('DEBUG','False').lower()=='true'
ALLOWED_HOSTS=[h.strip() for h in os.getenv('ALLOWED_HOSTS','127.0.0.1,localhost').split(',') if h.strip()]
INSTALLED_APPS=['django.contrib.admin','django.contrib.auth','django.contrib.contenttypes','django.contrib.sessions','django.contrib.messages','django.contrib.staticfiles','accounts','recipes','planner','intelligence','assistant_ai','winmart_sync','foodapi_market','commerce','messaging']
MIDDLEWARE=['django.middleware.security.SecurityMiddleware','django.contrib.sessions.middleware.SessionMiddleware','django.middleware.common.CommonMiddleware','django.middleware.csrf.CsrfViewMiddleware','django.contrib.auth.middleware.AuthenticationMiddleware','commerce.middleware.VisitTrackingMiddleware','django.contrib.messages.middleware.MessageMiddleware','django.middleware.clickjacking.XFrameOptionsMiddleware']
ROOT_URLCONF='config.urls'
TEMPLATES=[{'BACKEND':'django.template.backends.django.DjangoTemplates','DIRS':[BASE_DIR/'templates'],'APP_DIRS':True,'OPTIONS':{'context_processors':['django.template.context_processors.debug','django.template.context_processors.request','django.contrib.auth.context_processors.auth','django.contrib.messages.context_processors.messages','commerce.context.premium_context','messaging.context.inbox_context']}}]
WSGI_APPLICATION='config.wsgi.application'
if os.getenv('DB_ENGINE','sqlite')=='mysql':
 import pymysql
 # Django yêu cầu mysqlclient >= 2.2.1; PyMySQL cung cấp giao diện tương thích MySQLdb.
 # Chỉ dùng shim tại đây, không thay đổi phiên bản thư viện được cài.
 pymysql.install_as_MySQLdb()
 if pymysql.version_info < (2, 2, 1):
  pymysql.version_info = (2, 2, 1, 'final', 0)
 DATABASES={'default':{'ENGINE':'django.db.backends.mysql','NAME':os.getenv('DB_NAME','savora'),'USER':os.getenv('DB_USER','root'),'PASSWORD':os.getenv('DB_PASSWORD',''),'HOST':os.getenv('DB_HOST','127.0.0.1'),'PORT':os.getenv('DB_PORT','3306'),'OPTIONS':{'charset':'utf8mb4'}}}
else:
 DATABASES={'default':{'ENGINE':'django.db.backends.sqlite3','NAME':BASE_DIR/'db.sqlite3'}}
AUTH_PASSWORD_VALIDATORS=[{'NAME':'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},{'NAME':'django.contrib.auth.password_validation.MinimumLengthValidator'},{'NAME':'django.contrib.auth.password_validation.CommonPasswordValidator'},{'NAME':'django.contrib.auth.password_validation.NumericPasswordValidator'}]
LANGUAGE_CODE='vi'
TIME_ZONE='Asia/Ho_Chi_Minh'
USE_I18N=True
USE_TZ=True
STATIC_URL='static/'
STATICFILES_DIRS=[BASE_DIR/'static']
STATIC_ROOT=BASE_DIR/'staticfiles'
MEDIA_URL='media/'
MEDIA_ROOT=BASE_DIR/'media'
DEFAULT_AUTO_FIELD='django.db.models.BigAutoField'
LOGIN_URL='login'
LOGIN_REDIRECT_URL='home'
LOGOUT_REDIRECT_URL='home'
CSRF_COOKIE_HTTPONLY=True
SESSION_COOKIE_HTTPONLY=True
SECURE_CONTENT_TYPE_NOSNIFF=True
X_FRAME_OPTIONS='DENY'

# SMTP chỉ gửi mail thật khi cấu hình trên máy chủ; mặc định ghi vào terminal khi phát triển.
EMAIL_BACKEND=os.getenv('EMAIL_BACKEND','django.core.mail.backends.console.EmailBackend')
EMAIL_HOST=os.getenv('EMAIL_HOST','')
EMAIL_PORT=int(os.getenv('EMAIL_PORT','587'))
EMAIL_HOST_USER=os.getenv('EMAIL_HOST_USER','')
EMAIL_HOST_PASSWORD=os.getenv('EMAIL_HOST_PASSWORD','')
EMAIL_USE_TLS=os.getenv('EMAIL_USE_TLS','True').lower()=='true'
DEFAULT_FROM_EMAIL=os.getenv('DEFAULT_FROM_EMAIL','HOAN KITCHEN <no-reply@localhost>')
PREMIUM_BANK_ID=os.getenv('PREMIUM_BANK_ID','')
PREMIUM_BANK_ACCOUNT=os.getenv('PREMIUM_BANK_ACCOUNT','')
PREMIUM_BANK_NAME=os.getenv('PREMIUM_BANK_NAME','')
PAYMENT_WEBHOOK_SECRET=os.getenv('PAYMENT_WEBHOOK_SECRET','')
# Chế độ demo thanh toán không phải ngân hàng thật, không ghi doanh thu.
PREMIUM_DEMO_PAYMENTS=DEBUG and os.getenv('PREMIUM_DEMO_PAYMENTS','False').lower()=='true'
