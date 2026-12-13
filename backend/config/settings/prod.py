from .base import *  # noqa: F403
from .base import _REDIS_URL  # "import *" skips names starting with "_"

DEBUG = False
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True

# Chat needs a shared channel layer across processes.
if not _REDIS_URL:
    from django.core.exceptions import ImproperlyConfigured

    raise ImproperlyConfigured("REDIS_URL is required in production (chat channel layer).")

# Demo payments must never sit next to real money.
if MINDCARE_DEMO_PAYMENTS and RAZORPAY_KEY_ID.startswith("rzp_live"):  # noqa: F405
    from django.core.exceptions import ImproperlyConfigured

    raise ImproperlyConfigured("MINDCARE_DEMO_PAYMENTS can't be used with live Razorpay keys.")
