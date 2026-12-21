import os

os.environ.setdefault("DJANGO_SECRET_KEY", "dev-insecure-secret-key-change-me")

from .base import *  # noqa: F403

DEBUG = True
ALLOWED_HOSTS = ["*"]
STORAGES["staticfiles"] = {  # noqa: F405
    "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
}

PUBLISH_OFFLINE_CONTENT = True
