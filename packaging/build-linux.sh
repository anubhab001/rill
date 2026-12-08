#!/bin/sh
# Builds the Linux packages of one edition inside a container of Ubuntu 22.04 (the oldest glibc the packages must run on).
#   sh packaging/build-linux.sh public|remote SOURCE_FOLDER OUTPUT_FOLDER [amd64|arm64]
# SOURCE_FOLDER is the source of the edition (python scripts/make_edition.py EDITION); the .deb, .rpm and AppImage land in OUTPUT_FOLDER.
set -eu
edition=$1; src=$(cd "$2" && pwd); out=$(mkdir -p "$3" && cd "$3" && pwd); arch=${4:-amd64}
# The arm64 wheels of PySide6 need glibc 2.39, so that build is made on Ubuntu 24.04 (under qemu-user, through binfmt); the amd64 one on 22.04.
if [ "$arch" = arm64 ]; then image=ubuntu:24.04; else image=ubuntu:22.04; fi
podman run --rm --platform linux/$arch -v "$src":/src:ro -v "$out":/out -v "$(cd "$(dirname "$0")" && pwd)":/pk:ro -e EDITION="$edition" -e DEBARCH="$arch" docker.io/library/$image sh /pk/inside-ubuntu.sh
