from celery import Celery

from voice_safety.core.config import get_settings


def create_celery() -> Celery:
    settings = get_settings()
    app = Celery(
        "voice_safety",
        broker=settings.celery_broker_url,
        backend=settings.celery_result_backend,
        include=["voice_safety.workers.tasks"],
    )
    app.conf.update(
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1,
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        task_track_started=True,
        task_default_retry_delay=5,
        broker_connection_retry_on_startup=True,
        broker_transport_options={"socket_connect_timeout": 3, "socket_timeout": 5},
        task_publish_retry=True,
        task_publish_retry_policy={"max_retries": 2, "interval_start": 0.1, "interval_step": 0.2},
    )
    return app


celery_app = create_celery()
