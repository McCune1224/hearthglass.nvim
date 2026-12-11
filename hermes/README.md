# hearthglass for Hermes Desktop

Hermes Desktop (and the CLI and TUI it shares a theme engine with) reads a skin
from one YAML file in `$HERMES_HOME/skins/`. All nine families ship here in both
faces, so the desktop, the terminal status line and the editor can carry the
same palette.

| Family | Dark skin | Light skin |
| --- | --- | --- |
| Hearthglass | `hearthglass` | `hearthglass-light` |
| Stained Glass | `stainedglass` | `stainedglass-light` |
| Flame Glass | `flameglass` | `flameglass-light` |
| Cranberry Glass | `cranberryglass` | `cranberryglass-light` |
| Sea Glass | `seaglass` | `seaglass-light` |
| Smoked Glass | `smokedglass` | `smokedglass-light` |
| Frosted Glass | `frostedglass` | `frostedglass-light` |
| Cathedral Glass | `cathedralglass` | `cathedralglass-light` |
| Leaded Glass | `leadedglass` | `leadedglass-light` |

## Build

Every value comes from the editor family. `hermes/build.py` reads the compact
palettes in `lua/hearthglass/themes.lua`, expands them through the same ramp
`lua/hearthglass/colors.lua` uses, and writes `hermes/skins/*.yaml` plus
`hermes/preview.html`. Neovim is not required — the script parses the Lua
tables itself and cross-checks every slot against `kde/palettes.json`, the
committed export of the same tables, so the skins cannot drift from the editor.

```bash
python3 hermes/build.py     # regenerate skins and the preview page
python3 hermes/audit.py     # contrast and shape checks; --check for stale output
```

`audit.py` fails on a stale file, a colour that is not `#rrggbb`, a key set that
drifted from the skin contract, a name that collides with a desktop built-in,
and any text role under its threshold: body, heading, muted, syntax, prompt,
selection and menu text at WCAG AA 4.5:1, status words at 3:1.

Open `hermes/preview.html` in a browser to see all eighteen palettes side by
side.

## Install

```bash
mkdir -p "$HERMES_HOME/skins"
cp hermes/skins/*.yaml "$HERMES_HOME/skins/"
hermes config set display.skin hearthglass
```

`$HERMES_HOME` is the active profile's directory (for the default profile,
`~/.hermes`). Pick another family with `hermes config set display.skin
seaglass-light`, the Appearance panel in the desktop app, or `Cmd-K` on a
machine that has it bound. To go back to the stock look:

```bash
hermes config set display.skin default
```

## Mapping

The desktop seeds its whole palette from `background`, `ui_text`, `ui_accent`,
`ui_border`, `banner_dim` and `ui_error`, so those carry the family's character;
everything else is the same deepwhite contract the Neovim scheme paints.

| Hermes key | Palette slot |
| --- | --- |
| `background` | `base7` |
| `ui_text`, `banner_text`, `prompt` | `base0` |
| `banner_dim`, `syntax_comment` | `base3` (comments) |
| `ui_border` / `banner_border` | `base4` / `base5` |
| `banner_title`, `ui_accent`, `ui_tool`, `input_rule`, `response_border` | `orange` (the family hero) |
| `ui_ok`, `ui_error`, `ui_warn` | `green`, `red`, `warning` |
| `ui_label`, `session_label` | `yellow` |
| `syntax_string` / `syntax_number` / `syntax_keyword` | `syntax_string` / `syntax_constant` / `syntax_statement` |
| `diff_added*` / `diff_removed*` | `green` / `red` |
| `status_bar_bg`, `selection_bg`, menus | `base6`, lifted toward the ink |

`red` is never the hero: a family whose accent is green or ice blue still shows
errors in red. Smoked Glass and Sea Glass keep their own warm hero, as in the
editor.

`customCSS` sets two desktop tokens only — the text-selection wash and the tool
diff tints — so selection and diffs pick up the family hue. Everything else is
the palette.

## Desktop picker plugin

The YAML skins paint the TUI and CLI while one is active (`display.skin`). The
standalone plugin in `hermes/desktop-plugin/plugin.js` is the second door to
the same palettes: it registers one dual-face theme per family in the desktop
picker's `THEMES_AREA`, so every family lists whether or not its skin is
active. `colors` carries the light face and `darkColors` the dark face, and
the desktop mode toggle switches between them. Registering only lists a
theme; picking one is still done in Appearance or with `Cmd-K`.

On a fresh machine:

```bash
mkdir -p "$HERMES_HOME/desktop-plugins/hearthglass-themes"
cp hermes/desktop-plugin/plugin.js "$HERMES_HOME/desktop-plugins/hearthglass-themes/"
```

The desktop app hot-reloads plugins within seconds. If a family does not
appear, run `Cmd-K` → Reload desktop plugins.

Each face derives its `DesktopTheme` slots from the expanded palette
(`crimson` is the family hero, landed in slot `orange` after expansion):

| DesktopTheme slot | Derivation |
| --- | --- |
| `background` | `base7` (bg) |
| `foreground` | `base0` (fg) |
| `primary` | crimson |
| `primaryForeground` | `#161616` / `#ffffff`, whichever clears 4.5:1 against primary (ties → white) |
| `card` | `base6` (bg2) |
| `cardForeground` | `base0` |
| `muted` | `base6` (bg2) |
| `mutedForeground` | `base3` (comment) |
| `popover` | `base6` (bg2) |
| `popoverForeground` | `base0` |
| `secondary` | `base6` (bg2) |
| `secondaryForeground` | `base3` |
| `accent` | crimson |
| `accentForeground` | the same contrast pick as `primaryForeground` (on crimson) |
| `border` | `base4` |
| `input` | `base4` |
| `ring` | crimson |
| `midground` | crimson |
| `midgroundForeground` | the same contrast pick (on crimson) |
| `composerRing` | crimson |
| `destructive` | `red` |
| `destructiveForeground` | `#ffffff` (the loud red fill carries white text) |
| `sidebarBackground` | `blend(base7, paper_end, 0.96)` — one step toward the ramp end nearest the face's paper: `base6` on a light face, `base0` on a dark face |
| `sidebarBorder` | `base4` |
| `userBubble` | `blend(base5 toward background, 0.35)` — a tint of `base5` lifted toward the surface |
| `userBubbleBorder` | `base4` |

Terminal ANSI (`terminal` is the light face, `darkTerminal` the dark):
`foreground` is `base0`, `cursor` is crimson, `selectionBackground` is
`base5`; `black` is `base7` shifted toward `base0` by 0.25; red, green,
yellow, blue, magenta and cyan map to `red`, `green`, `yellow`, `blue`,
`purple` and `cyan`, and white is `base0`; `brightBlack` is `base3`,
`brightWhite` is `base0`, and the other brights are
`blend(light_* slab, base0, 0.55)`.

`customCSS` scopes the same two tokens per face: the selection wash is the
hero at 42%, the diff add tint is `green` at 14% and the diff remove tint is
`red` at 14%. No `typography` key is emitted, so the desktop defaults apply.
