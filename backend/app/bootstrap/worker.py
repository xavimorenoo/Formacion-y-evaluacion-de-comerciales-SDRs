"""Dramatiq composition; workers run in Linux containers."""

import logging
from time import perf_counter
from uuid import UUID

import dramatiq
from dramatiq.brokers.redis import RedisBroker
from dramatiq.middleware import AsyncIO

from app.bootstrap.ai import AIProviders
from app.bootstrap.evaluation_work import work_transaction, worker_database
from app.bootstrap.logging import configure_logging
from app.bootstrap.settings import Settings
from app.evaluations.application.workflow import dispatch, run_evaluation
from app.observability.infrastructure.writer import AIRunRecorder
from app.scenarios.domain.models import utc_now
from app.shared.jobs.dispatch_pulse import DispatchPulse
from app.shared.jobs.redis_queue import DramatiqJobQueue
from app.shared.jobs.worker_probe import acknowledge_probe
from app.shared.telemetry.context import activity_scope
from app.shared.telemetry.errors import ErrorReport, LoggingErrorTracker
from app.shared.telemetry.metrics import Metrics

configure_logging()
settings = Settings()
if settings.redis_url is None:
    raise ValueError("The worker requires PEIN_REDIS_URL")
redis_url = settings.redis_url.get_secret_value()
# Dramatiq does not annotate this constructor; keep the boundary local to composition.
broker = RedisBroker(url=redis_url, namespace="pein:dramatiq")  # type: ignore[no-untyped-call]
broker.add_middleware(AsyncIO())
metrics, errors = Metrics(), LoggingErrorTracker()
dramatiq.set_broker(broker)


@dramatiq.actor(queue_name="pein-system", max_retries=2, time_limit=10_000)
async def health_probe(probe_id: str) -> None:
    await acknowledge_probe(redis_url, UUID(probe_id))


@dramatiq.actor(queue_name="pein-evaluations", max_retries=0, time_limit=120_000)
async def evaluate_call(job_id: str) -> None:
    database = worker_database(settings, metrics)
    recorder = AIRunRecorder(
        database if settings.telemetry_persistence_enabled else None,
        metrics,
        errors,
        settings.telemetry_buffer_capacity,
    )
    ai = AIProviders(settings, recorder)
    recorder.start()
    started, status, attempt, wait = perf_counter(), "error", 0, 0
    try:
        with activity_scope(job_id=UUID(job_id)) as activity:
            try:
                result = await run_evaluation(
                    lambda: work_transaction(database), ai.evaluator, UUID(job_id), utc_now
                )
                status, attempt, wait = result.status, result.attempt, result.queue_wait_ms
            except Exception:
                errors.capture(
                    ErrorReport("job", "evaluation_unavailable", activity.correlation_id)
                )
                raise RuntimeError("El trabajo de evaluación no está disponible.") from None
            finally:
                duration = (perf_counter() - started) * 1000
                metrics.increment("jobs_" + status)
                metrics.observe("evaluation_job", duration)
                logging.getLogger("pein.jobs").info(
                    "job.completed",
                    extra={
                        "job_name": "evaluation",
                        "status": status,
                        "attempt": attempt,
                        "queue_wait_ms": wait,
                        "duration_ms": round(duration, 2),
                        "query_count": activity.queries.count,
                        "db_duration_ms": round(activity.queries.milliseconds, 2),
                    },
                )
    finally:
        await recorder.close()
        await ai.close()
        await database.close()


@dramatiq.actor(queue_name="pein-system", max_retries=0, time_limit=30_000)
async def dispatch_evaluations() -> None:
    database = worker_database(settings, metrics)
    started, status, count = perf_counter(), "error", 0
    try:
        with activity_scope() as activity:
            try:
                count = await dispatch(
                    lambda: work_transaction(database),
                    DramatiqJobQueue(evaluate_call.send),
                    utc_now(),
                )
                status = "success"
            except Exception:
                errors.capture(ErrorReport("job", "dispatch_unavailable", activity.correlation_id))
                raise RuntimeError("El despachador no está disponible.") from None
            finally:
                duration = (perf_counter() - started) * 1000
                metrics.increment("dispatch_" + status)
                metrics.observe("job_dispatch", duration)
                logging.getLogger("pein.jobs").info(
                    "job.dispatch.completed",
                    extra={
                        "job_name": "dispatch",
                        "status": status,
                        "jobs_dispatched": count,
                        "duration_ms": round(duration, 2),
                    },
                )
    finally:
        await database.close()


broker.add_middleware(DispatchPulse(dispatch_evaluations.send))
