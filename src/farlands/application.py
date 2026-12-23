"""Application start-up.

Order: settings (one small local file) → window → show() → event loop. Everything
slow (keyring, network, discovery) is started from the event loop, off the GUI thread.
"""

from __future__ import annotations

import logging
import sys
import time

from PySide6.QtCore import QThreadPool, QTimer
from PySide6.QtWidgets import QApplication

from farlands import APP_ID, APP_NAME, __version__, config
from farlands.services.single_instance import SingleInstance
from farlands.ui.main_window import MainWindow
from farlands.utils import paths
from farlands.utils.logging import setup_logging
from farlands.utils.system import WINDOWS

log = logging.getLogger(__name__)


def run(argv: list[str], t0: float, measure_startup: bool = False) -> int:
    settings = config.load()
    if WINDOWS:  # otherwise the taskbar groups the window by program file, not by app
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    app = QApplication.instance() or QApplication([sys.argv[0], *argv])
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setDesktopFileName(APP_ID)

    app.setQuitOnLastWindowClosed(False)  # the window may be in the tray; it says when it closed

    instance = SingleInstance()
    if not measure_startup and instance.hand_over():
        return 0
    window = MainWindow(settings)
    window.closed.connect(app.quit)
    window.show()
    if not measure_startup:
        instance.show_requested.connect(window.bring_to_front)
        instance.listen()
    shown_ms = (time.perf_counter() - t0) * 1000

    def after_first_loop() -> None:
        loop_ms = (time.perf_counter() - t0) * 1000
        log.info("Window shown after %.0f ms; event loop running after %.0f ms", shown_ms, loop_ms)
        if measure_startup:
            print(f"startup: shown={shown_ms:.0f}ms event_loop={loop_ms:.0f}ms", flush=True)
        # Logging to a file is local but not needed before the window exists.
        setup_logging(paths.log_dir() / "launcher.log", console=False)
        window.start_background_jobs()

    QTimer.singleShot(0, after_first_loop)
    if measure_startup:
        def report_and_quit() -> None:
            report = (
                f"after 3s: account={window.account.state.value} "
                f"status={window.status_label.text()!r}"
            )
            window.quit()  # first, so a failing print cannot keep the app alive
            try:
                print(report, flush=True)
            except OSError:
                pass

        QTimer.singleShot(3000, report_and_quit)

    code = app.exec()
    instance.close()
    window.account.shutdown()
    QThreadPool.globalInstance().waitForDone(3000)
    return code
