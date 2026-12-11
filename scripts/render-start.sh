#!/bin/sh
set -eu
export DJANGO_SETTINGS_MODULE=config.settings.render_demo
.venv/bin/python manage.py migrate --noinput
.venv/bin/python manage.py bootstrap_render_demo
exec .venv/bin/gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:-10000}" --workers 1 --threads 2 --timeout 120 --access-logfile -
