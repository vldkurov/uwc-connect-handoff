.PHONY: setup run test test-unit check index static scheduled

setup:
	uv sync --locked
	uv run python manage.py migrate --settings=config.settings.local
	uv run python manage.py bootstrap_demo --settings=config.settings.local
	uv run python manage.py add_donation_pages --settings=config.settings.local
	uv run python manage.py update_index --settings=config.settings.local

run:
	uv run python manage.py runserver 127.0.0.1:8001 --settings=config.settings.local

test:
	uv run pytest

test-unit:
	uv run pytest tests/unit

check:
	uv run python manage.py check --settings=config.settings.local
	uv run python manage.py makemigrations --check --dry-run --settings=config.settings.local
	uv run pytest

index:
	uv run python manage.py update_index --settings=config.settings.local

static:
	uv run python manage.py collectstatic --noinput --settings=config.settings.local

scheduled:
	uv run python manage.py publish_scheduled --settings=config.settings.local
