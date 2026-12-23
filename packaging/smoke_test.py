"""Checks a finished package: python smoke_test.py COMMAND...

Starts the window, then installs Beta 1.7.3 with Mojang's Java into a temporary folder
through the package's own installer process. With SMOKE_LOADER="neoforge 1.21.1 21.1.227" it
also installs that mod loader, which runs a Java program. Needs only Python itself.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

VERSION = "b1.7.3"
WINDOWS = sys.platform == "win32"


def main(command: list[str]) -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        home = Path(folder)
        env = {**os.environ, "HOME": folder, "USERPROFILE": folder, "APPDATA": str(home / "Roaming"),
               "LOCALAPPDATA": str(home / "Local"), "XDG_CONFIG_HOME": str(home / "config"),
               "XDG_STATE_HOME": str(home / "state"), "XDG_DATA_HOME": str(home / "data"),
               "PYTHON_KEYRING_BACKEND": "keyring.backends.null.Keyring"}
        if not WINDOWS:
            env["QT_QPA_PLATFORM"] = "offscreen"
        subprocess.run([*command, "--version"], env=env, check=True, timeout=60)
        subprocess.run([*command, "--measure-startup"], env=env, check=True, timeout=60)
        log = home / ("Local/farlands" if WINDOWS else "state/farlands") / "logs" / "launcher.log"
        text = log.read_text(encoding="utf-8")
        assert "Traceback" not in text and " ERROR " not in text, text
        print("window: started and closed")

        game = home / "game"
        out = subprocess.run([*command, "--install-worker", VERSION, str(game)], env=env, timeout=400,
                             stdout=subprocess.PIPE, text=True)
        events = [json.loads(line) for line in out.stdout.splitlines() if line.startswith("{")]
        assert out.returncode == 0 and events and events[-1] == {"done": True}, events[-3:]
        assert (game / "versions" / VERSION / f"{VERSION}.jar").is_file()
        natives = list((game / "versions" / VERSION / "natives").glob("*.dll" if WINDOWS else "*.so"))
        assert natives, "no native libraries"
        java = next(game.glob(f"runtime/*/*/*/bin/{'java.exe' if WINDOWS else 'java'}"))
        subprocess.run([str(java), "-version"], check=True, timeout=60)
        print(f"{VERSION}: installed, {len(natives)} native libraries, Java runs")

        if loader := os.environ.get("SMOKE_LOADER", "").split():
            name = f"neoforge-{loader[2]}"
            out = subprocess.run([*command, "--install-worker", name, str(game), *loader], env=env, timeout=900,
                                 stdout=subprocess.PIPE, text=True)
            events = [json.loads(line) for line in out.stdout.splitlines() if line.startswith("{")]
            assert out.returncode == 0 and events[-1] == {"done": True}, events[-3:]
            assert (game / "versions" / name / f"{name}.json").is_file()
            print(f"{name}: installed")


main(sys.argv[1:])
