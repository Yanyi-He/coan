"""Gunicorn settings for production. Sized for the 2-vCPU, 4 GB VPS (docs/OPERATIONS.md, capacity)."""

import os
import shutil
from pathlib import Path

bind = "0.0.0.0:8000"
worker_class = "gthread"  # threads, so the assistant's SSE streams don't hold a whole process
workers = int(os.environ.get("GUNICORN_WORKERS", "3"))
threads = int(os.environ.get("GUNICORN_THREADS", "8"))
timeout = int(os.environ.get("GUNICORN_TIMEOUT", "60"))
graceful_timeout = 30
keepalive = 5
# Recycle workers now and then so slow memory growth (caches, fragmentation) can't build up.
max_requests = 2000
max_requests_jitter = 200
# Worker heartbeat files on tmpfs: the container's root filesystem is read-only.
worker_tmp_dir = "/dev/shm"
# Requests are logged by apps.core.metrics.MetricsMiddleware as JSON, with the request id.
accesslog = None
errorlog = "-"
# Load Django and every URL module once in the master (config/wsgi.py), then fork: workers start ready
# instead of importing everything on their first request, which took 6 to 16 seconds each on two busy
# CPUs and failed the health check during a release. Memory at idle is unchanged (327 MiB vs 321 MiB).
preload_app = True

# Each worker writes its metrics to files here; stale files from a previous run would be summed in.
# Prepared when this file is read, which is before the preloaded app creates any metric.
_metrics_dir = os.environ.get("PROMETHEUS_MULTIPROC_DIR", "")
if _metrics_dir:
    shutil.rmtree(_metrics_dir, ignore_errors=True)
    Path(_metrics_dir).mkdir(parents=True, exist_ok=True)


def child_exit(server, worker):
    if _metrics_dir:
        from prometheus_client import multiprocess

        multiprocess.mark_process_dead(worker.pid)
