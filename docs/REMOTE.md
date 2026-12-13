# Remote

A remote location is a folder on another machine, reached over SFTP (SSH). It opens in a tab or in a window of its own, as the user chooses (Settings > Layout > Remote > Opens in, and a second button in the connection window for the other one), and files move between the two by drag and drop, copy and paste, or the From and To buttons. This part describes the design and what is built; the choices that remain are listed at the end.

## Scope

- SFTP over SSH first, through paramiko. The system `ssh` is not used, so Windows needs nothing installed.
- WebDAV and SMB later, behind the same connection interface (`list`, `stat`, `read`, `write`, `rename`, `remove`, `mkdir`). FTP only if it turns out cheap; it is not planned.
- One connection per saved location, shared by every tab that shows it.

## Using it

- File > Remote connection... opens a list of saved locations with Connect, Edit and Remove, and a quick-connect field that takes `user@host`, `user@host:port/path` or `sftp://user@host:port/path`. The address bar takes the same `sftp://` addresses.
- A host named in the user's `~/.ssh/config` is taken by its alias (user, port, key file and proxy are read from there).
- A remote tab shows its folder as a list with name, size and date. Its title carries the host (`host: folder`) and a small mark, so a remote tab is told from a local one at a glance. The tab shows the connection (connecting, online, offline) and a Disconnect or Retry button.
- Double click opens a folder; a file is opened as described below. Up, Back, Forward, the address bar and the bookmarks work as in a local tab. A remote folder can be bookmarked; the bookmark is the `sftp://` address.
- Copy and paste, drag and drop, and the From and To buttons move items between a local tab and a remote tab, and between two remote tabs (through this machine). A copy shows in the tab's own bar: bytes done, speed and Cancel; several queue. A cancelled upload or download leaves no half-file behind unless Resume is asked for.
- New folder, Rename and Delete work in a remote tab. Delete on a remote machine is permanent, so it always asks first (default: Cancel), and says so.
- Open on a remote file downloads it to a temporary copy, opens that with the system's program and watches it. When the copy is saved, the file is uploaded again after a question (Upload changes, Keep local copy, Discard). The question is asked once per file, and the choice can be made lasting in Settings.
- A host named in `~/.ssh/config` is offered as a list in the connection window; one choice fills the form from its entry. A transfer that loses the connection reconnects (up to three times) and goes on from where the file stopped.
- Keys in a remote tab: Enter opens, Backspace and Alt+Left go back, Alt+Right goes forward, Alt+Up goes up, F5 refreshes, F2 renames, Delete deletes (after a question), Ctrl+V uploads what is on the clipboard, Ctrl+Shift+N makes a folder, Ctrl+Shift+U uploads and Ctrl+Shift+D downloads (each with a chooser).
- Hidden files follow View > Show > Hidden item.

## Credentials

- Order tried: the ssh-agent (or Pageant on Windows), the key file named in the saved location or in `~/.ssh/config`, the default keys (`id_ed25519`, `id_rsa`), then a password.
- A password or a key passphrase is never written to the settings file. It is kept in the system's keyring (Windows Credential Manager, macOS Keychain, Secret Service) only when Remember is ticked, and asked for otherwise. Without a usable keyring nothing is remembered and the password is asked for each time; Rill says so.
- The saved locations file (`remote.json` beside the settings) holds name, host, port, user, key file, start folder and nothing secret.
- A private window (where it exists) never remembers a password and never writes a location.

## Host keys

- Known hosts are kept in Rill's own file beside the settings, and the user's `~/.ssh/known_hosts` is read as well (never written).
- On the first connection to a host the fingerprint (SHA256) is shown with the host name and the question: Trust and continue, or Cancel. Trusting writes it to Rill's file.
- A changed key is refused with a plain warning that names the old and the new fingerprint, and no one-click override: the entry has to be removed in Remote connection first (Forget host key).

## Key exchange

- Paramiko 5.1 or later is required; it prefers the post-quantum exchange `mlkem768x25519-sha256`. After connecting, Rill reads the exchange agreed on. A classical one gives one sentence in the status line and in the tooltip of the remote mark: "This server offers no post-quantum key exchange; recorded traffic could be decrypted later." A saved location may set Require post-quantum key exchange (off by default), and then such a server is refused.

## Time, errors and reconnecting

- Connection timeout 15 seconds, and a keep-alive every 30 seconds; both adjustable in Settings.
- Every call to the server runs in a worker thread; the window never waits for the network. A list that takes long shows Loading in the tab.
- A lost connection (reset, timeout, server gone) shows in the tab as Offline with the reason in plain words (for example "The server did not answer in 15 seconds"; "The password was not accepted"; "The host key changed"), not as a Python message. The tab keeps its last listing, greyed. Retry, or any action on the tab, reconnects (up to three attempts, one second apart, then it stops and says so).
- A transfer that loses its connection stops and says how much arrived; Resume (offered for uploads and downloads of a single file) continues from the size already there, after checking that the size at the other end is the same as before.

