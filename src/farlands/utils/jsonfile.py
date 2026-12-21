"""Reading JSON files we own, without ever discarding a damaged one silently."""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)


def read_object(path: Path, *, keep_corrupt: bool = True) -> dict[str, Any] | None:
    """Return the JSON object in *path*, or None if it is missing or unusable.

    A file that exists but is not a JSON object is renamed to
    ``<name>.corrupt-<timestamp>`` (when *keep_corrupt*) so nothing is lost.
    """
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError as exc:
        log.warning("Could not read %s: %s", path, exc)
        return None
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("top level is not an object")
        return data
    except ValueError as exc:
        if keep_corrupt:
            aside = path.with_name(f"{path.name}.corrupt-{time.strftime('%Y%m%d-%H%M%S')}")
            try:
                path.rename(aside)
                log.warning("%s was unreadable (%s); kept it as %s", path.name, exc, aside.name)
            except OSError:
                log.warning("%s was unreadable (%s) and could not be moved aside", path.name, exc)
        return None
