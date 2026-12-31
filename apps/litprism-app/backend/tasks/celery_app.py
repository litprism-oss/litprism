from celery import Celery
from celery.signals import worker_process_init
from config import settings

celery_app = Celery(
    "litprism",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "tasks.screening",
        "tasks.enrichment",
        "tasks.fulltext",
        "tasks.watchdog",
        "tasks.benchmark",
        "tasks.notifications",
        "tasks.batch",
        "tasks.quota",
    ],
)
celery_app.conf.task_serializer = "json"
celery_app.conf.result_serializer = "json"
celery_app.conf.accept_content = ["json"]
celery_app.conf.beat_schedule = {
    "watchdog-every-3-minutes": {
        "task": "tasks.watchdog.watchdog",
        "schedule": 180.0,
    },
    "poll-batches-every-5-minutes": {
        "task": "tasks.batch.poll_batches",
        "schedule": 300.0,
    },
    "resume-paused-every-5-minutes": {
        "task": "tasks.quota.resume_paused",
        "schedule": 300.0,
    },
}


@worker_process_init.connect
def _count_llm_calls(**_kwargs) -> None:
    from services.quota import install_call_counter

    install_call_counter()


@worker_process_init.connect
def _pace_llm_calls(**_kwargs) -> None:
    from services.rate_limit import install_rate_limiter

    install_rate_limiter()