## Transfers

- A transfer is a job with a name, a size, a state and Cancel, run by a worker. It shows as a row of the status line of its tab (rill/remote/row.py), beside the rows of copies and moves: the server's mark with its number, what moves, a bar, how far and how fast, Cancel, and "and N waiting" when more are queued; the clipboard's arrow goes up or down with it. A tab without a status line uses its own bar. Copy chunks are 32 KiB (SFTP's usual limit), pipelined; progress is reported per chunk, never per file only.
- Directories are walked first (the number of items and the bytes are counted), then moved item by item. Folder links on a server are not followed; a link to a file is copied as the file.
- Clash: a name that already exists asks as for a local copy: Replace, Skip, Keep both (a name with a number).
- Dates are kept where the target allows it (SFTP sets the modification time after a copy); permissions are kept as far as the target takes them.
- A bandwidth limit per connection is planned (the same word, Speed, as the local copy limit).

## Editions

Remote is an optional part. Each edition holds only its parts: `scripts/make_edition.py` removes the marked code, the translations and the documentation of a part that is not in the edition. A build without remote contains no paramiko and no remote code, and its address bar does not know `sftp://`.

## Marks

A remote tab is told apart from a local one: the tab name and the window title carry a mark (text `(Remote)`, an icon or both; Settings > Layout > Remote), a thin teal band runs across the top of the tab, and a large faint picture of the mark shows behind the list.

A private window with a remote tab shows both marks.

The mark is one picture for tab, window and background: a clipboard with a small square at its bottom right corner, and beside it the number (1 to 99) of the server. Every distinct server has its own number for the session; the same server shows the same number in every tab and window. Where the mark is text, the number follows it (`(Remote) 3`). During a transfer the mark carries the operation, in the set the status line's clipboard uses for local work (`rill/opmark.py`): an arrow up for an upload or a move out, an arrow down for a download, and a cross for a delete; the arrow moves a little in its direction. The clock behind it runs only while something is moving, so a tab at rest costs nothing.

## Windows

- A remote window is a Rill window made for one location: its title carries the mark and the number, its icon is the mark, a teal band runs under its title, and its remote tabs have the faint picture.
- A private window gives a private remote window (both marks).
- Two windows side by side: one local and one remote; two remotes of the same host (they share one connection and one number); two remotes of different hosts (two numbers).
- Drag and drop and copy or move between windows (and between tabs): local to remote and remote to local; remote to remote goes through this machine (a temporary folder) with one progress bar for both halves; on one connection a move is a rename on the server and nothing travels. A drag copies; Shift moves (the source is removed once everything has arrived). Remote items carry a small note (`application/x-rill-remote`) that only Rill reads.
- The same marks show local work: while copies or moves run in a local tab, the clipboard button in the status line shows a down arrow (work coming in) or an up arrow (work going out) in the lower right of the board, moving in the same way. A local delete has no row, so it shows no mark.

## Advanced options

Kept with each saved location: port, user, key file, timeout, keep-alive, compression, host-key policy (ask, or refuse unknown hosts) and a jump host (`user@host:port`, logged in by the agent or a key file). Empty or zero means the value of Settings.

## Built

- `rill/remote/` holds the feature: `address.py` (addresses, saved options), `hostkeys.py`, `secrets.py` (keyring), `store.py` (saved locations), `sftp.py` (the connection, listing, transfers; no Qt), `manager.py` (shared connections), `view.py` (the tab), `dialog.py` (the connection window), `marks.py` (marks, number and the picture), `between.py` (copies between views), `window.py` (what a window does for it, remote windows included); `rill/opmark.py` draws the operation marks for local and remote alike.
- A change to a folder is never lost to a slow answer (an older listing is dropped), a folder slow to come shows Loading, and transfers queue in the order asked.
- Tests run against a small SFTP server started in the test on 127.0.0.1 (paramiko's server side, in a thread), off screen.

## Not yet built

- Resume for a transfer that failed in an earlier session; a bandwidth limit; server-to-server copies that skip this machine; folder thumbnails and previews on a remote tab (names, sizes and dates only); watching a remote folder for changes (a refresh button and a refresh on every action stand in); WebDAV, SMB.

## Choices for the user

1. Remote delete: always ask (as built), or let Rill keep a recycle folder on the server (`~/.rill-bin`).
2. Password remembering: the keyring only (as built); or also an encrypted file when no keyring exists. The first is safer and the second is easier on a bare Linux.
3. A remote location in a tab or in a window: the user's choice (built; see Windows).
4. Whether an opened remote file uploads on save by asking each time (as built) or silently.

## Decisions (2026-11-29)

Chosen by the developer on the user's request, for the user to confirm.

1. Edition names stay public, private, remote and private-remote; files are named `rill-<edition>` (exe, installer, source folder), and the program shows "Rill" with the edition in the About window only.
2. Remote delete always asks, with Cancel as the default. A recycle folder on the server is not used: other programs on the server would not know it, and it fills the user's quota unseen.
3. Remote passwords: the system keyring when it exists. Where none exists, an encrypted file sealed by an app lock (a lock password, or the system's biometric check where available: Windows Hello, Touch ID), never plain text. The encrypted file and the app lock are still to be built.
4. Remote opens in a tab or in a window, the user's choice (Settings > Layout > Remote > Opens in; the connection window has Connect and, beside it, Connect in the other). A tab keeps local and remote folders side by side in one window; windows put two views side by side on the screen, and files move between them by drag. Decided 2026-11-29 on the user's request, replacing "remote stays a tab".
5. Advanced stays a toggle inside the connection window (it opens no window, so its label has no "...").
6. The shared installer script becomes edition-aware (one call per edition, the edition in the installer's name and Start menu entry).

Bengali words for the window setting (to check): Opens in উন্মোচনস্থান, Connect in window উইন্ডোতে সংযোগ, Connect in tab ট্যাবে সংযোগ.

Bengali words chosen by the user: host আমন্ত্রক, password চাবিকাঠি, download নিম্নবোঝাই, upload ঊর্ধ্ববোঝাই.

## Decisions (2026-11-29, second set)

Chosen by the developer for now; the user will revise later.

1. "Opens in" defaults to Tab.
2. With text and icon both chosen, the remote mark reads "(Remote) 📋 3".
3. printtool keeps the old fixed-corner signature for old settings; new settings use the placed signature.
4. One style for the operation marks (arrows); no theme choice between arrows and a shimmer for now.
5. A local delete gets a progress row when it is long (more than 50 items or more than half a second), so the cross shows; a short delete stays silent. (To build.)
6. A server number in the toolbar with a tooltip (name, host, user): built (2026-12-09). The mark with the server's number sits beside the clipboard while a remote tab is shown, and hides where a local tab is.

## Rill 30

- Server names: a server is told apart on the marks by its number (1 to 99, the default), a Greek letter (α for 1, ω for 24, then α2 and on), a custom name (Settings: server_names, by user@host:port; else the name of the saved location) or user@host (Settings > Remote > Server name).
- Remote icon: the mark of the window, tab and toolbar is a clipboard by default, or a computer (Settings > Remote > Remote icon); Retro and Neon choose the computer.
- The clipboard shows the server that its items came from: after a download from server 99 the mark of a local tab carries 99 (Clipboard shows the source). The number behind the list is off unless Settings > Remote > Number behind the list turns it on.
- Key exchange: the one agreed on is named in the status line at the connection and in the tooltip of the mark ("Key exchange: mlkem768x25519-sha256 (post-quantum)"; Settings > Security > Show key exchange). Settings > Security > Require post-quantum refuses every server whose exchange is not post-quantum, as a saved location may do for itself.
- Remote to remote stays a copy through this machine (a temporary folder, removed after; one bar for both halves; a move on one connection is a rename on the server). A copy straight from one server to the other would need a command channel on a server, which a plain SFTP server does not give; it is not built.
- Notices of transfers (Settings > Notice): a remote transfer's end or failure may raise a system notice; see CUSTOMIZE.md.

## Copy and paste of files on a server (after Rill 30)

- Ctrl+C (and Copy in the menu) in a server tab puts the chosen items on the system clipboard as a note of files on that server: the clipboard format `RillRemote` (JSON: the address of the folder, the names, a label, the server number and the size; no password or key file), and the addresses as text. In a private window the copy also carries `RillPrivate`, as a copy of local files does.
- A paste (Ctrl+V) in a folder of this computer downloads them, and a paste in another server tab copies them through this computer, from the tab they were copied in. That tab must still be open in the same folder; when it is not, the status line says so and nothing is guessed (nothing is read from the server at the copy, and a note from another program is checked before it is used).
- A clipboard manager (Clipo) shows the note as a remote file item and writes it back unchanged when the item is pasted, so a paste in a Rill tab works from its history, too. The transfers in the status line are those of the shared queue (a server's transfer can be cancelled and ranked there; it cannot be paused or slowed).
