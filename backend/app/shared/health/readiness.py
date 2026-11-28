"""Framework-free readiness contract and use case."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class DependencyStatus:
    name: str
    ready: bool


@dataclass(frozen=True, slots=True)
class ReadinessReport:
    checks: tuple[DependencyStatus, ...]

    @property
    def is_ready(self) -> bool:
        return bool(self.checks) and all(check.ready for check in self.checks)


class ReadinessProbe(Protocol):
    async def check(self) -> DependencyStatus:
        """Report readiness without exposing infrastructure credentials."""
        ...


class CheckReadiness:
    def __init__(self, probes: Sequence[ReadinessProbe]) -> None:
        self._probes = tuple(probes)

    async def execute(self) -> ReadinessReport:
        checks = await asyncio.gather(*(probe.check() for probe in self._probes))
        return ReadinessReport(tuple(checks))
