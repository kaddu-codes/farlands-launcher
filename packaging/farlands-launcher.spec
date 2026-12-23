%global mll_version 8.0
%global appdir %{_datadir}/farlands
%global app_id io.farlands.Launcher

Name:           farlands-launcher
Version:        %{farlands_version}
Release:        1%{?dist}
Summary:        Launcher for Minecraft: Java Edition with separate mods for every version
License:        GPL-3.0-or-later AND CC-BY-4.0 AND BSD-2-Clause
URL:            https://github.com/kaddu-codes/farlands-launcher
Source0:        farlands-launcher.tar.gz
Source1:        minecraft_launcher_lib-%{mll_version}.tar.gz
BuildArch:      noarch

BuildRequires:  python3-devel
BuildRequires:  desktop-file-utils
BuildRequires:  appstream
Requires:       python3 >= 3.10
Requires:       python3-pyside6 >= 6.8
Requires:       python3-keyring >= 25
Requires:       python3-psutil >= 6
Requires:       python3-requests >= 2.31
Requires:       hicolor-icon-theme
# SVG images for the launcher's own look.
Requires:       qt6-qtsvg
# Not packaged in Fedora.
Provides:       bundled(python3dist(minecraft-launcher-lib)) = %{mll_version}

%description
Farlands Launcher keeps mods, config, options and the server list apart for every
installation, in one normal .minecraft folder.

NOT AN OFFICIAL MINECRAFT PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH MOJANG OR MICROSOFT.

%prep
%autosetup -n farlands-launcher -a 1

%build

%install
install -d %{buildroot}%{appdir}
cp -r src/farlands %{buildroot}%{appdir}/
cp -r minecraft_launcher_lib-%{mll_version}/minecraft_launcher_lib %{buildroot}%{appdir}/
cp minecraft_launcher_lib-%{mll_version}/LICENSE LICENSE.minecraft-launcher-lib
%py_byte_compile %{python3} %{buildroot}%{appdir}
install -Dpm 0755 packaging/farlands.sh %{buildroot}%{_bindir}/farlands
install -Dpm 0644 packaging/%{app_id}.desktop %{buildroot}%{_datadir}/applications/%{app_id}.desktop
install -Dpm 0644 packaging/%{app_id}.metainfo.xml %{buildroot}%{_metainfodir}/%{app_id}.metainfo.xml
for size in 16 24 32 48 64 96 128 256 512; do
    install -Dpm 0644 packaging/icons/$size.png \
        %{buildroot}%{_datadir}/icons/hicolor/${size}x${size}/apps/%{app_id}.png
done

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/%{app_id}.desktop
appstreamcli validate --no-net %{buildroot}%{_metainfodir}/%{app_id}.metainfo.xml
PYTHONPATH=%{buildroot}%{appdir} PYTHONDONTWRITEBYTECODE=1 %{python3} -s -c "import minecraft_launcher_lib, farlands"

%files
%license LICENSE LICENSE.minecraft-launcher-lib src/farlands/resources/LICENSE-assets
%doc README.md
%{_bindir}/farlands
%{appdir}/
%{_datadir}/applications/%{app_id}.desktop
%{_metainfodir}/%{app_id}.metainfo.xml
%{_datadir}/icons/hicolor/*/apps/%{app_id}.png
