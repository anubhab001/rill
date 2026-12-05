# Changelog

## 27 (2026-12-05)
- rill --version prints the version; the version in the package follows pyproject.toml (27).
- README cut to what Rill is, installation per platform, five lines of use and the license; the list of features is docs/FEATURES.md. The manual leaves out the private part in an edition without it (markers in the TeX files).
- A copy of the source for publishing (scripts/make_release_source.py): the private part resolved away, the remote part kept; the installer script (scripts/make_installer.py) is part of the tree.
- Thumbnails in the background: Qt asks the icon provider for every file of a folder it lists, and the provider decoded each picture on the main thread, so a folder of many pictures held the window. Now the provider answers with a thumbnail only when it is made; the list asks for the rows it draws and eight below, a worker thread decodes pictures and text pages (a PDF's first page is drawn on the main thread, one per turn), and the plain icon shows until the thumbnail arrives. Kept by path, size and time in memory, and for pictures in a cache folder of the user (newest 4000); what was asked for and not begun is dropped when the folder changes.
  Measured on 469 JPEG files of 1600 by 1200 (laptop, off screen, same folder before and after): first paint of the window 2.48 s to 0.54 s; a scroll to the last row paints at once (0.09 to 0.13 s) with plain icons, and its thumbnails are in after 1.0 s the first time and 0.2 s from the cache (before, all were made in the first 2.5 s).
- A drive's fill bar in the Place pane showed a clipped number; a bar too thin for a number has none.
- Place headings follow a change of language at once.
- Test: tests/test_thumbs.py (the list paints before the thumbnails are done; Qt's call for every file makes none; cancel and cache).
