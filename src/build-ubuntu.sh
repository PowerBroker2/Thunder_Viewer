#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 1 ]]; then
    echo "Usage: build-ubuntu.sh VERSION" >&2
    exit 1
fi
src=$(cd -- "$(dirname -- "$0")" && pwd)
repo=$(dirname -- "$src")
version=$1
python=$(printenv THUNDER_BUILD_PYTHON || printf python3)
cloudflared_version=2026.12.2
cloudflared_sha=758796d8fdea3c095a6899865e50a7a80b99d12d63a6e0e881ac14dcb1da51c2
name="Thunder-Viewer-Ubuntu-amd64.deb"
[[ $(uname -m) == x86_64 ]] || { echo "Build on Linux x86_64." >&2; exit 1; }
dpkg --validate-version "$version"
staging=$(mktemp -d)
trap 'rm -rf -- "$staging"' EXIT

cloudflared="$staging/cloudflared"
curl --fail --silent --show-error --location \
    "https://github.com/cloudflare/cloudflared/releases/download/$cloudflared_version/cloudflared-linux-amd64" \
    --output "$cloudflared"
printf '%s  %s\n' "$cloudflared_sha" "$cloudflared" | sha256sum --check --status
chmod 755 "$cloudflared"
THUNDER_BUILD_CLOUDFLARED="$cloudflared" "$python" -m PyInstaller \
    --noconfirm --distpath "$staging/dist" --workpath "$staging/work" "$src/Thunder_Viewer.spec"

deb="$staging/deb"
app="$deb/opt/thunder-viewer"
notices="$app/Third-party"
mkdir -p "$deb/DEBIAN" "$deb/opt" "$deb/usr/bin" "$deb/usr/share/applications" \
    "$deb/usr/share/icons/hicolor/256x256/apps" "$deb/usr/share/doc/thunder-viewer"
mv "$staging/dist/Thunder Viewer" "$app"
mkdir -p "$notices"
chmod 755 "$app/_internal/cloudflared"
cp "$repo/LICENSE" "$deb/usr/share/doc/thunder-viewer/copyright"
cp "$repo/LICENSE" "$app/LICENSE"
cp "$repo"/licenses/*.txt "$notices/"
sed 's|\.\./licenses/||g' "$repo/docs/dependency-licenses.md" > "$notices/dependency-licenses.md"
curl --fail --silent --show-error --location \
    "https://raw.githubusercontent.com/cloudflare/cloudflared/$cloudflared_version/LICENSE" \
    --output "$notices/cloudflared-LICENSE.txt"
curl --fail --silent --show-error --location \
    "https://raw.githubusercontent.com/pyserial/pyserial/v3.5/LICENSE.txt" \
    --output "$notices/pyserial-LICENSE.txt"
if [[ -f /usr/share/doc/python3.10/copyright ]]; then
    cp /usr/share/doc/python3.10/copyright "$notices/Python-LICENSE.txt"
fi
qt_version=$("$python" -c 'from PySide6.QtCore import qVersion; print(qVersion())')
qt_series=$(printf '%s' "$qt_version" | cut -d. -f1,2)
pyside_version=$("$python" -c 'import PySide6; print(PySide6.__version__)')
cat > "$notices/Sources.txt" <<EOF
Thunder Viewer is MIT licensed. Build source is in Thunder-Viewer-Source.zip.
PySide6 Essentials and Shiboken $pyside_version and Qt $qt_version are used under LGPLv3.
PySide6 and Shiboken source: https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-$pyside_version-src/
Qt source: https://download.qt.io/archive/qt/$qt_series/$qt_version/single/
cloudflared source: https://github.com/cloudflare/cloudflared/tree/$cloudflared_version
WarThunder 2.4.0 source: https://github.com/PowerBroker2/WarThunder
The WarThunder rights holder authorized the included MIT notice.
EOF
"$python" -m pip freeze > "$notices/Build-environment.txt"
"$python" - "$repo" "$app" "$notices" <<'PY'
import shutil
import sys
from importlib.metadata import distributions
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

repo, app, notices = (Path(arg) for arg in sys.argv[1:])
for distribution in distributions():
    for file in distribution.files or ():
        if not any(part.endswith(".dist-info") for part in file.parts):
            continue
        if not file.name.upper().startswith(("LICENSE", "NOTICE", "COPYING")):
            continue
        original = distribution.locate_file(file)
        if original.is_file():
            destination = notices / file
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(original, destination)

with ZipFile(app / "Thunder-Viewer-Source.zip", "w", ZIP_DEFLATED) as output:
    for name in ("README.md", "LICENSE", "docs/logo.png", "docs/dashboard.png",
                 "docs/private-room.png", "docs/relay-hosting.md", "docs/dependency-licenses.md", ".gitattributes"):
        output.write(repo / name, name)
    for folder in ("src", "tests", "licenses"):
        for file in sorted((repo / folder).rglob("*")):
            relative = file.relative_to(repo)
            if set(relative.parts) & {"__pycache__", "logs", "build", "dist", ".venv"}:
                continue
            if file.is_file() and file.suffix in {".py", ".ui", ".bat", ".ps1", ".sh", ".spec", ".xml", ".txt"}:
                output.write(file, relative.as_posix())
PY

cat > "$deb/DEBIAN/control" <<EOF
Package: thunder-viewer
Version: $version
Section: games
Priority: optional
Architecture: amd64
Maintainer: PowerBroker2
Depends: libc6 (>= 2.35), libegl1, libgl1, libglib2.0-0, libdbus-1-3, libfontconfig1, libxkbcommon-x11-0, libxcb-cursor0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-render-util0, libxcb-xinerama0, libxcb-randr0, libxcb-shape0, libxcb-shm0, libxcb-sync1, libxcb-xfixes0, libxcb-xkb1
Homepage: https://github.com/PowerBroker2/Thunder_Viewer
Description: War Thunder telemetry recorder and encrypted squad viewer
 Record ACMI tracks, share live telemetry in private rooms, and send
 telemetry to compatible serial devices.
EOF
cat > "$deb/usr/bin/thunder-viewer" <<'EOF'
#!/bin/sh
exec '/opt/thunder-viewer/Thunder Viewer' "$@"
EOF
chmod 755 "$deb/usr/bin/thunder-viewer"
cat > "$deb/usr/share/applications/thunder-viewer.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Thunder Viewer
Comment=Record and share War Thunder telemetry
Exec=thunder-viewer
Icon=thunder-viewer
Terminal=false
Categories=Game;
EOF
cp "$repo/docs/logo.png" "$deb/usr/share/icons/hicolor/256x256/apps/thunder-viewer.png"
mkdir -p "$repo/dist"
dpkg-deb --root-owner-group --build "$deb" "$repo/dist/$name"
(cd "$repo/dist" && sha256sum "$name" > "$name.sha256")
