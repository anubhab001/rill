#!/bin/sh
# Writes the apt repository and the dnf repository of the packages, signed, into SITE (the folder served from GitHub Pages).
#   sh packaging/make-repos.sh PACKAGES SECRET_KEY SITE [NAME]
# PACKAGES holds the .deb and .rpm files, SECRET_KEY is the armored secret key of the release (not part of the public repository). NAME (default packages) names the repository: <NAME>-archive-keyring.gpg, <NAME>.repo and the address https://anubhab001.github.io/<NAME>.
set -eu
pk=$(cd "$1" && pwd); key=$(cd "$(dirname "$2")" && pwd)/$(basename "$2"); site=$(mkdir -p "$3" && cd "$3" && pwd); name=${4:-packages}
podman run --rm -v "$pk":/pk:ro -v "$key":/key.asc:ro -v "$site":/site -e NAME="$name" docker.io/library/ubuntu:24.04 sh -c '
set -eu
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq && apt-get install -y -qq apt-utils gnupg > /dev/null
export GNUPGHOME=/gpg; mkdir -m 700 /gpg
gpg --batch --import /key.asc 2>/dev/null
mkdir -p /site/apt/pool/main /site/apt/dists/stable/main/binary-amd64
cp /pk/*.deb /site/apt/pool/main/
cd /site/apt
apt-ftparchive packages pool > dists/stable/main/binary-amd64/Packages
gzip -9kf dists/stable/main/binary-amd64/Packages
apt-ftparchive -o APT::FTPArchive::Release::Origin=anubhab001 -o APT::FTPArchive::Release::Label=anubhab001 -o APT::FTPArchive::Release::Suite=stable -o APT::FTPArchive::Release::Codename=stable -o APT::FTPArchive::Release::Architectures=amd64 -o APT::FTPArchive::Release::Components=main release dists/stable > dists/stable/Release
gpg --batch --yes --armor --detach-sign -o dists/stable/Release.gpg dists/stable/Release
gpg --batch --yes --clearsign -o dists/stable/InRelease dists/stable/Release
gpg --export "Rill release key" > /site/$NAME-archive-keyring.gpg
gpg --armor --export "Rill release key" > /site/$NAME-archive-keyring.asc
'
podman run --rm -v "$pk":/pk:ro -v "$key":/key.asc:ro -v "$site":/site -e NAME="$name" registry.fedoraproject.org/fedora:latest sh -c '
set -eu
dnf install -y -q createrepo_c rpm-sign gnupg2 > /dev/null
export GNUPGHOME=/gpg; mkdir -m 700 /gpg
gpg --batch --import /key.asc 2>/dev/null
mkdir -p /site/rpm
cp /pk/*.rpm /site/rpm/
rpmsign --define "_gpg_name Rill release key" --define "_gpg_path /gpg" --addsign /site/rpm/*.rpm > /dev/null
createrepo_c -q /site/rpm
gpg --batch --yes --armor --detach-sign -o /site/rpm/repodata/repomd.xml.asc /site/rpm/repodata/repomd.xml
cat > /site/$NAME.repo <<REPO
[$NAME]
name=anubhab001 packages
baseurl=https://anubhab001.github.io/$NAME/rpm
enabled=1
gpgcheck=1
repo_gpgcheck=1
gpgkey=https://anubhab001.github.io/$NAME/$NAME-archive-keyring.asc
REPO
'
