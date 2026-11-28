"""Gunicorn settings for the Render web service."""

import os

bind = f"0.0.0.0:{int(os.environ.get('PORT', '8000'))}"
workers = 1
timeout = 60


def post_worker_init(worker):
    """Start the existing email scheduler once in the single web worker."""
    if os.environ.get("API_MODE", "proxy").lower() == "proxy":
        return
    import app as api

    if api.SCHEDULER_AVAILABLE and api.config.SMTP_ENABLED and not api.scheduler.running:
        api.scheduler.start()
        worker.log.info("Expiration email scheduler started")
