"""Base settings shared by every environment.

All secrets come from environment variables. Nothing secret is hardcoded here.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env", overwrite=False)

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS: list[str] = env.list("DJANGO_ALLOWED_HOSTS", default=[])

INSTALLED_APPS = [
    "daphne",  # ASGI runserver (WebSockets for chat). Must come before staticfiles.
    # django.contrib.admin is deliberately NOT installed: it bypasses role rules.
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "rest_framework",
    "django_otp",
    "django_otp.plugins.otp_totp",
    "django_otp.plugins.otp_static",
    "axes",
    "core",
    "apps.audit",
    "apps.catalog",
    "apps.accounts",
    "apps.doctors",
    "apps.scheduling",
    "apps.clients",
    "apps.bookings",
    "apps.payments",
    "channels",
    "apps.clinical",
    "apps.consultations",
    "apps.calendar_sync",
    "apps.reviews",
    "apps.privacy",
    "apps.payouts",
    "apps.notifications",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "axes.middleware.AxesMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": ["django.template.context_processors.request"]},
    }
]

DATABASES = {"default": env.db("DATABASE_URL")}
DATABASES["default"]["ATOMIC_REQUESTS"] = True

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts.User"

AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "apps.accounts.backends.IdentifierBackend",
]

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Sessions and cookies -------------------------------------------------
SESSION_COOKIE_AGE = int(timedelta(hours=8).total_seconds())
# Password reset links work once, for an hour (Django's default is 3 days).
PASSWORD_RESET_TIMEOUT = int(timedelta(hours=1).total_seconds())
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = env.bool("COOKIE_SECURE", default=True)
CSRF_COOKIE_SECURE = env.bool("COOKIE_SECURE", default=True)
CSRF_TRUSTED_ORIGINS: list[str] = env.list("CSRF_TRUSTED_ORIGINS", default=[])

# --- Login rate limiting (django-axes) ------------------------------------
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = timedelta(minutes=30)
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
# Our login passes the identifier as "username"; without this axes looks for
# the model's USERNAME_FIELD (email_bidx) and never matches the lockout.
AXES_USERNAME_FORM_FIELD = "username"
# Store a blind index, never the raw email/phone, in lockout records.
AXES_USERNAME_CALLABLE = "apps.accounts.backends.axes_username"
AXES_RESET_ON_SUCCESS = True
AXES_VERBOSE = False
AXES_ENABLE_ACCESS_FAILURE_LOG = False

# --- REST framework -------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["core.permissions.IsVerified"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.MultiPartParser",
    ],
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        "login": "10/min",
        "mfa": "5/min",
        "register": "10/hour",
        "directory": "120/min",  # public doctor directory, per IP or user
        "password_reset": "5/hour",  # forgot, reset and change password
        "email_verify": "10/hour",
    },
    "EXCEPTION_HANDLER": "core.exceptions.safe_exception_handler",
    "UNAUTHENTICATED_USER": None,
}

# --- Encryption keys (base64-encoded 32-byte keys, versioned) --------------
# PII keyring: contact/identity data. Format "v1:<b64>,v2:<b64>"; last entry encrypts.
MINDCARE_PII_KEYS = env("MINDCARE_PII_KEYS")
# Separate keyring for uploaded credential documents.
MINDCARE_DOCUMENT_KEYS = env("MINDCARE_DOCUMENT_KEYS")
# HMAC key for blind indexes (email/phone lookup). Rotating it needs a re-index.
MINDCARE_BLIND_INDEX_KEY = env("MINDCARE_BLIND_INDEX_KEY")
# Clinical master key (KEK). Wraps one data key per doctor–client pair; that data key
# encrypts notes and chat. Separate from the PII keyring. In production it comes from
# KMS, and no admin tooling can reach it. Admins are refused by clinical.services
# before anything is decrypted.
MINDCARE_CLINICAL_KEYS = env("MINDCARE_CLINICAL_KEYS")

# --- Uploads --------------------------------------------------------------
PRIVATE_MEDIA_ROOT = Path(env("PRIVATE_MEDIA_ROOT", default=str(BASE_DIR / "media" / "private")))
DOCUMENT_MAX_BYTES = 10 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = DOCUMENT_MAX_BYTES + 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = DOCUMENT_MAX_BYTES + 1024 * 1024

# --- Public registers used by admins during manual verification -----------
# Verify these URLs before launch.
REGISTER_LOOKUP_URLS = {
    "rci": env("REGISTER_URL_RCI", default="https://rehabcouncil.nic.in/"),
    "nmc": env(
        "REGISTER_URL_NMC",
        default="https://www.nmc.org.in/information-desk/indian-medical-register/",
    ),
    "state_council": env(
        "REGISTER_URL_STATE",
        default="https://www.nmc.org.in/information-desk/indian-medical-register/",
    ),
}

LANGUAGE_CODE = "en-in"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = False
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"

# --- Logging: every handler passes through the PII/PHI redaction filter ----
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"redact": {"()": "core.logging.RedactSensitiveFilter"}},
    "handlers": {
        "console": {"class": "logging.StreamHandler", "filters": ["redact"]},
    },
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
    "loggers": {
        # Request bodies and SQL params can carry PII. Keep these quiet.
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
        "django.db.backends": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "axes": {"handlers": ["console"], "level": "WARNING", "propagate": False},
    },
}

# --- Bookings and payments -------------------------------------------------
# Razorpay keys come from the environment only. Use rzp_test_ keys outside production.
RAZORPAY_KEY_ID = env("RAZORPAY_KEY_ID", default="")
RAZORPAY_KEY_SECRET = env("RAZORPAY_KEY_SECRET", default="")
RAZORPAY_WEBHOOK_SECRET = env("RAZORPAY_WEBHOOK_SECRET", default="")
RAZORPAY_API_BASE = "https://api.razorpay.com/v1"
BOOKING_HOLD_MINUTES = 10  # how long a slot is held while the client pays
MAX_UNPAID_HOLDS = 2  # per client, so nobody can sit on many slots at once
AUTO_COMPLETE_AFTER_HOURS = 24  # decision 2026-11-28

# --- Sessions: video, chat ----------------------------------------------------------
ASGI_APPLICATION = "config.asgi.application"
_REDIS_URL = env("REDIS_URL", default="")
CHANNEL_LAYERS = {
    "default": (
        {"BACKEND": "channels_redis.core.RedisChannelLayer", "CONFIG": {"hosts": [_REDIS_URL]}}
        if _REDIS_URL
        # In-memory works for a single process only (tests, local dev). Production sets
        # REDIS_URL; prod.py refuses to start without it.
        else {"BACKEND": "channels.layers.InMemoryChannelLayer"}
    )
}
# 100ms (decision 2026-11-28). Rooms are created in the India region.
HMS_ACCESS_KEY = env("HMS_ACCESS_KEY", default="")
HMS_APP_SECRET = env("HMS_APP_SECRET", default="")
HMS_TEMPLATE_ID = env("HMS_TEMPLATE_ID", default="")
HMS_API_BASE = "https://api.100ms.live/v2"
HMS_REGION = "in"
SESSION_OPENS_BEFORE_MINUTES = 10
SESSION_CLOSES_AFTER_MINUTES = 10
CLINICAL_NOTE_MAX_CHARS = 20000
# Prescriptions can be written from the session's start until this long after its end.
PRESCRIPTION_WINDOW_HOURS = 72
CHAT_MESSAGE_MAX_CHARS = 4000

from celery.schedules import crontab  # noqa: E402

# --- Scheduler (Celery) ------------------------------------------------------------
CELERY_BROKER_URL = _REDIS_URL or "memory://"
CELERY_RESULT_BACKEND = None
CELERY_TASK_ALWAYS_EAGER = env.bool("CELERY_TASK_ALWAYS_EAGER", default=False)
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_TASK_IGNORE_RESULT = True
CELERY_TIMEZONE = "UTC"
CELERY_BEAT_SCHEDULE = {
    "expire-booking-holds": {"task": "apps.bookings.tasks.expire_holds", "schedule": 5 * 60},
    "complete-sessions": {"task": "apps.bookings.tasks.complete_sessions", "schedule": 10 * 60},
    "retry-settlements": {"task": "apps.bookings.tasks.retry_settlements", "schedule": 15 * 60},
    "retry-calendar": {"task": "apps.calendar_sync.tasks.retry_unsynced", "schedule": 15 * 60},
    "purge-clinical": {
        "task": "apps.privacy.tasks.purge_expired_clinical_records",
        "schedule": 24 * 60 * 60,
    },
    "purge-exports": {"task": "apps.privacy.tasks.purge_expired_exports", "schedule": 60 * 60},
    # Monday 03:00 India time (Sunday 21:30 UTC): statements for the week just ended.
    "weekly-statements": {
        "task": "apps.payouts.tasks.build_weekly_statements",
        "schedule": crontab(minute=30, hour=21, day_of_week=0),
    },
    "queue-reminders": {"task": "apps.notifications.tasks.queue_reminders", "schedule": 5 * 60},
    "retry-notifications": {
        "task": "apps.notifications.tasks.retry_notifications",
        "schedule": 10 * 60,
    },
}

# --- Email and SMS (decisions of 2026-11-28) --------------------------------------------
# Links in messages point here, e.g. https://app.example.in
SITE_URL = env("SITE_URL", default="http://127.0.0.1:3000")
# Email: plain SMTP, so the provider is a setting. Gmail/Workspace: smtp.gmail.com, 587,
# TLS, with an app password. ZeptoMail or Amazon SES (Mumbai) work the same way.
NOTIFY_EMAIL_ENABLED = env.bool("NOTIFY_EMAIL_ENABLED", default=False)
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = env("EMAIL_HOST", default="")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
EMAIL_TIMEOUT = 15
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="MindCare <no-reply@localhost>")
# SMS: MSG91, off until the sender ID and templates are approved on TRAI DLT. Each kind
# needs its own approved template; a kind without one is not sent by SMS.
NOTIFY_SMS_ENABLED = env.bool("NOTIFY_SMS_ENABLED", default=False)
MSG91_AUTH_KEY = env("MSG91_AUTH_KEY", default="")
MSG91_TEMPLATES = {
    kind: env(f"MSG91_TEMPLATE_{kind.upper()}", default="")
    for kind in (
        "booking_confirmed",
        "reminder_24h",
        "reminder_1h",
        "cancelled_by_client",
        "cancelled_by_doctor",
        "language_match",
    )
}

# --- Google Calendar (doctor's own calendar only) ------------------------------------
GOOGLE_OAUTH_CLIENT_ID = env("GOOGLE_OAUTH_CLIENT_ID", default="")
GOOGLE_OAUTH_CLIENT_SECRET = env("GOOGLE_OAUTH_CLIENT_SECRET", default="")
# e.g. https://app.example.in/api/v1/doctor/calendar/callback/ (must match Google's console)
GOOGLE_OAUTH_REDIRECT_URI = env("GOOGLE_OAUTH_REDIRECT_URI", default="")

# Test servers only: allows `manage.py create_demo_accounts`.
MINDCARE_ALLOW_DEMO_ACCOUNTS = env.bool("MINDCARE_ALLOW_DEMO_ACCOUNTS", default=False)
# Demo sites only: bookings are "paid" through a stand-in for Razorpay, so the whole flow
# can be shown without money moving. Refused with live Razorpay keys (prod.py).
MINDCARE_DEMO_PAYMENTS = env.bool("MINDCARE_DEMO_PAYMENTS", default=False)

# --- DPDP (decisions of 2026-11-28; periods to be confirmed by a lawyer) --------------
DATA_EXPORT_DAYS = 7  # how long a "copy of my data" download stays available
CLINICAL_RETENTION_DAYS = 3 * 365  # notes and chat of an erased account, then shredded
