import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = get_wsgi_application()

from django.conf import settings  # noqa: E402

if settings.RUN_SCHEDULER:
    from apps.core import scheduler  # noqa: E402

    scheduler.start()
