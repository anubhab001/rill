# Keys

Every key in Rill, by where it works. The table is written from `rill/keys.py` (the list Help shows with F1) by `scripts/keys_doc.py`; `tests/test_keys.py` fails when a key is claimed twice in one context, when a listed key is not registered, when a registered key is not listed, when a menu shows a key that does nothing, or when a delete key acts without a question.

Contexts: the **window** keys work wherever the focus is (they are bound to the window); the **tab** keys work in the list of a local tab (the cascade); the **terminal** pane takes Ctrl+letter for the shell. A tab key may not equal a window key, since Qt then treats the press as ambiguous and does nothing.

<!-- edition: remote -->
The **remote tab** keys work in the list of a remote tab.
<!-- edition: end -->


### Moving

| Keys | Does |
|---|---|
| Up, Down, Home, End | Item above, below, first, last |
| Left, Right | Column before or after |
| Letter | Next name starting with it |
| Enter | Opening |
| Backspace, Alt+Left | Back |
| Shift+Backspace, Alt+Backspace, Alt+Right | Forward |
| Alt+Up | Up one folder |
| Alt+Down | Back down where Up came from |
| Alt+Home | Home |
| Tab, Shift+Tab | Next or previous pane |
| F6, Shift+F6 | Into the address, and back to the list |
| Ctrl+L, Alt+D, F4 | Edit address |
| Ctrl+F | Search |
| Ctrl+I | Filter (plain, wildcard, regular expression) |
| Ctrl+Shift+F | Search inside files |
| Ctrl+Shift+S | Sorting |
| Ctrl+Shift+G | Grouping |

### Files

| Keys | Does |
|---|---|
| Ctrl+C, Ctrl+X, Ctrl+V | Copy, cut, paste |
| Ctrl+Alt+`, Ctrl+Shift+V | Clipboard |
| Space | Preview |
| F2 | Renaming |
| Ctrl+F2 | Renaming (many at once) |
| Delete | Moving to Recycle Bin |
| Shift+Delete | Permanent deletion |
| Ctrl+Shift+N | New folder |
| Alt+Enter, Ctrl+Enter | Properties |
| Ctrl+A | Choose all shown |
| Ctrl+Space | Selection mode (check boxes; Esc leaves) |
| Esc | Clear choice |
| Ctrl+Z | Undo |
| Ctrl+Y, Ctrl+Shift+Z | Redo |
| F5, Ctrl+R | Refresh |
| Ctrl+D | Bookmark |

### Tab and window

| Keys | Does |
|---|---|
| Ctrl+T | New tab |
| Ctrl+W | Closing tab |
| Ctrl+Shift+T | Reopening closed tab |
| Ctrl+Tab, Ctrl+Shift+Tab, Ctrl+PgDown, Ctrl+PgUp | Next or previous tab |
| Alt+L | Last tab used |
| Alt+Shift+L | Last window used |
| Ctrl+1 ... Ctrl+9 | Tab by number |
| Ctrl+N | New window |
| Ctrl+Alt+N | Same window (both snap to half) |

| Ctrl+Shift+P | New private window |


<!-- edition: remote -->
| Ctrl+Shift+R | Remote connection |

<!-- edition: end -->
| Ctrl+Alt+T | Reopening closed window |
| Ctrl+Q | Closing window |
| Ctrl+Alt+Arrow | Window to that half of screen |

### View

| Keys | Does |
|---|---|
| Ctrl+Alt+1, 2, 3 | Cascade: Left to right, right to left, top to bottom |
| Ctrl+=, Ctrl+-, Ctrl+Wheel | Larger or smaller icons |
| Ctrl+H | Hidden item |
| Ctrl+M | Menu bar |
| Ctrl+Shift+M | Toolbar |
| Ctrl+Shift+L | Status line |
| Ctrl+` | Terminal |
| F11 | Information panel |
| F1 | This list |

<!-- edition: remote -->

### Remote tab

