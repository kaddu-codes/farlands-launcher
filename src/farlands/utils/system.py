"""The few things that differ between Linux and Windows."""

from __future__ import annotations

import contextlib
import os
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import IO

WINDOWS = sys.platform == "win32"
JAVA_NAME = "java.exe" if WINDOWS else "java"
NATIVES_OS = "windows" if WINDOWS else "linux"  # Mojang's name in version files
NATIVE_LIBRARY = "*.dll" if WINDOWS else "*.so"
# Java is a console program: without this, Windows opens a black window for it.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
INSTALL_WORKER = "--install-worker"


def install_worker_command() -> list[str]:
    if getattr(sys, "frozen", False):  # the Windows and AppImage builds have no separate Python
        return [sys.executable, INSTALL_WORKER]
    return [sys.executable, "-m", "farlands.minecraft.install_worker"]


def restore_library_path() -> None:
    """Keep the AppImage's own libraries away from Java, the browser and other programs.

    The bundle sets LD_LIBRARY_PATH for itself; it was already read when we started.
    """
    if WINDOWS or not getattr(sys, "frozen", False):
        return
    original = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
    if original is None:
        os.environ.pop("LD_LIBRARY_PATH", None)
    else:
        os.environ["LD_LIBRARY_PATH"] = original


def _patiently(action, *args) -> None:
    """Windows refuses to move a file that a virus scanner is still reading; try again."""
    for attempt in range(20 if WINDOWS else 1):
        try:
            return action(*args)
        except PermissionError:
            if not WINDOWS or attempt == 19:
                raise
            time.sleep(0.1)


def rename(source: Path | str, target: Path | str) -> None:
    _patiently(os.rename, source, target)


def replace(source: Path | str, target: Path | str) -> None:
    _patiently(os.replace, source, target)


@contextlib.contextmanager
def exclusive_lock(handle: IO) -> Iterator[None]:
    """Hold *handle* against other processes; BlockingIOError if one has it already."""
    if WINDOWS:
        import msvcrt

        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise BlockingIOError("locked by another process") from None
        try:
            yield
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)
