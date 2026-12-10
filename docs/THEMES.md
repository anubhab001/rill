# Themes and variants

A theme sets colours and drawing (and its default chevron and open-folder mark); a variant (sub-theme) sets spacing, letters and column width; a look changes single things on top (View > Look). Each theme names its own variant; View > Theme > Variant picks another.

| Theme | Variant | Icons | Selected tab | Notes |
|---|---|---|---|---|
| Light, Dark | Regular | line | blue bar | |
| Retro Light | Regular | pixel | navy blocks, sunken field | Grey keys that sink when pressed; square crumbs |
| Retro Dark | Regular | pixel | light blue blocks, sunken field | The same keys in charcoal |
| Neon | Compact | glow | magenta bar | |
| Glass | Regular | gloss | blue bar | See-through window, glints at the corners |
| Marble | Spacious | engraved | taupe bar | Veined stone behind the lists |
| Iceberg | Spacious | gloss | blue bar | Blue-white ice in jagged planes, glints |
| Ruby | Spacious | gloss | rose bar | Deep red cut crystal, wine-dark lists, glints; rounded chevrons |
| Peacock | Spacious | iridescent | gold bar | Feather-eye mosaic; Home a nest, Sorting a beak (opens when pressed), Grouping a talon, Search an eye (blinks) |
| Temple | Spacious | engraved | terracotta bar | A carved temple tower (Ellora, photograph) behind solid ivory lists with dark text; nothing over the picture; the server number is on the clipboard mark |

| Variant | Spacing | Letters | Column |
|---|---|---|---|
| Compact | compact | Nirmala UI Semilight, 9 pt | 200 px |
| Regular | comfortable | the system's | 220 px |
| Spacious | spacious | the system's, 10 pt | 280 px |

## In the code

| Part | Where |
|---|---|
| Theme names, colours | `theme.THEMES`, one `_<name>_palette()` each |
| Drawing beyond colours | `theme.THEME_CSS[name]` (Qt style sheet) |
| Selected tab's bar | `theme.TAB_MARK[name]` |
| Chevron and open-folder mark | `theme.THEME_CHEVRON`, `theme.THEME_TRAIL` (triangle, angle, double, plus, dot, rounded, arrow; soft, full, bar, none) |
| Line between tabs | `theme.THEME_DIVIDER` (none, faint, line) |
| Backing of the tab buttons | `theme.TAB_CHIP` (where a picture is behind them) |
| Variant per theme, variants | `theme.THEME_VARIANT`, `theme.VARIANTS` |
| Icon look and accent | `icons.LOOKS`, `icons.ACCENTS`; drawings in `icons._draw` (state after a colon: `eye:0.4`, `beak:1`) |
| Crumbs | `addressbar.CRUMB_CSS[name]` |
| Background pictures | `assets/*.png`, drawn by `scripts/make_stones.py` and `scripts/make_marble.py` |

## Rules for every theme

Checked for each theme, and for any new one:

1. Text reads against what is behind it: in lists, tabs (the one in front and the others), menus, crumbs and tooltips; also after switching themes while Rill runs.
2. Menus have a solid background of their own (a picture behind a menu draws as black).
3. Where a picture is behind them, scroll bars have their own groove and handle (`theme._STONE_SCROLL`), and the tab buttons a backing (`TAB_CHIP`).
4. The empty part of a list looks unused: washed toward the window's colour, lighter in dark themes (`theme.paint_empty`, drawn by the lists and the Place sections).
5. The line between tabs is faint, or none where the selected tab's bar already shows where tabs end.

A new theme needs a palette and an entry in `THEMES`; the rest falls back to plain drawing. Settings: `theme`, `variant` (null follows the theme), and the look keys `font`, `font_size`, `foreground`, `background`, `chevron_color`, `chevron_open_color`, `chevron_by_depth`, `opacity`, `icon_pack`.
