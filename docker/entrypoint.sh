#!/bin/sh
# Runs before the web process in every environment. Owner: M1.
set -e
if [ "${DJANGO_MIGRATE_ON_START:-1}" = "1" ]; then
   python manage.py migrate --noinput
fi
exec "$@"
