"""Concrete probe for the application lifespan, not database availability."""

from app.shared.health.readiness import DependencyStatus


class ApplicationProbe:
    def __init__(self) -> None:
        self._started = False

    def start(self) -> None:
        self._started = True

    def stop(self) -> None:
        self._started = False

    async def check(self) -> DependencyStatus:
        return DependencyStatus(name="application", ready=self._started)
