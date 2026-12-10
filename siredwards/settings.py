"""Settings for the Sir Edward's site.

Development needs nothing set: run `uv run python manage.py runserver` and it uses a throwaway
secret key, debug mode, a local SQLite database (db.sqlite3) and the media/ folder for photos.

On the live server, set these environment variables (the host has a page for them):
  DJANGO_SECRET_KEY     a long random string; setting it switches debug mode off. Make one with
                        uv run python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"
  DJANGO_ALLOWED_HOSTS  the site's domain names, comma separated, e.g. siredwards.com,www.siredwards.com
  DATABASE_URL          the Postgres database: postgres://user:password@host:5432/name (the host gives you this)
  DJANGO_PROXY_COUNT    how many proxies stand between visitors and the site: 1 on Render, Railway, Fly and
                        the like (it lets the site see visitors' real IP addresses and that they used HTTPS)
  DJANGO_TIME_ZONE      the restaurant's time zone, e.g. Africa/Accra (default UTC)

  Uploaded photos, either in S3-compatible storage (Cloudflare R2, AWS S3, Backblaze B2...):
  S3_BUCKET, S3_ACCESS_KEY_ID, S3_SECRET_ACCESS_KEY, S3_ENDPOINT_URL (not for AWS), S3_REGION (AWS only),
  S3_PUBLIC_DOMAIN      the bucket's public address, e.g. photos.siredwards.com
  or on a disk the host keeps between deploys:
  DJANGO_MEDIA_ROOT     the folder, e.g. /data/media

  DJANGO_DEBUG          '1' only to switch debug mode back on while fixing something
"""
import os
from datetime import timedelta
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
env = os.environ.get

SECRET_KEY = env('DJANGO_SECRET_KEY')
LIVE = bool(SECRET_KEY)
if LIVE:
    DEBUG = env('DJANGO_DEBUG') == '1'
else:
    # development only: this key is public, so never run the live site without DJANGO_SECRET_KEY
    SECRET_KEY = 'dev-only-not-secret'
    DEBUG = True

