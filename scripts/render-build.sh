#!/bin/sh
set -eu
uv sync --locked --no-dev
.venv/bin/python scripts/prepare_demo_assets.py
.venv/bin/python manage.py collectstatic --noinput --settings=config.settings.render_demo
