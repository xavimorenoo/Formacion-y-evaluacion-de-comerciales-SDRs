"""Wake the durable SQL dispatcher periodically and after worker restarts."""

import logging
from collections.abc import Callable
from threading import Event, Thread
from typing import Any

from dramatiq.middleware import Middleware


class DispatchPulse(Middleware):
    def __init__(self, send: Callable[[], object]) -> None:
        self._send = send
        self._stopped = Event()
        self._thread: Thread | None = None

    def after_worker_boot(self, broker: Any, worker: Any) -> None:
        self._thread = Thread(target=self._pulse, name="pein-evaluation-dispatch", daemon=True)
        self._thread.start()

    def before_worker_shutdown(self, broker: Any, worker: Any) -> None:
        self._stopped.set()
        if self._thread is not None:
            self._thread.join(timeout=3)

    def _pulse(self) -> None:
        while not self._stopped.is_set():
            try:
                self._send()
            except Exception:
                logging.getLogger("pein.jobs").warning("jobs.dispatch_transport_unavailable")
            self._stopped.wait(5)
