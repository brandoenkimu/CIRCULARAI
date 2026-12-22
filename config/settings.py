"""CircularAI settings. All secrets come from environment variables (.env.example lists them)."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_env():
    """Tiny .env loader so no extra dependency is needed."""
    f = BASE_DIR / '.env'
    if f.exists():
        for line in f.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                k, v = line.split('=', 1)
                os.environ.setdefault(k.strip(), v.strip())


_load_env()
env = os.environ.get

DEBUG = env('DJANGO_DEBUG', '1') == '1'
SECRET_KEY = env('DJANGO_SECRET_KEY', 'dev-only-insecure-key-change-me' if DEBUG else '')
if not SECRET_KEY:
    raise RuntimeError('Set DJANGO_SECRET_KEY in production')
ALLOWED_HOSTS = env('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1,testserver').split(',')
CSRF_TRUSTED_ORIGINS = [o for o in env('CSRF_TRUSTED_ORIGINS', '').split(',') if o]

INSTALLED_APPS = [
    'daphne',  # ASGI server: HTTP + WebSockets (chat)
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.humanize',
    'rest_framework',
    'channels',
    'apps.accounts',
    'apps.core',
    'apps.marketplace',
    'apps.logistics',
    'apps.chat',
    'apps.payments',
    'apps.ml',
    'apps.firms',
    'apps.trust',
    'apps.staff',
    'apps.social',
    'apps.api',
]
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'apps.accounts.middleware.IdleTimeoutMiddleware',
    'apps.core.middleware.LastSeenMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'apps.core.middleware.ErrorTrackingMiddleware',
]
ROOT_URLCONF = 'config.urls'
ASGI_APPLICATION = 'config.asgi.application'
TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'apps.core.context.globals',
            ]
        },
    }
]

if env('DB_NAME'):  # PostgreSQL / Supabase (PostGIS can be enabled later)
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': env('DB_NAME'),
            'USER': env('DB_USER'),
            'PASSWORD': env('DB_PASSWORD'),
            'HOST': env('DB_HOST'),
            'PORT': env('DB_PORT', '5432'),
            'CONN_MAX_AGE': int(
                env('DB_CONN_MAX_AGE', '0')
            ),  # 0 = release the connection after every request; Supabase's pooler allows few clients
            'OPTIONS': {'sslmode': env('DB_SSLMODE', 'require')},  # Supabase requires SSL
            'DISABLE_SERVER_SIDE_CURSORS': env('DB_POOLER_TRANSACTION', '0') == '1'
            or env('DB_PORT', '5432') == '6543',
        }
    }  # the port-6543 transaction pooler needs this
else:
    DATABASES = {
        'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': BASE_DIR / 'db.sqlite3'}
    }

AUTH_USER_MODEL = 'accounts.User'
AUTHENTICATION_BACKENDS = ['apps.accounts.backends.EmailOrPhoneBackend']
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': f'django.contrib.auth.password_validation.{n}'}
    for n in [
        'UserAttributeSimilarityValidator',
        'MinimumLengthValidator',
        'CommonPasswordValidator',
        'NumericPasswordValidator',
    ]
]
PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.PBKDF2PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher',
]
LOGIN_URL = '/login/'
LOGOUT_REDIRECT_URL = '/'

LANGUAGE_CODE = 'en'
TIME_ZONE = 'Africa/Nairobi'
USE_I18N = True
USE_TZ = True
# Firebase Cloud Messaging (phone push). Paste the service-account JSON as one line, or give its file path.
FCM_SERVICE_ACCOUNT = env('FCM_SERVICE_ACCOUNT', '')
# Android app download. Set APP_DOWNLOAD_URL to the public Supabase Storage link of the APK; the landing page shows the download card only when it is set.
APP_DOWNLOAD_URL = env('APP_DOWNLOAD_URL', '')
APP_VERSION = env('APP_VERSION', '')
APP_SIZE_MB = env('APP_SIZE_MB', '')
# Vercel Cron calls /cron/reminders/ with 'Authorization: Bearer <CRON_SECRET>'. Set CRON_SECRET to a long random string.
CRON_SECRET = env('CRON_SECRET', '')
# Newest Android build number the app should offer, and the oldest allowed (the AppRelease table in Django admin overrides these).
APP_MIN_VERSION = env('APP_MIN_VERSION', '')

STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage'},
}
# Photo storage. With the three SUPABASE_* values set, uploads go to Supabase Storage (needed on Vercel).
SUPABASE_URL = env('SUPABASE_URL', '')
SUPABASE_SERVICE_KEY = env('SUPABASE_SERVICE_KEY', '')
SUPABASE_BUCKET = env('SUPABASE_BUCKET', '')
if SUPABASE_URL and SUPABASE_SERVICE_KEY and SUPABASE_BUCKET:
    STORAGES['default'] = {'BACKEND': 'apps.core.storage.SupabaseStorage'}
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
DATA_UPLOAD_MAX_MEMORY_SIZE = 8 * 1024 * 1024  # scan photos are resized client-side; 8 MB hard cap

# Channels: in-memory layer for development. Use channels-redis in production (REDIS_URL).
if env('REDIS_URL'):
    CHANNEL_LAYERS = {
        'default': {
            'BACKEND': 'channels_redis.core.RedisChannelLayer',
            'CONFIG': {'hosts': [env('REDIS_URL')]},
        }
    }
else:
    CHANNEL_LAYERS = {'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}}

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': ['rest_framework.authentication.SessionAuthentication'],
    'DEFAULT_PERMISSION_CLASSES': ['rest_framework.permissions.IsAuthenticated'],
    'DEFAULT_THROTTLE_CLASSES': [
        'rest_framework.throttling.UserRateThrottle',
        'rest_framework.throttling.AnonRateThrottle',
    ],
    'DEFAULT_THROTTLE_RATES': {'user': '240/min', 'anon': '60/min', 'scan': '20/min'},
}

# Security
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'  # OSM tile servers require a Referer
X_FRAME_OPTIONS = 'DENY'
if not DEBUG:
    SECURE_SSL_REDIRECT = env('SECURE_SSL_REDIRECT', '1') == '1'
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
IDLE_TIMEOUT_SECONDS = 20 * 60
LOGIN_MAX_FAILURES, LOGIN_LOCK_SECONDS = 5, 15 * 60
EMAIL_HOST = env('EMAIL_HOST', '')
# If an SMTP host is set we always send for real, even when an old EMAIL_BACKEND=console line is still in .env.
EMAIL_BACKEND = (
    'django.core.mail.backends.smtp.EmailBackend'
    if EMAIL_HOST
    else env('EMAIL_BACKEND', 'django.core.mail.backends.console.EmailBackend')
)
EMAIL_PORT = int(env('EMAIL_PORT', '587'))
EMAIL_HOST_USER = env('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = env('EMAIL_HOST_PASSWORD', '').replace(' ', '')
EMAIL_USE_TLS = env('EMAIL_USE_TLS', '1') == '1'
EMAIL_TIMEOUT = 15
# Addresses on these domains have no real inbox (demo/staff placeholders). Their mail is delivered to OWNER_EMAIL instead.
OWNER_EMAIL = env('OWNER_EMAIL', '')
FAKE_EMAIL_DOMAINS = [
    d.strip().lower()
    for d in env('FAKE_EMAIL_DOMAINS', 'circularai.app,circularai.local').split(',')
    if d.strip()
]
DEFAULT_FROM_EMAIL = env(
    'DEFAULT_FROM_EMAIL', f'CircularAI <{EMAIL_HOST_USER or "no-reply@circularai.local"}>'
)

# M-Pesa Daraja
MPESA = {
    'ENV': env('MPESA_ENV', 'sandbox'),
    'CONSUMER_KEY': env('MPESA_CONSUMER_KEY', ''),
    'CONSUMER_SECRET': env('MPESA_CONSUMER_SECRET', ''),
    'SHORTCODE': env('MPESA_SHORTCODE', '174379'),
    'PASSKEY': env('MPESA_PASSKEY', ''),
    'INITIATOR': env('MPESA_INITIATOR_NAME', ''),
    'INITIATOR_PASSWORD': env('MPESA_INITIATOR_PASSWORD', ''),
    'CERT_PATH': env('MPESA_CERT_PATH', ''),
    'SECURITY_CREDENTIAL': env('MPESA_SECURITY_CREDENTIAL', ''),
    'B2C_SHORTCODE': env('MPESA_B2C_SHORTCODE', '600998'),  # sandbox B2C test shortcode
    'CALLBACK_BASE': env('MPESA_CALLBACK_BASE', '').rstrip('/'),
    'CALLBACK_SECRET': env('MPESA_CALLBACK_SECRET', 'dev-secret'),
}

# ML
ML_DIR = BASE_DIR / 'ml_models'
ML_DATASET = BASE_DIR / 'data' / 'trashnet'
ML_FEEDBACK = BASE_DIR / 'data' / 'feedback'

# Social sign-in (OAuth 2.0 authorization-code flow). Leave blank to hide/disable a provider.
OAUTH = {
    'google': {
        'id': env('GOOGLE_CLIENT_ID', ''),
        'secret': env('GOOGLE_CLIENT_SECRET', ''),
        'auth': 'https://accounts.google.com/o/oauth2/v2/auth',
        'token': 'https://oauth2.googleapis.com/token',
        'info': 'https://openidconnect.googleapis.com/v1/userinfo',
        'scope': 'openid email profile',
    },
    'facebook': {
        'id': env('FACEBOOK_APP_ID', ''),
        'secret': env('FACEBOOK_APP_SECRET', ''),
        'auth': 'https://www.facebook.com/v19.0/dialog/oauth',
        'token': 'https://graph.facebook.com/v19.0/oauth/access_token',
        'info': 'https://graph.facebook.com/me?fields=id,name,email',
        'scope': 'email,public_profile',
    },
}
SITE_URL = env('SITE_URL', 'http://localhost:8000').rstrip('/')

# Developer convenience only: show demo-account chips on the login page and print staff codes on screen. Keep 0 for anything users see.
SHOW_DEMO_LOGINS = env('SHOW_DEMO_LOGINS', '0') == '1'

# Dispatch: assign a collector automatically the moment a pickup is requested (admins can still reassign).
AUTO_DISPATCH = env('AUTO_DISPATCH', '1') == '1'

# Transparent collector tariff: the same formula for every collector, so pay never depends on who they are.
TARIFF = {
    'BASE': int(env('TARIFF_BASE', '100')),
    'PER_KG': float(env('TARIFF_PER_KG', '5')),
    'PER_KM': float(env('TARIFF_PER_KM', '12')),
}
PLATFORM_FEE = float(
    env('PLATFORM_FEE', '0.05')
)  # share of the material / product price kept by the platform

SMS = {
    'USERNAME': env('AT_USERNAME', ''),
    'API_KEY': env('AT_API_KEY', ''),
    'SENDER': env('AT_SENDER', ''),
}  # Africa's Talking


# Web-push (generate with: python manage.py vapid_keys) and WhatsApp Cloud API. Both optional.
VAPID = {
    'public': env('VAPID_PUBLIC_KEY', ''),
    'private': env('VAPID_PRIVATE_KEY', '').replace('\\n', '\n'),
    'subject': env('VAPID_SUBJECT', 'mailto:' + (env('OWNER_EMAIL', '') or 'admin@circularai.app')),
}
WHATSAPP = {'token': env('WHATSAPP_TOKEN', ''), 'phone_id': env('WHATSAPP_PHONE_ID', '')}
STAFF_WORKDAY_START = env('STAFF_WORKDAY_START', '09:00')
MODEL_TARGET_ACCURACY = float(
    env('MODEL_TARGET_ACCURACY', '0.85')
)  # objective: at least 85% on the held-out set


# Rate limits, typing indicators and login lockouts live in the cache. On serverless hosting (Vercel) every
# request can land on a different machine, so a shared database cache is used there:
#   set USE_DB_CACHE=1 and run: python manage.py createcachetable
if env('USE_DB_CACHE', '0') == '1':
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.db.DatabaseCache',
            'LOCATION': 'django_cache',
        }
    }
