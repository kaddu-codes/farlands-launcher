# Shared by the build scripts; source it from the repository's top folder.
mll_version=8.0
mll=minecraft_launcher_lib-$mll_version.tar.gz
mll_sha256=4ce173f2e1885c0d5bdf5ecebaa2f1ffc63140663c77699696689f3807b6bdb0
app_id=io.farlands.Launcher
version=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' src/farlands/__init__.py)

# fetch FILE URL SHA256: download once, and never use a file that differs.
fetch() {
    if ! echo "$3  $1" | sha256sum --check --status 2>/dev/null; then
        mkdir -p "$(dirname "$1")"
        curl -fsSL --retry 3 --proto '=https' -o "$1" "$2"
        echo "$3  $1" | sha256sum --check --quiet
    fi
}

fetch_mll() { # FOLDER
    fetch "$1/$mll" "https://files.pythonhosted.org/packages/source/m/minecraft-launcher-lib/$mll" "$mll_sha256"
}
