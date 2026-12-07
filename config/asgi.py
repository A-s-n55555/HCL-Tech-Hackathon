"""ASGI entry point (not used in the demo; Gunicorn runs WSGI). Owner: M1."""
import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = get_asgi_application()
