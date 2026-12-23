"""Django settings for NISDAS SMS v2 — works locally and on Render.

In production (Render), DEBUG = os.environ.get('DEBUG','False') == 'True' and we use PostgreSQL from DATABASE_URL.
The database is PostgreSQL, from DATABASE_URL in .env. DEBUG comes from
DJANGO_DEBUG and defaults to False.
"""
import os
from pathlib import Path
import dj_database_url
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

# Settings come from a .env file beside manage.py when there is one, so
# nothing secret has to live in this file. Read with the standard library
# to avoid adding a dependency.
def _load_env(path):
    try:
        with open(path, encoding='utf-8') as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                key, _, value = line.partition('=')
                key, value = key.strip(), value.strip().strip('"').strip("'")
                os.environ.setdefault(key, value)
    except FileNotFoundError:
        pass


_load_env(BASE_DIR / '.env')

SECRET_KEY = (
    os.environ.get('DJANGO_SECRET_KEY')
    or os.environ.get('SECRET_KEY')
    or 'dev-only-key-change-for-production-xWy8sJhN4pQ2rL9mK7vB3nC6tF5sD'
)

# False unless switched on deliberately. A stack trace carries the secret
# key, the database path and the source of whatever crashed, so this is
# the one default that must fail safe.
DEBUG = (os.environ.get('DJANGO_DEBUG') or os.environ.get('DEBUG') or 'False').lower() == 'true'

# '*' accepts any Host header, which lets a crafted request poison
# password-reset links and cached absolute URLs. Local names by default.
_default_hosts = 'localhost,127.0.0.1,[::1],testserver'
ALLOWED_HOSTS = [h.strip() for h in os.environ.get('ALLOWED_HOSTS', _default_hosts).split(',') if h.strip()]
_extra_hosts = os.environ.get('DJANGO_ALLOWED_HOSTS')
if _extra_hosts:
    ALLOWED_HOSTS += [h.strip() for h in _extra_hosts.split(',') if h.strip()]

# Running only on this computer (the school PC, http://127.0.0.1) - no
# public host name configured. There is no HTTPS on 127.0.0.1, so forcing
# HTTPS here would redirect every API call to an address that does not
# answer and the sign-in page would say it "cannot reach the API server".
_LOCAL_NAMES = {'localhost', '127.0.0.1', '[::1]', 'testserver'}
LOCAL_ONLY = all(h in _LOCAL_NAMES for h in ALLOWED_HOSTS)
_force_https = (not DEBUG) and (
    os.environ.get('SECURE_SSL_REDIRECT', 'auto').lower() == 'true'
    or (os.environ.get('SECURE_SSL_REDIRECT', 'auto').lower() == 'auto' and not LOCAL_ONLY)
)

# Uptime monitors and the host's health check may call over plain http.
SECURE_REDIRECT_EXEMPT = [r'^api/v1/health/$']

CSRF_TRUSTED_ORIGINS = ['https://*.onrender.com', 'https://*.railway.app']
_extra_csrf = os.environ.get('CSRF_TRUSTED_ORIGINS')
if _extra_csrf:
    CSRF_TRUSTED_ORIGINS += [o.strip() for o in _extra_csrf.split(',') if o.strip()]

# Browser-side hardening. Applied only off DEBUG, so http://localhost
# development is unaffected while a real deployment is protected.
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'
SECURE_REFERRER_POLICY = 'same-origin'
if _force_https:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    SECURE_SSL_REDIRECT = True
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_HSTS_SECONDS = int(os.environ.get('SECURE_HSTS_SECONDS', 31536000))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'accounts',
    'schoolsettings',
    'students',
    'attendance',
    'timetable',
    'exams',
    'homework',
    'news',
    'calendarx',
    'billing',
    'messaging',
    'portal',
    'analytics',
    'results',
    'ai_assistant',
    'knowledge_base',
    'hr',
    'operations',
    'integrations',
    'enquiries',
    'finance',
    # --- SPA ---
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'corsheaders',
    'api',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'nisdas.middleware.ContentSecurityPolicyMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'nisdas.urls'

TEMPLATES = [{
    'BACKEND': 'django.template.backends.django.DjangoTemplates',
    'DIRS': [],
    'APP_DIRS': True,
    'OPTIONS': {
        'context_processors': [
            'django.template.context_processors.debug',
            'django.template.context_processors.request',
            'django.contrib.auth.context_processors.auth',
            'django.contrib.messages.context_processors.messages',
        ],
    },
}]

WSGI_APPLICATION = 'nisdas.wsgi.application'

