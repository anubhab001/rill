# Packaging

The Linux files are built in containers with podman, one edition at a time (public or remote).

- Source of an edition: `python scripts/make_edition.py public` (or `remote`), then `packaging/` copied into the folder it makes.
- amd64: `sh packaging/build-linux.sh EDITION SOURCE OUT amd64` makes the `.deb` and the AppImage on Ubuntu 22.04; `sh packaging/build-rpm.sh EDITION VERSION OUT amd64` makes the `.rpm` on Fedora from the folder the first step left in OUT.
- arm64: the same two scripts with `arm64` as the last argument, in `linux/arm64` containers. The host runs them through qemu-user (the packages `qemu-user-static` and `binfmt-support`, with `/proc/sys/fs/binfmt_misc/qemu-aarch64` registered). The arm64 wheels of PySide6 need glibc 2.39, so that build is made on Ubuntu 24.04 and runs on systems with glibc 2.39 or later (Ubuntu 24.04, Fedora 40).
- The scripts name containers for `linux/amd64` explicitly, as a host that has pulled an arm64 image would otherwise start it.
- A package is tried in a fresh container of its target system: `rill --version`, then `rill --self-test FILE` with `QT_QPA_PLATFORM=offscreen`, and the window started off screen for a few seconds.
