# Customization

The theme is under View and the lasting look (Settings > Look, with fonts and colors) and the places of things under Settings > Layout; every choice is kept in `theme.yaml`. Each window keeps its own theme.

## Themes

Twelve themes: Basic Light, Basic Dark, Retro Light, Retro Dark, Neon, Glass, Marble, Iceberg, Ruby, Panda, Peacock, Temple. View > Theme chooses one for the window, and a new window starts with the theme chosen last. [THEMES.md](THEMES.md) lists what each brings.

<table width="100%">
<tr>
<td align="center" width="33%"><a href="screenshots/peacock.png"><img src="screenshots/peacock.png" width="260"></a><br>Peacock</td>
<td align="center" width="33%"><a href="screenshots/temple.png"><img src="screenshots/temple.png" width="260"></a><br>Temple</td>
<td align="center" width="33%"><a href="screenshots/retro-dark.png"><img src="screenshots/retro-dark.png" width="260"></a><br>Retro Dark</td>
</tr>
</table>

### Variant

A variant sets the spacing, the letters and the column width: Compact, Regular or Spacious (View > Theme > the theme > the variant).

<table width="100%">
<tr>
<td align="center" width="50%"><a href="customize/themes-compact.png"><img src="customize/themes-compact.png" width="400"></a><br>Compact</td>
<td align="center" width="50%"><a href="customize/themes-spacious.png"><img src="customize/themes-spacious.png" width="400"></a><br>Spacious</td>
</tr>
</table>

### Pane, corners and status line

Settings > Layout > Pane places the tabs and the status line, rounds the corners (0 is square), and chooses the line between tabs.

![Layout, Pane](customize/layout-pane.png)

### Transparency

Settings > Look > Transparency makes a window see-through, 30 to 100 percent, for this window, the floating Place pane or the status line in a window of its own.

![Transparency](customize/transparency.png)

## Private window

File > New private window (Ctrl+Shift+P). Settings > Layout > Private window chooses the mark and the dates.

- Private icon and Private shown as: an icon, the text (Private), or both, after the name.
- Closes after: never, or after a time open or unused.
- Dates of a copy: the theme's, unspecified (1 January 1980), fixed, random in range, time of copy, or keep original time.

![Layout, Private window](customize/layout-private.png)

<!-- edition: remote -->
## Server number

Each server has a number, 1 to 99, for the session. Settings > Layout > Remote chooses where it shows.

![Layout, Remote](customize/layout-remote.png)

<table width="100%">
<tr>
<td align="center" width="50%"><a href="customize/number-above.png"><img src="customize/number-above.png" width="400"></a><br>On the clipboard mark, above the arrow</td>
<td align="center" width="50%"><a href="customize/number-beside.png"><img src="customize/number-beside.png" width="400"></a><br>Beside clipboard</td>
</tr>
<tr>
<td align="center" width="50%"><a href="customize/number-large.png"><img src="customize/number-large.png" width="400"></a><br>Large</td>
<td align="center" width="50%"><a href="customize/number-behind.png"><img src="customize/number-behind.png" width="400"></a><br>Behind the list</td>
</tr>
</table>

Plain themes show it behind the list by default; the picture themes keep the list clear (the Temple theme among them). A local place shows 0 or nothing, as the theme says.
<!-- edition: end -->

## Settings of Rill 30

Settings > Feature opens them; each is kept in the settings file under the key shown. A timing or display choice left empty takes the theme's own value.

<!-- settings30:start -->

### Limit

| Key | Default | Settings > Feature | What it does |
|---|---|---|---|
| `undo_limit` | auto | Undo depth | number or auto: steps of Undo and Redo |
| `undo_persist_mb` | auto | Saved undo history | number or auto: MB written to disk when the history is kept |
| `archive_max_files` | auto | Largest extraction, files | number or auto: members one extraction may write |
| `archive_max_gb` | auto | Largest extraction, size | number or auto: gigabytes one extraction may write |
| `thumb_disk` | auto | Thumbnail cache | number or auto: pictures kept on disk |
| `transfers_at_once` | auto | Transfers at once | number or auto: copies and moves that run together |

### Security

| Key | Default | Settings > Feature | What it does |
|---|---|---|---|
| `require_pq` | False | Require post-quantum | refuse a connection whose key exchange is not post-quantum |
| `show_key_exchange` | True | Show key exchange | name the negotiated key exchange of a connection |


### Private mode

| Key | Default | Settings > Feature | What it does |
|---|---|---|---|
| `private_flag` | True | Private windows switch the desktop flag | a private window open raises the flag file of the desktop (the clipboard manager then takes nothing) |
| `clipboard_private_mode` | off | Clipboard in private mode | off, skip (the clipboard manager takes nothing from a private window) or once |
| `clipboard_private_folders` | none | Private folders | folders whose copies a clipboard manager does not keep |


