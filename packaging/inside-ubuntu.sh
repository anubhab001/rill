#!/bin/sh
# Runs inside the Ubuntu 22.04 container: the folder build and the .deb and AppImage.
set -eu
if [ "$DEBARCH" = arm64 ]; then MACH=aarch64; else MACH=x86_64; fi
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3 python3-venv python3-pip binutils file curl squashfs-tools libgl1 libegl1 libxkbcommon0 libfontconfig1 libdbus-1-3 libglib2.0-0 > /dev/null
cp -r /src /work && cd /work
python3 -m venv /venv
/venv/bin/pip install -q --upgrade pip
/venv/bin/pip install -q -r requirements.txt pyinstaller
cp packaging/rill-linux.spec . && /venv/bin/pyinstaller --noconfirm --clean --distpath /dist --workpath /build rill-linux.spec
version=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' rill/__init__.py)
if [ "$EDITION" = remote ]; then pkg=rill-remote; conflicts="Conflicts: rill
Replaces: rill"; else pkg=rill; conflicts="Conflicts: rill-remote"; fi
# The .deb
root=/debroot; mkdir -p $root/opt/rill $root/usr/bin $root/usr/share/applications $root/usr/share/icons/hicolor/256x256/apps $root/DEBIAN
cp -r /dist/rill/. $root/opt/rill/
ln -s ../../opt/rill/rill $root/usr/bin/rill
cp packaging/rill.desktop $root/usr/share/applications/rill.desktop
cp rill/assets/logo.png $root/usr/share/icons/hicolor/256x256/apps/rill.png
size=$(du -sk $root | cut -f1)
cat > $root/DEBIAN/control <<CTL
Package: $pkg
Version: $version
Section: utils
Priority: optional
Architecture: $DEBARCH
Installed-Size: $size
Depends: libgl1, libegl1, libxkbcommon0, libxkbcommon-x11-0, libfontconfig1, libdbus-1-3, libglib2.0-0, libxcb-cursor0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-randr0, libxcb-render-util0, libxcb-shape0, libxcb-xinerama0, libxcb-xkb1
$conflicts
Maintainer: Rill <noreply@users.noreply.github.com>
Homepage: https://github.com/anubhab001/rill
Description: File browser built around the cascade
 Each folder opens beside the last (Miller columns), with tabs, branches and a pane of places.
CTL
dpkg-deb --build --root-owner-group -Zxz $root /out/${pkg}_${version}_${DEBARCH}.deb > /dev/null
# The AppImage
app=/AppDir; mkdir -p $app/usr; cp -r /dist/rill $app/usr/bin
cp packaging/rill.desktop $app/rill.desktop; cp rill/assets/logo.png $app/rill.png
printf '#!/bin/sh\nexec "$(dirname "$(readlink -f "$0")")/usr/bin/rill" "$@"\n' > $app/AppRun; chmod +x $app/AppRun
curl -fsSL -o /appimagetool https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-$MACH.AppImage
chmod +x /appimagetool
RT=""
if [ "$MACH" = aarch64 ]; then
  curl -fsSL --retry 6 --retry-delay 3 -o /runtime https://github.com/AppImage/type2-runtime/releases/download/continuous/runtime-aarch64
  RT="--runtime-file /runtime"
  # Under qemu-user the kernel matches an ELF by its magic, and the AppImage mark in the header (bytes 8 to 10) stops that: it is cleared in the tool, and put back in the file made.
  printf '\000\000\000' | dd of=/appimagetool bs=1 seek=8 conv=notrunc 2>/dev/null
fi
ARCH=$MACH /appimagetool --appimage-extract-and-run $RT $app /out/${pkg}-${version}-$MACH.AppImage > /dev/null 2>&1 || echo "AppImage failed"
if [ "$MACH" = aarch64 ] && [ -f /out/${pkg}-${version}-$MACH.AppImage ]; then
  printf 'AI\002' | dd of=/out/${pkg}-${version}-$MACH.AppImage bs=1 seek=8 conv=notrunc 2>/dev/null
fi
# The folder for the .rpm step
mkdir -p /out/tree && cp -r /dist/rill /out/tree/rill && cp packaging/rill.desktop /out/tree/ && cp rill/assets/logo.png /out/tree/rill.png
echo done
