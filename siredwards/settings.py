"""Settings for the Sir Edward's site.

Development needs nothing set: run `python manage.py runserver` and it uses a throwaway secret
key, debug mode and a local SQLite database (db.sqlite3).

On a live server, set these environment variables:
  DJANGO_SECRET_KEY     a long random string (setting it also switches debug mode off)
  DJANGO_ALLOWED_HOSTS  the site's domain names, comma separated, e.g. siredwards.com,www.siredwards.com
  DJANGO_DEBUG          '1' only to switch debug mode back on while fixing something
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY')
if SECRET_KEY:
    DEBUG = os.environ.get('DJANGO_DEBUG') == '1'
else:
    # development only: this key is public, so never run the live site without DJANGO_SECRET_KEY
    SECRET_KEY = 'dev-only-not-secret'
    DEBUG = True

ALLOWED_HOSTS = [h.strip() for h in os.environ.get('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',') if h.strip()]

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'menu',
    'orders',
    'staff',  # after menu and orders: it sets up permissions on their models (staff/roles.py)
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'siredwards.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],  # the site's pages
        'APP_DIRS': True,                  # plus each app's own templates/ (the admin's, for one)
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'siredwards.wsgi.application'

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'  # set to the restaurant's time zone, e.g. 'Africa/Accra', before orders move here
USE_I18N = True
USE_TZ = True

# The site's own CSS, JS and images stay in assets/ and are served at /assets/...
STATIC_URL = '/assets/'
STATICFILES_DIRS = [BASE_DIR / 'assets']
STATIC_ROOT = BASE_DIR / 'staticfiles'  # where `collectstatic` gathers everything for the live server

# Photos uploaded in the admin
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Staff sign in at /staff/login/ and land on the board; the admin has its own sign-in page
LOGIN_URL = 'staff-login'
LOGIN_REDIRECT_URL = 'staff-board'
LOGOUT_REDIRECT_URL = 'staff-login'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
