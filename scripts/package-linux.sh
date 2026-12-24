#!/bin/bash
# Build .deb, .rpm and .AppImage packages for one DefCode edition.
#
# Usage: package-linux.sh EDITION VERSION OUT_DIR MAIN_BINARY [EXTRA_BINARY]
#   EDITION  gui | full | lite
#   MAIN_BINARY   the compiled main program (installed under its edition command name)
#   EXTRA_BINARY  optional second program (the GUI edition ships defcode-pet)
#
# Needs: dpkg-deb, rpmbuild, mksquashfs (squashfs-tools), curl (to fetch appimagetool).
set -euo pipefail

EDITION="${1:?edition (gui|full|lite)}"
VERSION="${2:?version}"
OUT_DIR="${3:?output directory}"
MAIN_BIN="${4:?main binary}"
EXTRA_BIN="${5:-}"

ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
ICON="$ROOT/assets/defcode-icon-256.png"
URL="https://github.com/larpewryipewr/defcode"

case "$EDITION" in
  gui)
    PKG=defcode-gui; LABEL=GUI; CMD=defcode-desktop; TERMINAL=false
    SUMMARY="Helium Code GUI - native desktop assistant"
    DEB_DEPENDS="libc6, libxkbcommon0, libgl1"
    RPM_REQUIRES="libxkbcommon mesa-libGL"
    DEB_RECOMMENDS="defcode-lite"
    ;;
  full)
    PKG=defcode-full; LABEL=Full; CMD=defcode-rs; TERMINAL=true
    SUMMARY="Helium Code Full - Rust terminal client"
    DEB_DEPENDS="libc6"
    RPM_REQUIRES=""
    DEB_RECOMMENDS="defcode-lite"
    ;;
  lite)
    PKG=defcode-lite; LABEL=Lite; CMD=defcode; TERMINAL=true
    SUMMARY="Helium Code Lite - Python CLI engine"
    DEB_DEPENDS="libc6"
    RPM_REQUIRES=""
    DEB_RECOMMENDS=""
    ;;
  *) echo "unknown edition: $EDITION" >&2; exit 2 ;;
esac

DESC="Helium Code $LABEL is part of the Helium Code AI coding assistant."
BASE="DefCode-$LABEL-$VERSION"
mkdir -p "$OUT_DIR"
OUT_DIR="$(CDPATH= cd -- "$OUT_DIR" && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

desktop_entry() { # $1 = Exec command
  cat <<DESKTOP
[Desktop Entry]
Type=Application
Name=Helium Code $LABEL
Comment=$SUMMARY
Exec=$1
Icon=$PKG
Terminal=$TERMINAL
Categories=Development;Utility;
DESKTOP
}

# ---- staged filesystem tree shared by .deb and .rpm -------------------------
STAGE="$WORK/stage"
install -d "$STAGE/usr/bin" "$STAGE/usr/share/applications" \
  "$STAGE/usr/share/icons/hicolor/256x256/apps"
install -m 755 "$MAIN_BIN" "$STAGE/usr/bin/$CMD"
FILES="/usr/bin/$CMD"
if [ -n "$EXTRA_BIN" ]; then
  install -m 755 "$EXTRA_BIN" "$STAGE/usr/bin/defcode-pet"
  FILES="$FILES
/usr/bin/defcode-pet"
fi
desktop_entry "$CMD" > "$STAGE/usr/share/applications/$PKG.desktop"
chmod 644 "$STAGE/usr/share/applications/$PKG.desktop"
install -m 644 "$ICON" "$STAGE/usr/share/icons/hicolor/256x256/apps/$PKG.png"
FILES="$FILES
/usr/share/applications/$PKG.desktop
/usr/share/icons/hicolor/256x256/apps/$PKG.png"

# ---- .deb -------------------------------------------------------------------
DEB_ROOT="$WORK/deb"
mkdir -p "$DEB_ROOT"
cp -a "$STAGE/." "$DEB_ROOT/"
install -d "$DEB_ROOT/DEBIAN"
SIZE_KB=$(du -sk "$STAGE" | cut -f1)
{
  echo "Package: $PKG"
  echo "Version: $VERSION-1"
  echo "Section: utils"
  echo "Priority: optional"
  echo "Architecture: amd64"
  echo "Maintainer: DefCode contributors <noreply@github.com>"
  echo "Installed-Size: $SIZE_KB"
  echo "Depends: $DEB_DEPENDS"
  [ -n "$DEB_RECOMMENDS" ] && echo "Recommends: $DEB_RECOMMENDS"
  echo "Homepage: $URL"
  echo "Description: $SUMMARY"
  echo " $DESC"
} > "$DEB_ROOT/DEBIAN/control"
DEB_FILE="$OUT_DIR/$BASE-amd64.deb"
dpkg-deb --root-owner-group -Zxz --build "$DEB_ROOT" "$DEB_FILE" >/dev/null

