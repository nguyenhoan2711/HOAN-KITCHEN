"""Cấu hình kiểm thử độc lập; không tạo hoặc xóa database MySQL của người dùng."""
from .settings import *  # noqa: F403,F401

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',
    }
}
