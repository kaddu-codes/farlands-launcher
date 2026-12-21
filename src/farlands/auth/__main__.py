"""Authentication proof of concept (Stage 1). Prints progress, never tokens.

    python -m farlands.auth login     # browser sign-in
    python -m farlands.auth refresh   # sign in again from the keyring
    python -m farlands.auth logout    # forget the stored refresh token
"""

from __future__ import annotations

import argparse
import logging
import sys

from farlands.auth import flow, token_store
from farlands.auth.errors import AuthError
from farlands.services.network import NetworkError
from farlands.utils import paths
from farlands.utils.logging import setup_logging


def _report(result: flow.SignInResult | None) -> int:
    if result is None:
        print("No stored sign-in. Run: python -m farlands.auth login")
        return 1
    print("✔ Microsoft and Xbox sign-in succeeded.")
    print(
        "✔ Refresh token saved in the system keyring."
        if result.stored_in_keyring
        else "⚠ No usable keyring: the sign-in was not saved."
    )
    if result.blocked_reason:
        print(f"✘ {result.blocked_reason}")
        return 2
    assert result.profile is not None
    print("✔ Minecraft: Java Edition ownership confirmed.")
    print(f"✔ Profile: {result.profile.name} ({result.profile.uuid})")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m farlands.auth", description=__doc__.split("\n")[0])
    parser.add_argument("command", choices=["login", "refresh", "logout"])
    parser.add_argument("-v", "--verbose", action="store_true", help="debug logging (redacted)")
    args = parser.parse_args(argv)
    setup_logging(
        paths.log_dir() / "auth-poc.log", logging.DEBUG if args.verbose else logging.WARNING
    )
    step = lambda text: print(f"… {text.lstrip('…').rstrip('…')}")  # noqa: E731
    try:
        if args.command == "logout":
            flow.sign_out()
            print("Signed out: stored refresh token removed.")
            return 0
        if not token_store.available():
            print("⚠ No system keyring found; the sign-in will not be remembered.")
        if args.command == "login":
            return _report(flow.sign_in(on_step=step))
        return _report(flow.resume(on_step=step))
    except (AuthError, NetworkError) as exc:
        print(f"✘ {exc}")
        return 1
    except KeyboardInterrupt:
        print("\nCancelled.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
