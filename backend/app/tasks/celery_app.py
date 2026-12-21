"""Celery worker for background processing (resume parsing today).

Run: celery -A app.tasks.celery_app worker --loglevel=info
The API processes resumes synchronously when no broker is reachable, using
the exact same service function, so behaviour is identical either way.
"""

import logging

from celery import Celery

from app.core.config import get_settings

logger = logging.getLogger("skillbridge.tasks")
settings = get_settings()
celery_app = Celery(
    "skillbridge",
    broker=settings.celery_broker_url or settings.redis_url,
    backend=settings.redis_url,
)
celery_app.conf.update(
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=False,
    task_publish_retry=False,
)


@celery_app.task(bind=True, max_retries=2, default_retry_delay=10)
def process_resume_task(self, resume_id: str) -> str:
    from app.api.v1.resumes import process_resume_by_id
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        return process_resume_by_id(db, resume_id)
    except Exception as exc:  # retry transient failures, then surface status
        logger.exception("resume processing failed for %s", resume_id)
        raise self.retry(exc=exc) from exc
    finally:
        db.close()
