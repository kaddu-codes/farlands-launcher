# Changelog

## 0.1.0

The first release of Farlands Launcher. It runs on Linux and was built and tested on
Fedora 45 with KDE. It is an early version, so expect rough edges.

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

- Farlands cannot install mod loaders yet. Use their own installers; Farlands finds the result.
- Of the mod loaders, only Fabric has been played with so far. Reports about the others are
  welcome.
- Worlds are shared by all versions. Do not open a world from a newer version in an older
  one: the old version can damage it.
- After you choose your own program icon, the app menu may show it only after you log in again.

**Install on Fedora**

```bash
sudo dnf install ./farlands-launcher-0.1.0-1.fc45.noarch.rpm
```

Found a problem? [Report it on GitHub](https://github.com/kaddu-codes/farlands-launcher/issues).

NOT AN OFFICIAL MINECRAFT PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH MOJANG OR MICROSOFT.
