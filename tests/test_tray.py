"""Closing to the tray, and starting the launcher a second time."""

import pytest

from farlands import config
from farlands.services.single_instance import SingleInstance
from farlands.ui import tray
from farlands.ui.main_window import MainWindow


@pytest.fixture
def window(qapp, monkeypatch, no_network):
    """A window on a desktop with a tray, which the test platform lacks."""
    monkeypatch.setattr(tray.QSystemTrayIcon, "isSystemTrayAvailable", staticmethod(lambda: True))
    w = MainWindow(config.Settings(close_to_tray=True))
    w.closes = []
    w.closed.connect(lambda: w.closes.append(1))
    w.show()
    yield w
    w.quit()


def test_closing_hides_and_quit_quits(window):
    window.close()
    assert not window.isVisible() and window.closes == [] and window.tray.ready()
    window.tray.show_requested.emit()
    assert window.isVisible()
    window.close()
    window.tray.quit_requested.emit()  # from the tray, while hidden
    assert window.closes == [1] and not window.tray.icon.isVisible()


def test_setting_off_or_no_tray_closes_for_real(window, monkeypatch):
    monkeypatch.setattr(tray.QSystemTrayIcon, "isSystemTrayAvailable", staticmethod(lambda: False))
    window.close()
    assert window.closes == [1]  # never hidden without a way back
    w = MainWindow(config.Settings())
    closes = []
    w.closed.connect(lambda: closes.append(1))
    w.show()
    w.close()
    assert closes == [1]


def test_window_closed_to_the_tray_stays_there_when_the_game_ends(window):
    window.close()
    window._on_game_exited(0)
    assert not window.isVisible()
    window.bring_to_front()
    window.settings.close_on_launch = True
    window._on_game_started()
    assert not window.isVisible()
    window._on_game_exited(0)
    assert window.isVisible()  # hidden for the game, so it returns


def test_second_start_shows_the_first(qapp):
    import subprocess
    import sys

    from conftest import wait_until

    first = SingleInstance()
    assert not first.hand_over()
    first.listen()
    shown = []
    first.show_requested.connect(lambda: shown.append(1))
    code = ("import sys; from PySide6.QtCore import QCoreApplication; a = QCoreApplication([]);"
            "from farlands.services.single_instance import SingleInstance; sys.exit(0 if SingleInstance().hand_over() else 3)")
    second = subprocess.Popen([sys.executable, "-c", code])
    assert wait_until(lambda: second.poll() is not None, timeout=15)
    assert second.returncode == 0 and shown == [1]
    first.close()
    assert not SingleInstance().hand_over()