### Cascade

| Key | Default | Settings > Feature | What it does |
|---|---|---|---|
| `column_width_px` | the theme's own | Column width (Settings > Layout) | pixels of a cascade column; null: the theme's (220 for every theme, so switching themes never changes it) |
| `name_fit` | the theme's own | Names too long for a column (Settings > Layout) | a name wider than its column: end or middle (an ellipsis), wrap (two lines) or widen (the column grows up to Widest column); the chevron always stays in view; null: the theme's |
| `chevron_place` | the theme's own | Chevron placed (Settings > Layout) | where a folder's chevron stands: right (always at the edge), after (just after the name), long_hidden (not drawn when the name is long) or hover (only under the pointer); the open folder's always shows; null: the theme's |
| `chevron_fill` | the theme's own | Chevron fill (Settings > Layout) | filled or outline for the shapes that can be both (triangle, rounded triangle, leaf, dot); null: the theme's (the dot: open filled) |
| `name_widen_max` | 400 | Widest column (Settings > Layout) | the most a column widens to when Names too long for a column is Widen the column |

### Filter

| Key | Default | Settings > Feature | What it does |
|---|---|---|---|
| `filter_mode` | plain | Filter mode | plain, wildcard or regex |
| `filter_case` | False | Filter case sensitive | match upper and lower case apart |
| `filter_delay_ms` | the theme's own | Filter delay | milliseconds after typing before the list narrows; null: the theme's |

### Location bar

| Key | Default | Settings > Feature | What it does |
|---|---|---|---|
| `location_complete` | True | Complete the location | offer the folders under the typed path |
| `location_delay_ms` | the theme's own | Completion delay | milliseconds after typing before the choices show; null: the theme's |
| `location_max` | 12 | Choices shown | most choices shown below the location bar |

### Selection

| Key | Default | Settings > Feature | What it does |
|---|---|---|---|
| `check_boxes` | hover | Check boxes | never, hover or always; always turns on the selection mode |
| `selection_key` | True | Ctrl+Space starts the selection mode | Ctrl+Space enters the selection mode, Esc leaves |

### Undo

| Key | Default | Settings > Feature | What it does |
|---|---|---|---|
| `undo_keep` | False | Keep undo across restarts | write the undo history to disk when Rill closes (a window that keeps no trace never does) |

### Service menu

| Key | Default | Settings > Feature | What it does |
|---|---|---|---|
| `service_menus` | True | Service menus | show the actions of KDE service-menu files under More options |
| `service_menu_dirs` | none | Service menu folders | more folders with service-menu .desktop files |
| `custom_keys` | none | Custom keys | command id to key, e.g. {extract_here: Ctrl+E} |

### Information

| Key | Default | Settings > Feature | What it does |
|---|---|---|---|
| `info_panel` | False | Information panel | show the panel that follows the chosen item |
| `info_checksum` | False | Checksum in the information panel | work out SHA-256 for a small file |
| `info_checksum_mb` | 16 | Checksum up to | the largest file that gets a checksum in the panel |

### Search

| Key | Default | Settings > Feature | What it does |
|---|---|---|---|
| `search_contents` | False | Search inside files | look for the text inside files of the chosen types |
| `search_types` | ['txt', 'md', 'py', 'csv', 'json', 'html', 'log'] | Content file types | extensions searched inside |
| `search_archives` | True | Search inside archives | expand archives temporarily to search their members |
| `search_skip_folders` | ['.git', 'node_modules', '__pycache__'] | Skipped folders | folder names a search skips |
| `search_skip_types` | none | Skipped file types | extensions a search skips |
| `search_max_mb` | 20 | Largest file searched | bigger files are not read for contents |
| `saved_searches` | none | Saved searches | name to search |

### Automatic

| Key | Default | Settings > Feature | What it does |
|---|---|---|---|
| `auto_rules` | none | Automatic rules | list of {pattern, action: compress|expand|encrypt|hide, min_mb, folder} |
| `auto_hide_sensitive` | False | Hide sensitive items | hide a file whose name or text looks sensitive |

### Timing

