Rill in brief. Every key is listed in [KEYS.md](KEYS.md), the names of the parts in [TERMS.md](TERMS.md), the themes in [THEMES.md](THEMES.md).

# Features

The Windows installer is rill-setup-28.exe and the portable executable rill-portable-28.exe.

- The cascade in three directions (another cascade in the tab: one above another for left to right, side by side for top to bottom). Columns keep one width; the edge after a column drags. Open folders along the path carry one mark (soft band, highlight or edge bar).
- Screenshots of the new windows (Z: drive, no names): [filter](screenshots/new30/filter.png), [information panel](screenshots/new30/information.png), [selection mode](screenshots/new30/selection.png), [search inside files](screenshots/new30/search-inside.png), [Settings > Feature](screenshots/new30/feature-limit.png), [Settings > Key](screenshots/new30/keys.png).
- Filter bar (Ctrl+I) above the list: plain, wildcard or regular expression, with a case switch; the strip turns red for an expression that is not valid; Esc shows everything again.
- Location bar: typing offers the folders under the typed path (rill/location.py); Ctrl+L enters the bar and, pressed again, goes back to the list.
- Selection mode with check boxes (Ctrl+Space): a box at the icon's corner shows what is chosen; boxes show on hover, always or never (Settings > Selection).
- Undo and Redo of rename, move, copy, new folder, delete, extraction and compression, as many steps as Settings > Limit allows; the history may be kept across restarts.
- KDE service menus under More options (the same files Dolphin reads; run without a shell), and Settings > Key: a key of one's own for any command or service-menu action, clashes shown.
- Information panel (F11) beside the list: large preview, type, size, dates, picture size, archive members, a checksum on request.
- Search inside files (Ctrl+Shift+F): by file type, inside archives through temporary expansion, with skip lists and saved searches.
- Automatic rules: compress, expand, seal or hide what a copy brings; archives as folders; Splitting into parts and Merging parts with checksums.
- Drag a window by its title bar over another and hold: it joins that window's tabs after a delay the theme sets.
- System notices of transfers: those over the network by default, local ones on request.
- Transfer queue with priority and a limit at once, optionally served on a local socket to a clipboard manager; links looked at before they are downloaded.
- Every timing is a setting with the theme's own default (Settings > Timing).
- Choosing many by Ctrl, Shift, Ctrl+A, arrows and check boxes; a label at the pointer while dragging says what dropping will do.
- Tabs and windows as in a web browser: reopen closed ones, the last session at start (Settings > Behavior).
- Private window (File > New private window): it keeps no Recent and no history, strips the metadata of what it copies (pictures, Office files, PDF, sound), gives its copies the dates chosen in Settings (unspecified, fixed, random, the time of the copy, or the original time), deletes for good, closes by itself after a time open or unused, and wears its theme inside out with a violet band.
<!-- edition: remote -->
- Remote locations over SFTP (File > Remote connection, or an `sftp://user@host/folder` address): a remote folder opens in a tab with a mark in its name and the title, and a band and a faint picture behind the list. Upload by drop or paste, download to a folder or the other tab, open a file (a temporary copy, uploaded again on saving after a question), rename, delete (always asked), make a folder; copies queue, and each is a row of the tab's status line with the server's mark, a bar, speed, Cancel and how many wait. Each saved location keeps its advanced options (port, user, key file, timeout, keep-alive, compression, host-key policy, jump host); a password is kept only in the system keyring, a host key is asked about once and a changed one is refused.
<!-- edition: end -->
- Right-click menus with one common set (Opening, Opening with, Opening in new tab, Opening in terminal, Cutting, Copying, Pasting, Copying path, Showing in Explorer or the file manager, Renaming, Moving to Recycle Bin, Properties), each with its key where it has one.
- Address bar of crumbs, a chevron after each listing its folder; a chosen file shows its folder (right-click: Show file name).
- Several items chosen at once: Shift+click a range, Ctrl+click a file, Ctrl+A or Search's Choose shown, or right-click Choose (its group, up to here, from here on, by badge, bookmarked or not, matching a pattern, Invert); Esc clears. Nothing is chosen unasked. The status line counts what is chosen by type (1 PDF file; 2 files (1 PDF, 1 PNG)), names only when asked.
- Copy, move and duplicate in the background, each row naming the file and the folders from and to, with speed, Pause and Cancel; drag the grip for more rows, or double-click it for a window of its own. A name taken is one question (Replace, Skip, Keep both, each also for all). Duplicate names follow a pattern (name (2), name - copy, or a custom pattern). Delete to the recycle bin with undo; Shift+Delete deletes for good; where rights are lacking, it offers to do it again as administrator.
- Search by name (contains, starts with, wildcards or a regular expression), size, date, type, checksum and bookmark; Renaming (Ctrl+F2) many at once with the same matching; Sorting and Grouping by name, date, size, type, bookmark or a pattern (a regular expression whose first bracketed part decides, numbers in number order).
- Preview (Space) of pictures, text and every page of a PDF; Compress (zip, tar, tar.gz, tar.xz, tar.bz2), Checksum (SHA-256, SHA-512, SHA-1, MD5; of several files at once, or compared with an expected one).
- Place pane: Library, Bookmark (groups and bookmarks with badges: a shape with a solid, gradient or rainbow fill, a color, or an emoji; several on one; shared by every window), Recent (this window's, as in a web browser, or every window's; the parent in gray where two folders have the same name), Disk Drive (fill bar, Eject) and Window (other programs; a click brings one up). Each section can be folded to its heading, resized, moved out into a pane of its own, or closed; hovering a place tells what is in it and when it changed.
- Terminal pane (Ctrl+`) in the folder shown; Windows' own menu entries from other programs under More options.
- Themes: Basic Light, Basic Dark, Retro Light, Retro Dark, Neon, Glass, Marble, Iceberg, Ruby, Panda, Peacock, Temple; each with a Variant (Compact, Regular, Spacious) and a Look (font, colors, chevron color, transparency) on top. Progress bars as bar, ring or hourglass, gradient or rainbow, with effects.
- Settings > Mouse pairs each gesture (double, middle, Ctrl and Alt click, the back and forward buttons, Ctrl+wheel) with an action. Settings live in a plain YAML file (Settings > Configuration file); Settings > Reset... starts afresh (the old files kept aside). Pictures show as thumbnails.
