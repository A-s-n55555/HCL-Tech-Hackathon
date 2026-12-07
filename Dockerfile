# syntax=docker/dockerfile:1
# ProcureHub web image (Django + Gunicorn). Owner: M1. Same image for dev and production.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
# Unprivileged runtime user
RUN groupadd --system app && useradd --system --gid app --home-dir /app app
# Dependencies first, so code edits do not invalidate this layer
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
# Static files are baked into the image (served by WhiteNoise)
RUN DJANGO_SECRET_KEY=build-only-not-secret DJANGO_DEBUG=0 \
    DATABASE_URL=sqlite:////tmp/build.sqlite3 \
    python manage.py collectstatic --noinput \
 && mkdir -p /app/media \
 && chown -R app:app /app
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD python -c "import sys,urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz/', timeout=4).status == 200 else 1)"
ENTRYPOINT ["sh", "docker/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "-c", "docker/gunicorn.conf.py"]
