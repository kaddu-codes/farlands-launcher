"""Command-line entry point (`farlands` / `python -m farlands`)."""

from __future__ import annotations

import sys
import time

from farlands import APP_NAME, DISCLAIMER, __version__
from farlands.utils.system import INSTALL_WORKER, restore_library_path


def main(argv: list[str] | None = None) -> int:
    t0 = time.perf_counter()
    args = sys.argv[1:] if argv is None else argv
    if args in (["--version"], ["-V"]):
        print(f"{APP_NAME} {__version__}\n{DISCLAIMER}")
        return 0
    restore_library_path()
    if args[:1] == [INSTALL_WORKER]:  # how a bundled build starts its installer process
        from farlands.minecraft.install_worker import main as install

        return install(args[1:])
    measure = "--measure-startup" in args  # development aid: print timings, quit after 3 s
    from farlands.application import run  # Qt is imported only when the GUI starts

    return run([a for a in args if a != "--measure-startup"], t0, measure_startup=measure)


if __name__ == "__main__":
    sys.exit(main())
