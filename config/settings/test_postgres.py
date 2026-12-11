"""Explicit PostgreSQL test database; never falls back to a deployment DATABASE_URL."""

from .test import *  # noqa: F403

DATABASES = {"default": env.db("TEST_DATABASE_URL")}  # noqa: F405
