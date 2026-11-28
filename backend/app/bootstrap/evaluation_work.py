"""Dedicated unprivileged worker transactions and explicit composition."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from app.bootstrap.settings import Settings
from app.evaluations.application.workflow import EvaluationWorkSession
from app.evaluations.infrastructure.repository import SqlEvaluationJobs
from app.scenarios.infrastructure.repository import SqlScenarios
from app.shared.persistence.database import Database
from app.shared.telemetry.metrics import Metrics
from app.simulations.infrastructure.repository import SqlSimulations


def worker_database(settings: Settings, metrics: Metrics | None = None) -> Database:
    if settings.worker_database_url is None:
        raise ValueError("The evaluator requires PEIN_WORKER_DATABASE_URL")
    return Database(settings.worker_database_url.get_secret_value(), metrics)


@asynccontextmanager
async def work_transaction(database: Database) -> AsyncIterator[EvaluationWorkSession]:
    async with database.sessions() as session, session.begin():
        yield EvaluationWorkSession(
            SqlEvaluationJobs(session), SqlSimulations(session), SqlScenarios(session)
        )
