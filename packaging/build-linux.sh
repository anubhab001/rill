#!/bin/sh
# Builds the Linux packages of one edition inside a container of Ubuntu 22.04 (the oldest glibc the packages must run on).
#   sh packaging/build-linux.sh public|remote SOURCE_FOLDER OUTPUT_FOLDER
# SOURCE_FOLDER is the source of the edition (python scripts/make_edition.py EDITION); the .deb, .rpm and AppImage land in OUTPUT_FOLDER.
set -eu
edition=$1; src=$(cd "$2" && pwd); out=$(mkdir -p "$3" && cd "$3" && pwd)
podman run --rm -v "$src":/src:ro -v "$out":/out -v "$(cd "$(dirname "$0")" && pwd)":/pk:ro -e EDITION="$edition" docker.io/library/ubuntu:22.04 sh /pk/inside-ubuntu.sh
