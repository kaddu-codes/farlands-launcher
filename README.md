# Farlands Launcher

**Every version. One launcher.**

> **NOT AN OFFICIAL MINECRAFT PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH MOJANG OR MICROSOFT.**
> Farlands Launcher is an independent project by Kaddu, who owns it and is responsible for it.
> Contact: [contactfarlandslauncher@proton.me](mailto:contactfarlandslauncher@proton.me)

FARLANDS is a small, native Minecraft Java Edition launcher for Linux (Fedora KDE first).
Open it, pick an installation, press Play. It covers every official version, from Alpha
and Beta to the latest snapshot. All versions share one `.minecraft` directory, while
each installation keeps its own mods, config, `options.txt` and server list.

> **Status: early development, not released yet.** Starting the game needs Mojang's
> approval of this launcher's application ID, which is pending. Until then, sign-in stops
> after Microsoft and Xbox Live, and Play stays disabled.

## Features

- The main window appears instantly. There are no splash or loading screens.
- Genuine Microsoft account sign-in. Tokens are kept in the system keyring.
- Official Mojang versions: releases, snapshots, Beta, Alpha. Install, verify and repair.
- Discovers existing vanilla, Fabric, Forge and NeoForge installations without modifying them.
- Automatic Java selection, using Mojang's runtimes where needed.
- Per-installation profiles stored in `.minecraft/.farlands/profiles/`. Switching between
  them is crash-safe, and profiles can be backed up.
- Official release notes on the notice board, simple skin upload, and a log viewer.
- Works offline where Microsoft and Minecraft authentication allow it.

## Requirements

- Linux. Fedora KDE is the primary target.
- Python 3.10 or newer. Development uses 3.15.
- PySide6, minecraft-launcher-lib, keyring, psutil.
- A Secret Service keyring, such as KWallet or GNOME Keyring.
- A Microsoft account that owns Minecraft: Java Edition.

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