| Key | Default | Settings > Feature | What it does |
|---|---|---|---|
| `hover_stack_ms` | the theme's own | Rest before the stack menu | milliseconds the pointer rests on the stack button before its menu comes; null: the theme's |
| `hover_clipboard_ms` | the theme's own | Rest before the clipboard menu | milliseconds the pointer rests on the clipboard button before its menu comes; null: the theme's |
| `flash_ms` | the theme's own | Flash of an item | milliseconds an item flashes after it is made or found; 0 none; null: the theme's |
| `row_fade_ms` | the theme's own | Fade of a transfer row | milliseconds a row fades in or out; 0 at once; null: the theme's |
| `window_grow_ms` | the theme's own | Growth of the status window | milliseconds the status window takes to grow or shrink; 0 at once; null: the theme's |
| `message_stay_ms` | the theme's own | Stay of a message | milliseconds a status message stays before the line goes quiet; null: the theme's |
| `server_message_ms` | the theme's own | Stay of a server message | milliseconds a message of a server tab stays; null: the theme's |
| `glint_frame_ms` | the theme's own | Frame of the glints | milliseconds between the frames of the corner glints and twinkles; more is calmer and lighter on the machine; null: the theme's |
| `progress_frame_ms` | the theme's own | Frame of the progress scene | milliseconds between the frames of a theme's progress bar scene; null: the theme's |
| `motion_frame_ms` | the theme's own | Frame of badges and chevrons | milliseconds between the frames of the moving badges and chevrons; null: the theme's |
| `loading_slow_ms` | the theme's own | Wait before Loading shows | milliseconds a listing may take before the tab says it is loading; null: the theme's |

### Transfer channel

| Key | Default | Settings > Feature | What it does |
|---|---|---|---|
| `transfer_channel` | False | Transfer channel | let a program on this computer (a clipboard manager) list, pause, slow, rank and cancel the copies and moves, over a local socket |

### Download

| Key | Default | Settings > Feature | What it does |
|---|---|---|---|
| `web_peek` | True | Look before downloading | ask a link's type and size first (the first bytes only) before the whole file comes |
| `web_max_mb` | 200 | Largest download | a link whose size is told and larger is not downloaded |

### Archive

| Key | Default | Settings > Feature | What it does |
|---|---|---|---|
| `archive_browse` | True | Archives as folders | open an archive as a folder, in place |
| `split_part_mb` | 19 | Part size of a split | megabytes of each part (19 stays under a repository's 20) |

### Window

| Key | Default | Settings > Feature | What it does |
|---|---|---|---|
| `title_drag` | True | Join a window by its title bar | hold the dragged window over another one to join its tabs to it |
| `title_drag_delay_ms` | the theme's own | Title-bar drag delay | hold the title bar this long to drag a tab to another window; null: the theme's |

<!-- edition: remote -->

### Remote

| Key | Default | Settings > Feature | What it does |
|---|---|---|---|
| `remote_icon` | theme | Remote icon | icon of the window and marker of a remote place |
| `server_name_style` | number | Server name | number, greek, name or userhost |
| `server_names` | none | Server names | name of a saved location to its custom name |
| `clipboard_source` | True | Clipboard shows the source | the clipboard icon shows the number of the server the item came from |
| `number_background` | the theme's own | Number behind the list | the server's number faint behind its file list: null (off in every theme), on or off |

<!-- edition: end -->

### Notice

| Key | Default | Settings > Feature | What it does |
|---|---|---|---|
| `notify_mode` | network | Notices | off, network (network transfers only) or all |
| `notify_failures_only` | False | Notices for failures only | no notice when a transfer goes well |
| `notify_quiet_start` | none | Quiet from | HH:MM; no notices until the end of the quiet hours |
| `notify_quiet_end` | none | Quiet until | HH:MM |
| `notify_text` | False | Names in notices | show file names in a notice (a plain title otherwise) |

<!-- settings30:end -->

## Picture strength, icon strength, column width and long names

- Picture strength (Settings > Behavior, `background_strength`): a slider from 0 to 100 for how strongly a picture theme's background shows; Peacock's feathers start fainter (45) than the others (60), for contrast, and Theme's own returns to that.
- Icon strength (Settings > Behavior, `icon_boost`): 50 to 200, lightens or darkens the pictures of a theme's icon pack, the same for folders and for every kind of file; Peacock lightens them (150). The text preview of a file is not changed.
- Column width (Settings > Layout, `column_width_px`): one width for every theme (220); switching themes never changes it.
- Names too long for a column (Settings > Layout, `name_fit`): shortened at the end or in the middle, two lines, or the column widens up to Widest column. The chevron stays in view in every way, and the tooltip shows the whole name. Each theme gives its own default.
- The chevron after a folder (cascade) and the arrows of the Place pane (Library, Bookmark, Recent, Disk Drive, Window) share one model, a theme default and a setting each: placement (Settings > Layout > Chevron placed, `chevron_place`: pinned at the right, right after the name, hidden for long names, or on hover only), size (Chevron size, `chevron_size`), shape (Chevron shape, `arrow_shape`), fill (Chevron fill, `chevron_fill`: open filled and the others outline, all filled, or all outline; the dot's own default is open filled) and colour (Look > Chevron color and Open folder chevron color, `chevron_color`, `chevron_open_color`). The open folder's chevron always shows.
- The entries of the Place pane follow Names too long for a column the same way (end, middle or two lines) and give the whole name in their tooltip.
