"""Command-line entry point (`farlands` / `python -m farlands`)."""

from __future__ import annotations

import sys
import time

from farlands import APP_NAME, DISCLAIMER, __version__


def main(argv: list[str] | None = None) -> int:
    t0 = time.perf_counter()
    args = sys.argv[1:] if argv is None else argv
    if args in (["--version"], ["-V"]):
        print(f"{APP_NAME} {__version__}\n{DISCLAIMER}")
        return 0
    measure = "--measure-startup" in args  # development aid: print timings, quit after 3 s
    from farlands.application import run  # Qt is imported only when the GUI starts

    return run([a for a in args if a != "--measure-startup"], t0, measure_startup=measure)


if __name__ == "__main__":
    sys.exit(main())
