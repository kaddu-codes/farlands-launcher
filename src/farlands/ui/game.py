"""Installing and running games for the main window, in workers."""

from __future__ import annotations

import enum
import logging
import shlex
import threading
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from farlands import config
from farlands.minecraft import installer, java, launcher, old_assets
from farlands.minecraft.installations import Installation
from farlands.minecraft.loaders import Loader
from farlands.profiles.mapping import ProfilePlan
from farlands.profiles.switching import Inheritance, ProfileError, ProfileManager
from farlands.services.workers import Worker, submit
from farlands.utils import paths

log = logging.getLogger(__name__)


class GameState(enum.Enum):
    IDLE = "idle"
    INSTALLING = "installing"
    STARTING = "starting"
    RUNNING = "running"


class GameController(QObject):
    state_changed = Signal(object)  # GameState
    progress = Signal(str, int, int)  # text, value, maximum (-1: keep, 0/0: busy)
    message = Signal(str)
    installed = Signal(str)  # installation key
    game_started = Signal()
    game_exited = Signal(int)
    verified = Signal(str, list)  # key, problems

    def __init__(self, settings: config.Settings, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.state = GameState.IDLE
        self._cancel: threading.Event | None = None

    def _set(self, state: GameState) -> None:
        self.state = state
        self.state_changed.emit(state)

    # --- install / repair / verify ---------------------------------------------------

    def install(self, inst: Installation, minecraft_dir: Path, manifest, repair: bool = False) -> None:
        self._install(inst.version_id, inst.key, minecraft_dir, manifest, repair=repair)

    def install_loader(self, loader: Loader, minecraft_dir: Path, manifest) -> None:
        """Install a mod loader, and the Minecraft version it needs."""
        self._install(loader.version_id, f"v:{loader.version_id}", minecraft_dir, manifest, loader=loader)

    def _install(self, version_id: str, key: str, minecraft_dir: Path, manifest,
                 repair: bool = False, loader: Loader | None = None) -> None:
        if self.state is not GameState.IDLE:
            return
        cancel = self._cancel = threading.Event()
        self._set(GameState.INSTALLING)

        def job(_progress):
            return installer.install(
                version_id, minecraft_dir, manifest,
                on_progress=lambda text, value, maximum: worker.signals.progress.emit(f"{text}\x00{value}\x00{maximum}"),
                cancel=cancel, repair=repair, loader=loader,
            )

        worker = Worker(job, "install")
        worker.signals.progress.connect(self._relay_progress)
        worker.signals.finished.connect(lambda _r: self._install_done(key, version_id))
        worker.signals.failed.connect(self._install_failed)
        submit(worker)

    def _relay_progress(self, packed: str) -> None:
        text, value, maximum = packed.split("\x00")
        self.progress.emit(text, int(value), int(maximum))

    def _install_done(self, key: str, version_id: str) -> None:
        self._set(GameState.IDLE)
        self.message.emit(f"{version_id} is installed.")
        self.installed.emit(key)

    def _install_failed(self, exc: BaseException) -> None:
        self._set(GameState.IDLE)
        if isinstance(exc, installer.InstallError):
            self.message.emit(str(exc))
        else:
            log.error("Install failed", exc_info=exc)
            self.message.emit(f"Installation failed: {type(exc).__name__}: {exc}")
        self.installed.emit("")  # lets the window rescan and show "interrupted"

    def cancel(self) -> None:
        if self._cancel is not None:
            self._cancel.set()

    def verify(self, inst: Installation, minecraft_dir: Path, manifest) -> None:
        key, version_id = inst.key, inst.version_id
        self.progress.emit(f"Verifying {version_id}", 0, 0)
        worker = Worker(lambda _p: installer.verify(version_id, minecraft_dir, manifest, deep=True), "verify")
        worker.signals.finished.connect(lambda problems: self.verified.emit(key, problems))
        worker.signals.failed.connect(lambda e: self.verified.emit(key, [f"Verification failed: {e}"]))
        submit(worker)

    # --- launch ------------------------------------------------------------------------

    def launch(self, inst: Installation, minecraft_dir: Path, profile, token,
               plan: ProfilePlan | None = None) -> None:
        if self.state is not GameState.IDLE:
            return
        self._set(GameState.STARTING)
        settings = self.settings
        game_dir = Path(inst.record.game_dir) if inst.record and inst.record.game_dir else minecraft_dir

        def job(progress):
            req = java.requirement(inst.version_id, minecraft_dir)
            choice = java.select(req, minecraft_dir, settings.java_path)
            if choice.needs_download:
                raise java.JavaError(
                    f"This version needs Java {req.major}. Press Install (Repair) to download "
                    f"Mojang's Java {req.major} runtime, or choose a Java in Options.")
            if choice.warning:
                progress(choice.warning)
            spec = launcher.LaunchSpec(
                inst.version_id, minecraft_dir, game_dir, choice.java.path, profile.name,
                profile.uuid, token.access_token, shlex.split(settings.jvm_args or ""),
                settings.game_width, settings.game_height, settings.fullscreen)
            command = launcher.build_command(spec)
            if problems := launcher.check_ready(spec, command):
                raise launcher.LaunchError("Cannot start: " + problems[0])
            manager = ProfileManager(minecraft_dir)
            if plan is not None:
                manager.check_not_running()
            else:
                _refuse_if_running(game_dir)
            if plan is not None:
                _prepare_profile(manager, plan, progress)
            old_assets.prepare(installer.merged_version(inst.version_id, minecraft_dir),
                               minecraft_dir, game_dir, progress)
            result = launcher.run(spec, command, paths.game_data_dir(minecraft_dir) / "logs",
                                  on_started=lambda pid: worker.signals.progress.emit(f"\x01{pid}"))
            if plan is not None:
                try:
                    manager.save_active()  # options/servers changed in-game
                except (ProfileError, OSError) as exc:
                    log.error("Saving profile %s failed: %s", plan.profile_id, exc)
                    progress(f"Your files are still in .minecraft, but saving the profile failed: {exc}")
            return result

        worker = Worker(job, "game")
        worker.signals.progress.connect(self._launch_progress)
        worker.signals.finished.connect(self._game_finished)
        worker.signals.failed.connect(self._launch_failed)
        submit(worker)

    def _launch_progress(self, text: str) -> None:
        if text.startswith("\x01"):
            self._set(GameState.RUNNING)
            self.message.emit("Minecraft is running.")
            self.game_started.emit()
        else:
            self.message.emit(text)

    def _game_finished(self, result: launcher.GameResult) -> None:
        self._set(GameState.IDLE)
        if result.exit_code == 0:
            self.message.emit("Minecraft closed.")
        else:
            last = next((line for line in reversed(result.tail) if line.strip()), "")
            self.message.emit(f"Minecraft stopped with exit code {result.exit_code}. "
                              f"Log: {paths.display(result.log_path)}" + (f" ({last[:120]})" if last else ""))
        self.game_exited.emit(result.exit_code)

    def _launch_failed(self, exc: BaseException) -> None:
        self._set(GameState.IDLE)
        if isinstance(exc, (java.JavaError, launcher.LaunchError, installer.InstallError, ProfileError)):
            self.message.emit(str(exc))
        else:
            log.error("Launch failed", exc_info=exc)
            self.message.emit(f"Could not start Minecraft: {type(exc).__name__}: {exc}")


def _refuse_if_running(game_dir: Path) -> None:
    from farlands.profiles.processes import minecraft_processes

    if procs := minecraft_processes(game_dir):
        raise launcher.LaunchError(f"Minecraft is already running in {paths.display(game_dir)} "
                                   f"(process {procs[0].pid}). Close it first.")


def _prepare_profile(manager: ProfileManager, plan: ProfilePlan, progress) -> None:
    """Recover if needed, adopt on first use, create the profile, switch to it."""
    if manager.pending():
        report = manager.recover()
        if report.action == "needs-attention":
            raise ProfileError(report.message)
    if plan.adopt and not manager.adopted:
        progress("Backing up your current mods and settings…")
        manager.adopt(plan.adopt_owner, plan.adopt_owner_meta)
    if not manager.exists(plan.profile_id):
        manager.create(plan.profile_id, plan.meta, plan.inheritance or Inheritance(source=None))
    if manager.active != plan.profile_id:
        progress(f"Switching to the {plan.meta.get('name', plan.profile_id)} profile…")
        manager.activate(plan.profile_id)
