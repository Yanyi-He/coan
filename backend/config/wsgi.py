import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")

application = get_wsgi_application()

# Import every URL module and view now rather than on the first request. Under gunicorn's preload_app
# (config/gunicorn.conf.py) this runs once in the master, and the workers are forked ready.
from django.db import connections  # noqa: E402
from django.urls import get_resolver  # noqa: E402

get_resolver().url_patterns  # noqa: B018
connections.close_all()  # nothing opened before the fork may be shared by the workers