# ---- .rpm -------------------------------------------------------------------
RPM_TOP="$WORK/rpm"
mkdir -p "$RPM_TOP"/{BUILD,RPMS,SPECS,SRPMS,BUILDROOT}
{
  echo "Name: $PKG"
  echo "Version: $VERSION"
  echo "Release: 1"
  echo "Summary: $SUMMARY"
  echo "License: MIT"
  echo "URL: $URL"
  echo "BuildArch: x86_64"
  echo "AutoReqProv: no"
  [ -n "$RPM_REQUIRES" ] && echo "Requires: $RPM_REQUIRES"
  cat <<'SPEC'

# The binaries are prebuilt (PyInstaller / Rust): never strip or post-process them.
%global debug_package %{nil}
%global __os_install_post %{nil}
%global _build_id_links none
%define _binary_payload w9.gzdio

%description
SPEC
  echo "$DESC"
  cat <<'SPEC'

%prep
%build
%install
mkdir -p %{buildroot}
cp -a %{stage}/. %{buildroot}/

%files
%defattr(-,root,root,-)
SPEC
  echo "$FILES"
} > "$RPM_TOP/SPECS/$PKG.spec"
if ! rpmbuild -bb "$RPM_TOP/SPECS/$PKG.spec" \
  --define "_topdir $RPM_TOP" \
  --define "stage $STAGE" \
  --define "_rpmfilename %%{NAME}.rpm" >"$WORK/rpmbuild.log" 2>&1; then
  cat "$WORK/rpmbuild.log" >&2
  exit 1
fi
cp "$RPM_TOP/RPMS/$PKG.rpm" "$OUT_DIR/$BASE-x86_64.rpm"

# ---- .AppImage --------------------------------------------------------------
APPDIR="$WORK/$PKG.AppDir"
install -d "$APPDIR/usr/bin"
install -m 755 "$MAIN_BIN" "$APPDIR/usr/bin/$CMD"
[ -n "$EXTRA_BIN" ] && install -m 755 "$EXTRA_BIN" "$APPDIR/usr/bin/defcode-pet"
desktop_entry "$CMD" > "$APPDIR/$PKG.desktop"
cp "$ICON" "$APPDIR/$PKG.png"
cp "$ICON" "$APPDIR/.DirIcon"
cat > "$APPDIR/AppRun" <<APPRUN
#!/bin/sh
HERE="\$(dirname "\$(readlink -f "\$0")")"
exec "\$HERE/usr/bin/$CMD" "\$@"
APPRUN
chmod 755 "$APPDIR/AppRun"

TOOL="${APPIMAGETOOL:-}"
if [ -z "$TOOL" ]; then
  TOOL="$WORK/appimagetool"
  curl -fsSL --retry 3 -o "$TOOL" \
    "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"
  chmod +x "$TOOL"
fi
APPIMAGE_FILE="$OUT_DIR/$BASE-x86_64.AppImage"
# APPIMAGE_EXTRACT_AND_RUN lets appimagetool run on machines without FUSE (CI, containers).
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$TOOL" --no-appstream "$APPDIR" "$APPIMAGE_FILE" >/dev/null 2>&1 \
  || { echo "appimagetool failed" >&2; ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$TOOL" --no-appstream "$APPDIR" "$APPIMAGE_FILE"; exit 1; }
chmod 755 "$APPIMAGE_FILE"

# ---- verify: the packaged program must be byte-identical to the input ------
CHECK="$WORK/check"
mkdir -p "$CHECK/deb" "$CHECK/rpm"
dpkg-deb -x "$DEB_FILE" "$CHECK/deb"
cmp "$MAIN_BIN" "$CHECK/deb/usr/bin/$CMD"
if command -v rpm2archive >/dev/null 2>&1; then
  # rpm2archive handles 64-bit file sizes; rpm2cpio can refuse such packages.
  rpm2archive - < "$OUT_DIR/$BASE-x86_64.rpm" | tar -xzf - -C "$CHECK/rpm"
else
  ( cd "$CHECK/rpm" && rpm2cpio "$OUT_DIR/$BASE-x86_64.rpm" | cpio -idm --quiet )
fi
cmp "$MAIN_BIN" "$CHECK/rpm/usr/bin/$CMD"
[ -x "$CHECK/rpm/usr/bin/$CMD" ]
mkdir -p "$CHECK/appimage"
(cd "$CHECK/appimage" && "$APPIMAGE_FILE" --appimage-extract >/dev/null)
cmp "$MAIN_BIN" "$CHECK/appimage/squashfs-root/usr/bin/$CMD"
if [ -n "$EXTRA_BIN" ]; then
  cmp "$EXTRA_BIN" "$CHECK/deb/usr/bin/defcode-pet"
  cmp "$EXTRA_BIN" "$CHECK/rpm/usr/bin/defcode-pet"
  cmp "$EXTRA_BIN" "$CHECK/appimage/squashfs-root/usr/bin/defcode-pet"
fi
echo "built: $(basename "$DEB_FILE") $(basename "$OUT_DIR/$BASE-x86_64.rpm") $(basename "$APPIMAGE_FILE")"