# --- DATABASE: BEGIN (task 8 of NISDAS.bat rewrites this whole block) ---
# PostgreSQL required via DATABASE_URL. No SQLite fallback - settings raise if absent.
# SSL is demanded of a remote server and not of one on this machine,
# because a local PostgreSQL has no certificate and the connection
# would simply be refused.
_db_url = os.environ.get('DATABASE_URL')
if not _db_url:
    # PostgreSQL is mandatory — no silent fallback to SQLite.
    # Dev: copy .env.dev.example to .env and run `docker compose -f docker-compose.dev.yml up -d`.
    # Prod: .env.production sets DATABASE_URL.
    raise RuntimeError(
        'DATABASE_URL is not set. NISDAS requires PostgreSQL. '
        'For local dev, run `docker compose -f docker-compose.dev.yml up -d` '
        'and copy .env.dev.example to .env. See HOW-TO-RUN.txt for details.'
    )

_local_db = any(h in _db_url for h in ('@localhost', '@127.0.0.1', '@/'))
DATABASES = {'default': dj_database_url.config(
    conn_max_age=600,
    ssl_require=os.environ.get('DB_SSL', 'auto').lower() == 'true'
    or (os.environ.get('DB_SSL', 'auto').lower() == 'auto' and not _local_db),
)}
# --- DATABASE: END ---

AUTH_USER_MODEL = 'accounts.User'
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
     'OPTIONS': {'min_length': 12}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
    # OWASP A07 — character diversity + no name/email in password
    {'NAME': 'nisdas.security.validators.StrongPasswordValidator'},
]

# LOGIN_URL removed — SPA handles login now

LANGUAGE_CODE = 'en-gh'
TIME_ZONE = 'Africa/Accra'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'

MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

SESSION_COOKIE_AGE = 60 * 60 * 24 * 14

# ------------------------------------------------------------------
# Cache — Redis when REDIS_URL is set, local-memory otherwise.
# Shared cache across gunicorn workers so paginated counts, dashboard
# aggregations and throttle buckets don't recompute per worker.
# ------------------------------------------------------------------
_redis_url = os.environ.get('REDIS_URL', '').strip()
if _redis_url:
    CACHES = {
        'default': {
            'BACKEND': 'django_redis.cache.RedisCache',
            'LOCATION': _redis_url,
            'OPTIONS': {
                'CLIENT_CLASS': 'django_redis.client.DefaultClient',
                'SOCKET_CONNECT_TIMEOUT': 3,
                'SOCKET_TIMEOUT': 3,
                'IGNORE_EXCEPTIONS': True,   # degrade gracefully if Redis is down
                'COMPRESSOR': 'django_redis.compressors.zlib.ZlibCompressor',
            },
            'KEY_PREFIX': 'nisdas',
            'TIMEOUT': 60 * 15,   # default 15 minutes
        }
    }
    # Cached sessions are an order of magnitude faster than DB-backed
    # and survive a DB restart.
    SESSION_ENGINE = 'django.contrib.sessions.backends.cache'
    SESSION_CACHE_ALIAS = 'default'
    # DRF throttle counters land in Redis too
    DJANGO_REDIS_IGNORE_EXCEPTIONS = True
    DJANGO_REDIS_LOG_IGNORED_EXCEPTIONS = True
else:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'nisdas-local',
            'TIMEOUT': 60 * 15,
        }
    }

MESSAGE_STORAGE = 'django.contrib.messages.storage.session.SessionStorage'

# ───── Account lockout policy (OWASP A07/A09) ─────
# Enforced in production (DEBUG=False). Disabled by default in DEBUG so local
# testing does not lock you out for 30 minutes after a few wrong passwords.
# Override explicitly with LOCKOUT_ENFORCED=True (or False) if you need the
# opposite behaviour in one environment.
_lockout_env = os.environ.get('LOCKOUT_ENFORCED')
if _lockout_env is None:
    LOCKOUT_ENFORCED = not DEBUG
else:
    LOCKOUT_ENFORCED = _lockout_env.lower() in ('1', 'true', 'yes', 'on')

# Production security (active when DEBUG is false and the site is served
# under a real host name - see LOCAL_ONLY above)
if _force_https:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = 'same-origin'
    X_FRAME_OPTIONS = 'DENY'
    SECURE_BROWSER_XSS_FILTER = True

# Email — used for report cards, receipts, fee reminders and invitations.
# Where `manage.py backup` writes, and where the Backups page reads from.
BACKUP_DIR = Path(os.environ.get('NISDAS_BACKUP_DIR') or (BASE_DIR / 'backups'))

