"""A tiny but complete fake version (JAR, library, assets) with real checksums."""

import hashlib
import io
import json
import os
import stat
import sys
import zipfile
from pathlib import Path


def sha1(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def jar_with(classes: list[str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name in classes:
            z.writestr(name, b"\xca\xfe\xba\xbe")
    return buf.getvalue()


def make_version(mc: Path, vid: str = "1.0-test", legacy: bool = False, java_major: int = 21) -> dict:
    jar = jar_with(["net/minecraft/client/main/Main.class"])
    lib = jar_with(["org/example/Lib.class"])
    asset = b"sound"
    index = {"objects": {"minecraft/sounds/x.ogg": {"hash": sha1(asset), "size": len(asset)}}}
    index_bytes = json.dumps(index).encode()
    data = {
        "id": vid, "type": "release", "mainClass": "net.minecraft.client.main.Main",
        "releaseTime": "2026-01-01T00:00:00+00:00", "assets": "test",
        "assetIndex": {"id": "test", "sha1": sha1(index_bytes), "size": len(index_bytes), "url": "https://x/test.json"},
        "downloads": {"client": {"sha1": sha1(jar), "size": len(jar), "url": "https://x/client.jar"}},
        "javaVersion": {"component": "java-runtime-delta", "majorVersion": java_major},
        "libraries": [{"name": "org.example:lib:1.0", "downloads": {"artifact": {
            "path": "org/example/lib/1.0/lib-1.0.jar", "sha1": sha1(lib), "size": len(lib), "url": "https://x/lib.jar"}}},
            {"name": "org.example:mac-only:1.0", "rules": [{"action": "allow", "os": {"name": "osx"}}],
             "downloads": {"artifact": {"path": "org/example/w/1.0/w.jar", "sha1": "0", "size": 1, "url": "https://x/w.jar"}}}],
    }
    if legacy:
        data["minecraftArguments"] = "--username ${auth_player_name} --session ${auth_session} --gameDir ${game_directory}"
    else:
        data["arguments"] = {"game": ["--username", "${auth_player_name}", "--accessToken", "${auth_access_token}",
                                      "--gameDir", "${game_directory}", "--uuid", "${auth_uuid}",
                                      {"rules": [{"action": "allow", "features": {"has_custom_resolution": True}}],
                                       "value": ["--width", "${resolution_width}", "--height", "${resolution_height}"]}],
                             "jvm": ["-cp", "${classpath}"]}
    folder = mc / "versions" / vid
    folder.mkdir(parents=True, exist_ok=True)
    json_bytes = json.dumps(data).encode()
    (folder / f"{vid}.json").write_bytes(json_bytes)
    (folder / f"{vid}.jar").write_bytes(jar)
    libpath = mc / "libraries" / "org/example/lib/1.0/lib-1.0.jar"
    libpath.parent.mkdir(parents=True, exist_ok=True)
    libpath.write_bytes(lib)
    (mc / "assets" / "indexes").mkdir(parents=True, exist_ok=True)
    (mc / "assets" / "indexes" / "test.json").write_bytes(index_bytes)
    obj = mc / "assets" / "objects" / sha1(asset)[:2] / sha1(asset)
    obj.parent.mkdir(parents=True, exist_ok=True)
    obj.write_bytes(asset)
    return {"json_sha1": sha1(json_bytes), "data": data}


def fake_java(path: Path, major: int, extra: str = "") -> Path:
    """A shell script acting as Java; on Windows, a batch file that runs it with Git's bash."""
    spec = "1.8" if major == 8 else str(major)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"""#!/bin/sh
if [ "$1" = "-XshowSettings:properties" ]; then
cat >&2 <<'P'
Property settings:
    java.specification.version = {spec}
    java.vendor = Test Vendor
    java.version = {spec}.0.1
P
exit 0
fi
{extra}
""", newline="\n")
    if sys.platform == "win32":
        batch = path.with_name(path.name + ".bat")
        batch.write_text(f'@"C:\\Program Files\\Git\\bin\\bash.exe" "{path}" %*\n@exit /b %errorlevel%\n')
        return batch
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path
