"""Background work on QThreadPool. The GUI thread never runs slow operations.

    worker = Worker(lambda progress: do_slow_thing(on_step=progress))
    worker.signals.progress.connect(...)
    worker.signals.finished.connect(...)   # result
    worker.signals.failed.connect(...)     # exception
    submit(worker)

Signals are created on the GUI thread, so their slots run there (queued).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

log = logging.getLogger(__name__)

_running: set[Worker] = set()  # keep Python references alive until done


class WorkerSignals(QObject):
    progress = Signal(str)
    finished = Signal(object)
    failed = Signal(object)


class Worker(QRunnable):
    def __init__(self, fn: Callable[[Callable[[str], None]], Any], name: str = "task") -> None:
        super().__init__()
        self.setAutoDelete(False)
        self.fn = fn
        self.name = name
        self.signals = WorkerSignals()

    def run(self) -> None:
        try:
            result = self.fn(self.signals.progress.emit)
        except BaseException as exc:  # report everything; the GUI decides
            log.debug("Background task %s failed", self.name, exc_info=True)
            self._emit(self.signals.failed, exc)
        else:
            self._emit(self.signals.finished, result)
        finally:
            _running.discard(self)

    def _emit(self, signal, value: Any) -> None:
        try:
            signal.emit(value)
        except RuntimeError:  # the receiving window was closed meanwhile: nobody to tell
            log.debug("Background task %s finished after its receiver was deleted", self.name)


def submit(worker: Worker, pool: QThreadPool | None = None) -> Worker:
    _running.add(worker)
    (pool or QThreadPool.globalInstance()).start(worker)
    return worker


def running_count() -> int:
    return len(_running)
