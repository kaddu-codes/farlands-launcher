"""Command-line entry point (`farlands` / `python -m farlands`)."""

from __future__ import annotations

import sys

from farlands import APP_NAME, __version__


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args in (["--version"], ["-V"]):
        print(f"{APP_NAME} {__version__}")
        return 0
    # The window arrives in Stage 2. Say so instead of pretending to start.
    print(
        f"{APP_NAME} {__version__}: the user interface is not implemented yet "
        "(early development).",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
