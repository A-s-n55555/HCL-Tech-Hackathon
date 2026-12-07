"""
ProcureHub settings.

STAND-IN written by M2 so the M2 apps can run and be tested before M1's Phase 0 skeleton exists.
Owner of the real file: M1. On merge, M1's version wins: take theirs and delete this note.
Only the keys M2's apps read are defined: INSTALLED_APPS, AUTH_USER_MODEL, PROCUREHUB and AI.
"""
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent
env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env", overwrite=False)

SECRET_KEY = env("DJANGO_SECRET_KEY", default="dev-only-not-secret")
DEBUG = env.bool("DJANGO_DEBUG", default=True)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1", "testserver"])
CSRF_TRUSTED_ORIGINS = env.list("DJANGO_CSRF_TRUSTED_ORIGINS", default=["http://localhost:8000"])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "apps.core",
    "apps.procurement",
    "apps.catalog",
    "apps.ai_core",
    "apps.assistant",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]
WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {"default": env.db("DATABASE_URL", default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}")}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "core.User"
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/catalogue/"
SESSION_COOKIE_AGE = 8 * 60 * 60
SESSION_EXPIRE_AT_BROWSER_CLOSE = True

LANGUAGE_CODE = "en-in"
TIME_ZONE = env("TIME_ZONE", default="Asia/Kolkata")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

PROCUREHUB = {
    "GST_RATE": env("GST_RATE", default="0.18"),
    "DEMO_DATE": env("PROCUREHUB_DEMO_DATE", default="2026-11-25"),
    "LOW_STOCK_THRESHOLD": env.int("LOW_STOCK_THRESHOLD", default=20),
    "PRICE_TOLERANCE_PCT": env("PRICE_TOLERANCE_PCT", default="1.0"),
}

AI = {
    "PROVIDER": env("LLM_PROVIDER", default="fake"),
    "OLLAMA_BASE_URL": env("OLLAMA_BASE_URL", default="http://localhost:11434"),
    "CHAT_MODEL": env("OLLAMA_CHAT_MODEL", default="qwen2.5-coder:7b"),
    "EMBED_MODEL": env("OLLAMA_EMBED_MODEL", default="nomic-embed-text"),
    "TIMEOUT_SECONDS": env.float("LLM_TIMEOUT_SECONDS", default=25.0),
    "REASON_BUDGET_SECONDS": env.float("AI_A_REASON_BUDGET_SECONDS", default=6.0),
    "RAG_TOP_K": env.int("RAG_TOP_K", default=5),
    "RAG_HIGH_THRESHOLD": env.float("RAG_HIGH_THRESHOLD", default=0.80),
    "RAG_MIN_THRESHOLD": env.float("RAG_MIN_THRESHOLD", default=0.65),
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"mask_pii": {"()": "apps.ai_core.masking.MaskPIIFilter"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "filters": ["mask_pii"]}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
}