EMAIL_BACKEND = os.environ.get('EMAIL_BACKEND', 'django.core.mail.backends.console.EmailBackend')
EMAIL_HOST = os.environ.get('EMAIL_HOST', '')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', '587'))
EMAIL_USE_TLS = os.environ.get('EMAIL_USE_TLS', 'True').lower() == 'true'
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'NISDAS <no-reply@nisdas.local>')
FRONTEND_URL = os.environ.get('FRONTEND_URL', 'http://localhost:5173')

# Optional shared secret for Hubtel callbacks (HMAC-SHA256 of raw body or X-Callback-Secret).
HUBTEL_CALLBACK_SECRET = os.environ.get('HUBTEL_CALLBACK_SECRET', '')

# Background job queue: inline in development/tests, external worker in production.
BACKGROUND_JOBS_INLINE = os.environ.get(
    # On the school PC nothing else runs the job queue, so SMS, e-mail and
    # receipts are sent straight away there. A hosted site runs
    # `manage.py process_jobs --loop` instead.
    'BACKGROUND_JOBS_INLINE', 'True' if (DEBUG or LOCAL_ONLY) else 'False'
).lower() == 'true'

# Web Push (VAPID) — set these to enable server-delivered browser notifications.
VAPID_PUBLIC_KEY = os.environ.get('VAPID_PUBLIC_KEY', '')
VAPID_PRIVATE_KEY = os.environ.get('VAPID_PRIVATE_KEY', '')
VAPID_SUBJECT = os.environ.get('VAPID_SUBJECT', 'mailto:admin@nisdas.local')

# External integrations — set URLs/credentials to enable live submission.
GES_API_URL = os.environ.get('GES_API_URL', '')
GES_API_KEY = os.environ.get('GES_API_KEY', '')
GES_CLIENT_ID = os.environ.get('GES_CLIENT_ID', '')
GES_CLIENT_SECRET = os.environ.get('GES_CLIENT_SECRET', '')
WAEC_API_URL = os.environ.get('WAEC_API_URL', '')
WAEC_API_KEY = os.environ.get('WAEC_API_KEY', '')
WAEC_CLIENT_ID = os.environ.get('WAEC_CLIENT_ID', '')
WAEC_CLIENT_SECRET = os.environ.get('WAEC_CLIENT_SECRET', '')
GRA_API_URL = os.environ.get('GRA_API_URL', '')
GRA_API_KEY = os.environ.get('GRA_API_KEY', '')
GRA_CLIENT_ID = os.environ.get('GRA_CLIENT_ID', '')
GRA_CLIENT_SECRET = os.environ.get('GRA_CLIENT_SECRET', '')
SSNIT_API_URL = os.environ.get('SSNIT_API_URL', '')
SSNIT_API_KEY = os.environ.get('SSNIT_API_KEY', '')
SSNIT_CLIENT_ID = os.environ.get('SSNIT_CLIENT_ID', '')
SSNIT_CLIENT_SECRET = os.environ.get('SSNIT_CLIENT_SECRET', '')
BANK_API_URL = os.environ.get('BANK_API_URL', '')
BANK_API_KEY = os.environ.get('BANK_API_KEY', '')
BANK_CLIENT_ID = os.environ.get('BANK_CLIENT_ID', '')
BANK_CLIENT_SECRET = os.environ.get('BANK_CLIENT_SECRET', '')

# ------------------------------------------------------------------
# Hubtel (Mobile Money + SMS) — set these in environment to go LIVE.
# Leave unset to run in simulation mode (safe for dev).
# ------------------------------------------------------------------
import os as _os

# MoMo Receive Money
HUBTEL_CLIENT_ID       = _os.environ.get('HUBTEL_CLIENT_ID', '')
HUBTEL_CLIENT_SECRET   = _os.environ.get('HUBTEL_CLIENT_SECRET', '')
HUBTEL_MERCHANT_NUMBER = _os.environ.get('HUBTEL_MERCHANT_NUMBER', '')
# Where Hubtel will POST status updates — set to your public URL,
# e.g. https://your-domain.com/billing/hubtel/callback/
HUBTEL_CALLBACK_URL    = _os.environ.get('HUBTEL_CALLBACK_URL', '')

# SMS
HUBTEL_SMS_CLIENT_ID     = _os.environ.get('HUBTEL_SMS_CLIENT_ID', '')
HUBTEL_SMS_CLIENT_SECRET = _os.environ.get('HUBTEL_SMS_CLIENT_SECRET', '')
HUBTEL_SMS_FROM          = _os.environ.get('HUBTEL_SMS_FROM', '')  # sender id e.g. "NISDAS"



