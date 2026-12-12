import os

# One worker keeps memory low on small plans and means exactly one scheduler thread; threads handle concurrency.
bind = f"0.0.0.0:{os.environ.get('PORT', '10000')}"
workers = int(os.environ.get("WEB_CONCURRENCY", "1"))
threads = int(os.environ.get("GUNICORN_THREADS", "4"))
timeout = 90
accesslog = "-"
errorlog = "-"
