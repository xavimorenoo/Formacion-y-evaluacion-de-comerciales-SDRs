"""A timeout and a safe failure result around an injected dependency check."""

import asyncio
import logging

from app.shared.health.readiness import DependencyStatus, ReadinessProbe


class BoundedProbe:
    def __init__(self, name: str, probe: ReadinessProbe | None, timeout: float) -> None:
        self._name = name
        self._probe = probe
        self._timeout = timeout

    async def check(self) -> DependencyStatus:
        if self._probe is None:
            return DependencyStatus(self._name, False)
        try:
            async with asyncio.timeout(self._timeout):
                status = await self._probe.check()
                return DependencyStatus(self._name, status.ready)
        except Exception:
            # Exceptions can contain connection URLs. Log only our fixed dependency name.
            logging.getLogger("pein.readiness").warning("dependency.unavailable.%s", self._name)
            return DependencyStatus(self._name, False)