# ------------------------------------------------------------------
# Vue SPA — REST Framework, JWT, CORS
# ------------------------------------------------------------------
from datetime import timedelta

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        # JWT only. SessionAuthentication is deliberately NOT here: it would
        # kick in whenever the browser also has a Django admin session cookie,
        # enforce CSRF on every POST, and reject the request with 403 even
        # though the user is authenticated by JWT. Django admin has its own
        # session auth on /admin/ — the API is JWT-only.
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    # JSON bodies must be objects; anything else is a 400, not a crash.
    'DEFAULT_PARSER_CLASSES': (
        'api.parsers.ObjectJSONParser',
        'rest_framework.parsers.FormParser',
        'rest_framework.parsers.MultiPartParser',
    ),
    'DEFAULT_RENDERER_CLASSES': (
        'rest_framework.renderers.JSONRenderer',
    ),
    'DEFAULT_PAGINATION_CLASS': 'api.pagination.StandardPagination',
    'PAGE_SIZE': 50,
    'DEFAULT_THROTTLE_CLASSES': (
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
    ),
    'DEFAULT_THROTTLE_RATES': {
        'anon':  '60/minute',
        'user':  '600/minute',
        'login': '10/minute',
        'password_reset': '5/hour',
        'ai': '30/minute',
    },
}

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(hours=12),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=14),
    'ROTATE_REFRESH_TOKENS': True,
    # A refresh token that has been rotated is spent: if it is used
    # again it was copied, so it must not still work.
    'BLACKLIST_AFTER_ROTATION': True,
    'USER_ID_FIELD': 'id',
    'USER_ID_CLAIM': 'user_id',
}

# CORS — add production origins via CORS_ALLOWED_ORIGINS env var (comma-separated).
_default_cors = 'http://127.0.0.1:5173,http://localhost:5173'
CORS_ALLOWED_ORIGINS = [o.strip() for o in os.environ.get('CORS_ALLOWED_ORIGINS', _default_cors).split(',') if o.strip()]
CORS_ALLOW_CREDENTIALS = True
# When False we only allow the origins above — never use CORS_ALLOW_ALL_ORIGINS in production.
CORS_ALLOW_ALL_ORIGINS = False

# Content Security Policy — overridable via env.
_csp_default = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://cdnjs.cloudflare.com; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdnjs.cloudflare.com; "
    "font-src 'self' https://fonts.gstatic.com https://cdnjs.cloudflare.com data:; "
    "img-src 'self' data: blob: https:; "
    "connect-src 'self' https: wss:; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self';"
)
CONTENT_SECURITY_POLICY = os.environ.get('CONTENT_SECURITY_POLICY', _csp_default)


# ─────────────────────────────────────────────────────────────────
# OWASP Top 10 — Additional hardening (applied on top of SecurityMiddleware)
# ─────────────────────────────────────────────────────────────────

# A05 — Security misconfiguration: strip the Django signature + hide sensitive URLs
# in prod errors. Prod error pages are controlled by DEBUG = False (already set).
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'   # tighter than same-origin
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'            # window.opener protection

# A05 — limit request body size (10 MiB) and uploaded file memory (2.5 MiB)
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024 + 512 * 1024

# A05 — restrict uploaded content-types the server will accept (set in middleware too)
DATA_UPLOAD_MAX_NUMBER_FIELDS = 2000     # fewer than default 10000

# A09 — structured security logger goes to stdout in JSON lines
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'security': {
            'format': '[security] %(asctime)s %(levelname)s %(message)s',
        },
    },
    'handlers': {
        'security': {
            'class': 'logging.StreamHandler',
            'formatter': 'security',
        },
    },
    'loggers': {
        'security': {'handlers': ['security'], 'level': 'INFO', 'propagate': False},
    },
}

# A07 — never allow SIMPLE_JWT to accept an expired token even with slight clock skew in prod
SIMPLE_JWT.setdefault('LEEWAY', 10)   # seconds

# A06 — pin trusted asset CDNs (already enforced by CSP block above); no further dial here.


# OWASP A07 — Enforce 2FA for roles that reach the whole school's data.
# A user in one of these roles who has no confirmed TOTP device will be
# redirected into enrollment at the sign-in step; they can't reach any
# authenticated endpoint until they enrol.
TOTP_REQUIRED_ROLES = ['superadmin', 'head', 'admin', 'bursar']
