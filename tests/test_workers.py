import time

from conftest import wait_until
from PySide6.QtCore import QThread, QTimer

from farlands.services.workers import Worker, running_count, submit


def test_result_progress_and_gui_thread(qapp):
    seen = {}

    def job(progress):
        seen["worker_thread"] = QThread.currentThread()
        progress("halfway")
        return 42

    w = Worker(job)
    w.signals.progress.connect(lambda t: seen.setdefault("progress", (t, QThread.currentThread())))
    w.signals.finished.connect(lambda r: seen.setdefault("result", (r, QThread.currentThread())))
    submit(w)
    assert wait_until(lambda: "result" in seen)
    assert seen["result"][0] == 42
    assert seen["progress"][0] == "halfway"
    assert seen["result"][1] is qapp.thread() and seen["progress"][1] is qapp.thread()
    assert seen["worker_thread"] is not qapp.thread()
    assert wait_until(lambda: running_count() == 0)


def test_failure_reported(qapp):
    errors = []
    w = Worker(lambda p: 1 / 0)
    w.signals.failed.connect(errors.append)
    submit(w)
    assert wait_until(lambda: errors)
    assert isinstance(errors[0], ZeroDivisionError)


def test_gui_stays_responsive_during_slow_work(qapp):
    """A 1 s background job must not stall the event loop."""
    ticks = []
    timer = QTimer()
    timer.timeout.connect(lambda: ticks.append(time.monotonic()))
    timer.start(20)
    done = []
    w = Worker(lambda p: time.sleep(1.0))
    w.signals.finished.connect(done.append)
    submit(w)
    assert wait_until(lambda: done, timeout=5)
    timer.stop()
    gaps = [b - a for a, b in zip(ticks, ticks[1:])]
    assert len(ticks) > 20
    assert max(gaps) < 0.25