ALLOWED_HOSTS = [h.strip() for h in env('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',') if h.strip()]

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'whitenoise.runserver_nostatic',  # runserver serves static files the way the live site does
    'django.contrib.staticfiles',
    'axes',     # limits wrong passwords (see "Signing in" below)
    'menu',
    'orders',
    'staff',  # after axes, menu and orders: it sets up permissions on their models (staff/roles.py)
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',  # serves /assets/ quickly, before Django does any work
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'axes.middleware.AxesMiddleware',  # last: turns a locked-out sign-in into the "too many tries" page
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


# --- Database: SQLite while developing, Postgres on the live server ---------------------------

if env('DATABASE_URL'):
    # conn_max_age keeps connections open between requests; health checks drop ones the database closed
    DATABASES = {'default': dj_database_url.parse(env('DATABASE_URL'), conn_max_age=600, conn_health_checks=True)}
elif LIVE:
    # most hosts wipe the server's own disk on every deploy, and a SQLite file with it: refuse to start
    raise ImproperlyConfigured('Set DATABASE_URL on the live server.')
else:
    DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': BASE_DIR / 'db.sqlite3'}}


# --- Signing in ----------------------------------------------------------------------------------

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

AUTHENTICATION_BACKENDS = [
    'axes.backends.AxesStandaloneBackend',         # first: says no to a locked-out sign-in
    'django.contrib.auth.backends.ModelBackend',   # then the usual username and password check
]

# Staff sign in at /staff/login/ and land on the board; the admin has its own sign-in page
LOGIN_URL = 'staff-login'
LOGIN_REDIRECT_URL = 'staff-board'
LOGOUT_REDIRECT_URL = 'staff-login'

# Wrong passwords (django-axes), on the staff and admin sign-in pages alike: after 5 wrong tries
# for one username from one place, that username is locked there for 15 minutes. Counting
# username and address together means a stranger can't lock the staff out from elsewhere.
# A manager unlocks someone sooner in the admin: Axes > Access attempts, delete their row.
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = timedelta(minutes=15)
AXES_LOCKOUT_PARAMETERS = [['username', 'ip_address']]
AXES_RESET_ON_SUCCESS = True
AXES_LOCKOUT_TEMPLATE = 'staff/locked.html'
AXES_CLIENT_IP_CALLABLE = 'siredwards.proxy.client_ip'
AXES_DISABLE_ACCESS_LOG = True  # orders already record who did what; no need to log every sign-in


# --- Behind the host's proxy, and HTTPS ----------------------------------------------------------

# Hosts put a proxy in front of the site that handles HTTPS and passes requests on. It tells the
# site what it saw in X-Forwarded-For (the visitor's address) and X-Forwarded-Proto (https or not).
PROXY_COUNT = int(env('DJANGO_PROXY_COUNT', '0'))
if PROXY_COUNT:
    # only behind a proxy: it replaces this header, so visitors can't fake it
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

if LIVE:
    SECURE_SSL_REDIRECT = env('DJANGO_SSL_REDIRECT', '1') == '1'  # http:// addresses go to https://
    SESSION_COOKIE_SECURE = True   # the sign-in cookie is only ever sent over HTTPS
    CSRF_COOKIE_SECURE = True
    # tells browsers to use HTTPS for this site from now on, even if someone types http://.
    # Only for this domain: subdomains (if you ever have one without HTTPS) aren't affected.
    SECURE_HSTS_SECONDS = int(env('DJANGO_HSTS_SECONDS', str(60 * 60 * 24 * 365)))
    SILENCED_SYSTEM_CHECKS = ['security.W005', 'security.W021']  # subdomains and the browsers' preload list: see above
# The CSRF cookie stays readable by the page's own scripts (CSRF_COOKIE_HTTPONLY off, Django's default):
# order.js, track.js and staff.js send it back in the X-CSRFToken header.


# --- Time and language ---------------------------------------------------------------------------

LANGUAGE_CODE = 'en-us'
TIME_ZONE = env('DJANGO_TIME_ZONE', 'UTC')  # the board's "finished today" and the times staff see
USE_I18N = True
USE_TZ = True


# --- Files: the site's own (static) and uploaded photos (media) ----------------------------------

# The site's own CSS, JS and images stay in assets/ and are served at /assets/...
STATIC_URL = '/assets/'
STATICFILES_DIRS = [BASE_DIR / 'assets']
STATIC_ROOT = BASE_DIR / 'staticfiles'  # where `collectstatic` gathers everything for the live server

STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    # live: collectstatic adds a fingerprint to each file name (base.3f9a1c.css), so browsers can keep
    # files for a year and still get a changed one at once; it also stores compressed copies.
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage' if LIVE
                    else 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}

# Photos uploaded in the admin
MEDIA_URL = '/media/'
MEDIA_ROOT = Path(env('DJANGO_MEDIA_ROOT', BASE_DIR / 'media'))
MEDIA_ON_S3 = bool(env('S3_BUCKET'))
if MEDIA_ON_S3:
    public_domain = env('S3_PUBLIC_DOMAIN')
    STORAGES['default'] = {
        'BACKEND': 'storages.backends.s3.S3Storage',
        'OPTIONS': {
            'bucket_name': env('S3_BUCKET'),
            'access_key': env('S3_ACCESS_KEY_ID'),
            'secret_key': env('S3_SECRET_ACCESS_KEY'),
            'endpoint_url': env('S3_ENDPOINT_URL'),
            'region_name': env('S3_REGION'),
            'custom_domain': public_domain,
            'querystring_auth': not public_domain,  # no public address: links that expire after an hour
            'file_overwrite': False,  # a new photo gets a new name, so browsers may keep each for a year
            'object_parameters': {'CacheControl': 'public, max-age=31536000, immutable'},
        },
    }


# --- Errors: printed where the host's logs pick them up ------------------------------------------

# Django's own default prints server errors only in debug mode, which would hide them on the live site
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'console': {'class': 'logging.StreamHandler'}},
    'root': {'handlers': ['console'], 'level': 'WARNING'},
    'loggers': {
        'django': {'handlers': ['console'], 'level': env('DJANGO_LOG_LEVEL', 'INFO'), 'propagate': False},
    },
}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