| Keys | Does |
|---|---|
| Enter | Opening |
| Backspace, Alt+Left | Back |
| Alt+Right | Forward |
| Alt+Up | Up one folder |
| F5 | Refresh |
| F2 | Renaming |
| Delete | Deletion (after a question) |
| Ctrl+C | Copy as files on this server |
| Ctrl+V | Upload of what is on the clipboard |
| Ctrl+Shift+N | New folder |
| Ctrl+Shift+U | Upload |
| Ctrl+Shift+D | Download |

<!-- edition: end -->

### Terminal

| Keys | Does |
|---|---|
| Ctrl+Letter | To the shell (Ctrl+D, Ctrl+W, Ctrl+C ...), not to the window |
| Ctrl+Shift+C, Ctrl+Shift+V | Copy and paste |
| Ctrl+`, F6, Ctrl+Tab | Window keys that still work in the terminal |

## Against the habits of Windows Explorer and the common file managers

| Habit | Rill |
|---|---|
| Ctrl+C, Ctrl+X, Ctrl+V | the same |
| Ctrl+Z, Ctrl+Y | the same (Ctrl+Shift+Z also redoes) |
| Delete, Shift+Delete | the same: Delete moves to the Recycle Bin, Shift+Delete deletes for good after a question |
| F2, F5, F4 / Ctrl+L / Alt+D for the address, Alt+Left, Alt+Right, Alt+Up, Backspace | the same |
| Alt+Enter for Properties, Ctrl+A to choose all, Esc to clear | the same |
| Ctrl+T, Ctrl+W, Ctrl+Shift+T, Ctrl+Tab, Ctrl+1 to 9 | the same, as in a web browser |
| Ctrl+Shift+N for a new folder (Explorer) | the same (it was Ctrl+Alt+N; Same window took Ctrl+Shift+N, which Explorer uses for a folder, and now has Ctrl+Alt+N) |
| Ctrl+F for search | the same |

## What was found and changed on 2026-11-29

- Ctrl+Shift+N meant Same window, which Explorer uses for a new folder. New folder is Ctrl+Shift+N, Same window is Ctrl+Alt+N.
<!-- edition: remote -->
- In a remote tab Ctrl+Shift+N meant New folder while the window used it for Same window: the press was ambiguous and did nothing. Alt+Left was both the window's Back and the tab's own key (neither worked); Backspace went up in a remote tab and back in a local one. The window's Back, Forward and Up now work in a remote tab, Backspace goes back in both.
<!-- edition: end -->
- In the terminal pane, Ctrl+D (end of input), Ctrl+W (delete a word), Ctrl+N and the other window keys of the form Ctrl+letter were taken by the window (Ctrl+D made a bookmark). The terminal now takes every Ctrl+letter for the shell; Ctrl+Shift+C and Ctrl+Shift+V copy and paste there.
- Help listed F6 as "next pane"; F6 and Shift+F6 go into the address bar and back. Ctrl+PgDown, Ctrl+PgUp, Alt+L and Alt+Shift+L worked but were not listed; they are now.
- Keys that destroy data: Delete (to the Recycle Bin, undone by Ctrl+Z), Shift+Delete (for good, asks first; the question can be turned off in Options, a choice made by hand), Nothing else removes data.
<!-- edition: remote -->
- Delete in a remote tab asks first, with Cancel as the default button.
<!-- edition: end -->

## Known limits

- Ctrl+Alt+letters collide on keyboards where AltGr counts as Ctrl+Alt (several European layouts): a layout that types a character there blocks the key. Ctrl+Alt+Arrow rotates the screen on some Intel graphics drivers when the driver's hot keys are on.
- Keys with a letter and Alt (Alt+D, Alt+L) can clash with a menu's underlined letter only when the menu bar shows (Alt+F, Alt+E, Alt+V, Alt+G, Alt+S, Alt+H are the menu letters); Alt+D and Alt+L are not among them.
