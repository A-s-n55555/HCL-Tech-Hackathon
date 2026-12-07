"""
ProcureHub settings. Owner: M1.

Everything environment-specific comes from environment variables (or a local .env file).
Business numbers live in the PROCUREHUB dict and AI settings in the AI dict, so other apps
read settings.PROCUREHUB["GST_RATE"] instead of hard-coding values.
"""
import sys
import warnings
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    DJANGO_ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    DJANGO_CSRF_TRUSTED_ORIGINS=(list, ["http://localhost:8000"]),
)
_env_file = BASE_DIR / ".env"
if _env_file.exists():
    environ.Env.read_env(str(_env_file))

SECRET_KEY = env("DJANGO_SECRET_KEY", default="dev-only-insecure-key-change-me")
DEBUG = env("DJANGO_DEBUG")
ALLOWED_HOSTS = env("DJANGO_ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS = env("DJANGO_CSRF_TRUSTED_ORIGINS")

# Every app is registered from Phase 0 so nobody needs to edit this list later.
LOCAL_APPS = [
    "apps.core",
    "apps.accounts",
    "apps.catalog",
    "apps.ai_core",
    "apps.assistant",
    "apps.procurement",
    "apps.orders",
    "apps.invoices",
    "apps.knowledge",
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "whitenoise.runserver_nostatic",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    *LOCAL_APPS,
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
                "apps.core.context_processors.procurehub",
            ],
            "builtins": ["apps.core.templatetags.inr", "apps.core.templatetags.nav"],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Database: PostgreSQL in Docker; SQLite for the no-Docker fallback.
DATABASES = {"default": env.db("DATABASE_URL", default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}")}
DATABASES["default"]["ATOMIC_REQUESTS"] = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Identity (PH-A3, PH-A4)
AUTH_USER_MODEL = "core.User"
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "accounts:home"
LOGOUT_REDIRECT_URL = "accounts:login"
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "apps.core.validators.StrongPasswordValidator"},
]
SESSION_COOKIE_AGE = 8 * 60 * 60  # 8 hours
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = False  # static/js/api.js reads the csrftoken cookie

SECURE_CONTENT_TYPE_NOSNIFF = True
# HTTPS-only cookies in production (Caddy terminates TLS). Set DJANGO_SECURE_COOKIES=0 only for the
# plain-HTTP fallback (SITE_ADDRESS=:80) or a local run with DEBUG off.
if env.bool("DJANGO_SECURE_COOKIES", default=not DEBUG):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

LANGUAGE_CODE = "en-in"
TIME_ZONE = env("TIME_ZONE", default="Asia/Kolkata")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    # Hashed + compressed files once collectstatic has run (the Docker image build does it);
    # plain storage for development, tests and the no-Docker fallback.
    "staticfiles": {
        "BACKEND": (
            "whitenoise.storage.CompressedManifestStaticFilesStorage"
            if (STATIC_ROOT / "staticfiles.json").exists() or "collectstatic" in sys.argv
            else "django.contrib.staticfiles.storage.StaticFilesStorage"
        )
    },
}
# staticfiles/ only exists after collectstatic (image build); its absence is fine in development.
warnings.filterwarnings("ignore", message="No directory at")

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# ---------- Business configuration (invented values for the exercise) ----------
PROCUREHUB = {
    "DEMO_DATE": env("PROCUREHUB_DEMO_DATE", default=""),
    "GST_RATE": env("GST_RATE", default="0.18"),
    "PRICE_TOLERANCE_PCT": env("PRICE_TOLERANCE_PCT", default="1.0"),
    "LOW_STOCK_THRESHOLD": env.int("LOW_STOCK_THRESHOLD", default=20),
    "KNOWLEDGE_BASE_DIR": env("KNOWLEDGE_BASE_DIR", default=str(BASE_DIR / "knowledge_base")),
}

# ---------- AI configuration (shared by ai_core, assistant and knowledge) ----------
AI = {
    "PROVIDER": env("LLM_PROVIDER", default="fake"),
    "OLLAMA_BASE_URL": env("OLLAMA_BASE_URL", default="http://localhost:11434"),
    "CHAT_MODEL": env("OLLAMA_CHAT_MODEL", default="qwen2.5-coder:7b"),
    "EMBED_MODEL": env("OLLAMA_EMBED_MODEL", default="nomic-embed-text"),
    "TIMEOUT_SECONDS": env.float("LLM_TIMEOUT_SECONDS", default=25.0),
    "RAG_TOP_K": env.int("RAG_TOP_K", default=5),
    "RAG_HIGH_THRESHOLD": env.float("RAG_HIGH_THRESHOLD", default=0.80),
    "RAG_MIN_THRESHOLD": env.float("RAG_MIN_THRESHOLD", default=0.65),
    "RAG_BM25_MIN_COVERAGE": env.float("RAG_BM25_MIN_COVERAGE", default=0.5),
    "RAG_CHUNK_SIZE": env.int("RAG_CHUNK_SIZE", default=900),
    "RAG_CHUNK_OVERLAP": env.int("RAG_CHUNK_OVERLAP", default=120),
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
}
