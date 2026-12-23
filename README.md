# Farlands Launcher

**Every version. One launcher.**

> **NOT AN OFFICIAL MINECRAFT PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH MOJANG OR MICROSOFT.**
> Farlands Launcher is an independent project by Kaddu, who owns it and is responsible for it.
> Contact: [contactfarlandslauncher@proton.me](mailto:contactfarlandslauncher@proton.me)

Farlands is a free, open-source launcher for Minecraft: Java Edition that keeps your mods
and settings apart for every version, without making you juggle 50 instances. And it's
blazingly fast. It runs on Linux (Fedora KDE is my main target), and there is an
experimental version for Windows.

![The Farlands Launcher window](docs/assets/screenshot.png)

Website: <https://kaddu-codes.github.io/farlands-launcher/>

> **The newest version is 1.1.0.** Farlands is new, so you may still find rough edges.
> [Download it here](https://github.com/kaddu-codes/farlands-launcher/releases/latest).

## Why I made it

The official launcher handles versions really well. The trouble is everything around them:
every version shares the same `options.txt`, mods folder and config. Go from a modded 1.21
setup to Beta 1.7.3 and back, and your mods end up in the wrong place and your keybinds, FOV
and video settings get mixed up every time.

Instance-based launchers fix that by giving every version its own full game folder. But
then you end up with something like 50 instances, and your worlds, resource packs and
screenshots are scattered across all of them.

Farlands keeps one normal `.minecraft` folder, so worlds, resource packs and screenshots
stay in one place. Each installation just gets its own mods, config, `options.txt` and
server list. Press Play and Farlands swaps in the right ones; close the game and it saves
them again.

## Features

- **Blazingly fast.** The window pops up in a fraction of a second, with no splash or
  loading screen. Slow work happens in the background. Switching to another
  installation's mods and settings takes under half a second.
- **Mods and settings per installation**, all in one shared `.minecraft`. The first time
  you play a version, you choose whether its settings start fresh or are copied from
  another installation.
- **Safe with your files.** Switches are copied and checked before anything is moved, so
  a crash halfway loses nothing and is sorted out on the next start. Profiles can be
  backed up with one click, and backups are never deleted.
- **Every official version:** Alpha, Beta, releases and snapshots. Install, verify and
  repair, with the right Java picked automatically.
- **Leaves what you have alone.** Existing vanilla, Fabric, Quilt, Forge and NeoForge
  installations are found without being modified.
- **Mod loaders:** install Fabric, Quilt, Forge (Minecraft 1.7.10 and newer) or
  NeoForge from the *Add version* window.
- **System tray:** optionally keep Farlands running when you close the window.
- **A real sign-in.** Microsoft account, ownership check, refresh token in the system
  keyring. No offline or cracked mode, ever.
- **Changelogs for every version:** Mojang's official release notes from 1.13 on, and for
  older versions the community changelog from the [Minecraft Wiki](https://minecraft.wiki/),
  marked as unofficial and credited (CC BY-NC-SA 3.0, fetched and cached on your computer,
  not included in this repository).
- **Your own look:** styled after the launcher from before Minecraft 1.6. Pick your own
  images (PNG, SVG, ICO and more) for the background, bottom bar, logo and program icon.
- Simple skin upload, a log viewer, and it keeps working offline where sign-in allows it.

| Add any version | Make it yours |
| --- | --- |
| ![The Add version window](docs/assets/add-version.png) | ![The Appearance options](docs/assets/appearance.png) |

## Requirements

- Linux (Fedora KDE is the primary target) or, experimentally, Windows 10 and 11.
- Python 3.10 or newer. Development uses 3.15.
- PySide6, minecraft-launcher-lib, keyring, psutil.
- On Linux, a Secret Service keyring, such as KWallet or GNOME Keyring, to stay signed in.
- A Microsoft account that owns Minecraft: Java Edition.

## Install

Download the file for your system from the [latest release](https://github.com/kaddu-codes/farlands-launcher/releases/latest).

| System | File | Install |
| --- | --- | --- |
| Fedora 45 | `.rpm` | `sudo dnf install ./farlands-launcher-*.noarch.rpm` |
| Debian 13 | `.deb` | `sudo apt install ./farlands-launcher_*_all.deb` |
| Arch Linux | `.pkg.tar.zst` | `sudo pacman -U farlands-launcher-*-any.pkg.tar.zst` |
| Other Linux (64-bit, glibc 2.34 or newer) | `.AppImage` | `chmod +x Farlands_Launcher-*.AppImage`, then open it |
| Windows 10 and 11 (64-bit) | `-Windows-Setup.exe` | Open it. Or unpack `-Windows-portable.zip` and start `farlands.exe` |

**Windows is new and experimental.** Installing the launcher and downloading a Minecraft
version are tested automatically, but nobody has signed in and played on Windows yet. The
program is not signed, so Windows may warn about an unknown publisher.

`SHA256SUMS` in the release lists the checksum of every file.

## Build the packages

GitHub Actions builds and tests every package on each push
([build.yml](.github/workflows/build.yml)). To build one yourself, run the matching script in
[`packaging/`](packaging); each one says at the top what it needs. For example, on Fedora:

```bash
sudo dnf install rpm-build python3-devel python3-requests desktop-file-utils appstream
./packaging/build-rpm.sh
```

## Development

```bash
python -m venv .venv
.venv/bin/pip install -e .[dev]
.venv/bin/pytest
.venv/bin/farlands             # or: python main.py
```

## Contact

Farlands Launcher is made and published by Kaddu, who is responsible for it. Mojang and
Microsoft are not.

- Email: [contactfarlandslauncher@proton.me](mailto:contactfarlandslauncher@proton.me)
- Bug reports: [GitHub Issues](https://github.com/kaddu-codes/farlands-launcher/issues)

## Licence

Farlands Launcher is free software, licensed under the
[GNU General Public License v3.0 or later](LICENSE).

The artwork in `src/farlands/resources/` (textures and the logo) is original work by
Kaddu, licensed under [CC BY 4.0](src/farlands/resources/LICENSE-assets). It is not a
Mojang asset.

The Azure client ID in `src/farlands/auth/microsoft.py` belongs to this project. Forks and
other launchers must register their own.

NOT AN OFFICIAL MINECRAFT PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH MOJANG OR MICROSOFT.
Minecraft is a trademark of Mojang Synergies AB.
