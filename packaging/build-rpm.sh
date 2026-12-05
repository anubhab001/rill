#!/bin/sh
# Builds the .rpm of one edition inside a Fedora container from the folder build/linux/tree made by build-linux.sh.
#   sh packaging/build-rpm.sh public|remote VERSION OUTPUT_FOLDER
set -eu
edition=$1; version=$2; out=$(cd "$3" && pwd)
podman run --rm -v "$out":/out -e EDITION="$edition" -e VERSION="$version" registry.fedoraproject.org/fedora:latest sh -c '
set -eu
dnf install -y -q rpm-build > /dev/null
if [ "$EDITION" = remote ]; then pkg=rill-remote; extra="Conflicts: rill
Obsoletes: rill
Provides: rill"; else pkg=rill; extra="Conflicts: rill-remote"; fi
cat > /spec <<SPEC
%global debug_package %{nil}
%global __strip /bin/true
%global __brp_mangle_shebangs /bin/true
%global _build_id_links none
%global __requires_exclude ^lib.*\.so.*\$
%global __provides_exclude_from ^/opt/rill/.*\$
Name: $pkg
Version: $VERSION
Release: 1
Summary: File browser built around the cascade
License: MIT
URL: https://github.com/anubhab001/rill
BuildArch: x86_64
AutoReqProv: no
Requires: mesa-libGL, mesa-libEGL, libxkbcommon, libxkbcommon-x11, fontconfig, dbus-libs, glib2, xcb-util-cursor, xcb-util-wm, xcb-util-image, xcb-util-keysyms, xcb-util-renderutil
$extra
%description
Each folder opens beside the last (Miller columns), with tabs, branches and a pane of places.
%install
mkdir -p %{buildroot}/opt/rill %{buildroot}/usr/bin %{buildroot}/usr/share/applications %{buildroot}/usr/share/icons/hicolor/256x256/apps
cp -r /out/tree/rill/. %{buildroot}/opt/rill/
ln -s ../../opt/rill/rill %{buildroot}/usr/bin/rill
cp /out/tree/rill.desktop %{buildroot}/usr/share/applications/rill.desktop
cp /out/tree/rill.png %{buildroot}/usr/share/icons/hicolor/256x256/apps/rill.png
%files
/opt/rill
/usr/bin/rill
/usr/share/applications/rill.desktop
/usr/share/icons/hicolor/256x256/apps/rill.png
SPEC
rpmbuild -bb --quiet --define "_rpmdir /out" /spec
'
