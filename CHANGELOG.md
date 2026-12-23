# Changelog

## 0.1.0

The first release of Farlands Launcher. It is made for Linux and has been played with
on Fedora 45 with KDE. It is an early version, so expect rough edges.

**What it does**

- Keeps mods, config, options and the server list apart for every installation, while
  worlds, resource packs and screenshots stay in one normal `.minecraft` folder.
- Backs up your current files before it manages them for the first time, and never deletes
  backups.
- Installs, verifies and repairs every official version, from Alpha to snapshots, with the
  right Java.
- Finds the vanilla, Fabric, Quilt, Forge and NeoForge installations you already have.
- Signs in with your Microsoft account. You need to own Minecraft: Java Edition.
- Shows the changelog of the version you selected.
- Changes your skin.
- Looks like the launcher from before Minecraft 1.6, with your own background, bottom bar,
  logo and program icon if you like.

**Good to know**

- **Windows is experimental.** Installing the launcher and downloading a Minecraft version are
  tested automatically, but nobody has signed in and played on Windows yet. The program is not
  signed, so Windows may warn about an unknown publisher.
- The Debian, Arch and AppImage packages are tested the same way, automatically.
- Farlands cannot install mod loaders yet. Use their own installers; Farlands finds the result.
- Of the mod loaders, only Fabric has been played with so far. Reports about the others are
  welcome.
- Worlds are shared by all versions. Do not open a world from a newer version in an older
  one: the old version can damage it.
- After you choose your own program icon, the app menu may show it only after you log in again.

**Which file do I need?**

| System | File |
| --- | --- |
| Fedora 45 | `farlands-launcher-0.1.0-1.fc45.noarch.rpm` |
| Debian 13 | `farlands-launcher_0.1.0-1_all.deb` |
| Arch Linux | `farlands-launcher-0.1.0-1-any.pkg.tar.zst` |
| Other Linux (64-bit) | `Farlands_Launcher-0.1.0-x86_64.AppImage` |
| Windows 10 and 11 (64-bit) | `Farlands_Launcher-0.1.0-Windows-Setup.exe`, or the portable zip |

The [README](https://github.com/kaddu-codes/farlands-launcher#install) has the install commands.

Found a problem? [Report it on GitHub](https://github.com/kaddu-codes/farlands-launcher/issues).

NOT AN OFFICIAL MINECRAFT PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH MOJANG OR MICROSOFT.
