#!/usr/bin/env python3
"""Build the hearthglass Hermes Desktop skins.

Nine families, two faces each, eighteen skins. Every value comes from the
repository's own palettes:

    lua/hearthglass/themes.lua   the compact palette per family
    lua/hearthglass/colors.lua   the deepwhite expansion (base0..base7,
                                 light_* slabs, named accents)

Neovim is not required: this script parses those two Lua tables, re-implements
`colors.get_colors` step for step, and cross-checks the result against
kde/palettes.json (the committed export of the same Lua) before writing
anything. If the two disagree the build stops — the skins cannot drift from
the editor family without the build saying so.

Run from the repository root:

    python3 hermes/build.py            # write hermes/skins/*.yaml + preview.html
    python3 hermes/build.py --check    # fail if the committed output is stale

Then copy the skins into a Hermes profile and pick one:

    mkdir -p "$HERMES_HOME/skins"
    cp hermes/skins/*.yaml "$HERMES_HOME/skins/"
    hermes config set display.skin hearthglass
"""

from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
SKINS = ROOT / "skins"
PREVIEW = ROOT / "preview.html"

THEMES_LUA = REPO / "lua" / "hearthglass" / "themes.lua"
COLORS_LUA = REPO / "lua" / "hearthglass" / "colors.lua"
KDE_PALETTES = REPO / "kde" / "palettes.json"

FAMILY_ORDER = [
    "hearthglass",
    "stainedglass",
    "flameglass",
    "cranberryglass",
    "seaglass",
    "smokedglass",
    "frostedglass",
    "cathedralglass",
    "leadedglass",
]

TINT_NAMES = {
    "light_orange": "orange",
    "light_yellow": "yellow",
    "light_warning": "warning",
    "light_cyan": "cyan",
    "light_green": "green",
    "light_blue": "blue",
    "light_purple": "purple",
    "light_pink": "pink",
    "light_rose": "rose",
    "light_red": "red",
}


# ---------------------------------------------------------------------------
# Colour helpers — the same arithmetic as lua/hearthglass/colors.lua
# ---------------------------------------------------------------------------

def blend(c1: str, c2: str, amount: float) -> str:
    """Mix two #rrggbb colours. amount=1.0 returns c1; amount=0.0 returns c2."""
    a = c1.lstrip("#")
    b = c2.lstrip("#")
    out = []
    for i in (0, 2, 4):
        left = int(a[i:i + 2], 16)
        right = int(b[i:i + 2], 16)
        out.append(int(math.floor(left * amount + right * (1 - amount) + 0.5)))
    return "#%02x%02x%02x" % tuple(out)


def luminance(hex_color: str) -> float:
    def linear(channel: int) -> float:
        value = channel / 255
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    raw = hex_color.lstrip("#")
    r, g, b = (int(raw[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)


def contrast(a: str, b: str) -> float:
    la, lb = luminance(a), luminance(b)
    if la < lb:
        la, lb = lb, la
    return (la + 0.05) / (lb + 0.05)


# ---------------------------------------------------------------------------
# Reading the Lua tables
# ---------------------------------------------------------------------------

def _balanced(text: str, start: int) -> tuple[str, int]:
    """Body of the `{...}` beginning at or after `start`, plus its end index."""
    brace = text.index("{", start)
    depth = 0
    for index in range(brace, len(text)):
        char = text[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[brace + 1:index], index + 1
    raise ValueError("unbalanced braces")


def _named_table(text: str, name: str) -> str:
    """Body of `local <name> = { ... }` or `<name> = { ... }`."""
    marker = f"{name} = {{"
    at = text.find(marker)
    if at < 0:
        raise ValueError(f"cannot find table {name}")
    body, _ = _balanced(text, at)
    return body


def _hex_map(body: str) -> dict[str, str]:
    """`name = '#rrggbb'` pairs from a Lua table body, comments and all."""
    return {name: value.lower() for name, value in
            re.findall(r"(\w+)\s*=\s*'(#[0-9a-fA-F]{6})'", body)}


def read_themes() -> dict[str, dict]:
    """The compact palettes and metadata from lua/hearthglass/themes.lua."""
    text = THEMES_LUA.read_text()
    body = _named_table(text, "themes")

    themes: dict[str, dict] = {}
    cursor = 0
    while True:
        marker = "['"
        start = body.find(marker, cursor)
        if start < 0:
            break
        key_end = body.index("']", start)
        key = body[start + 2:key_end]
        entry_body, cursor = _balanced(body, key_end)

        theme: dict = {"key": key}
        for line in entry_body.splitlines():
            line = line.strip()
            if line.startswith("name = "):
                theme["name"] = line.split("'")[1]
            elif line.startswith("tagline = "):
                theme["tagline"] = line.split("'")[1]
            elif line.startswith("legacy = true"):
                theme["legacy"] = True
        for face in ("dark", "light"):
            at = entry_body.find(f"{face} = {{")
            if at >= 0:
                face_body, _ = _balanced(entry_body, at)
                theme[face] = _hex_map(face_body)
        themes[key] = theme

    missing = [k for k in FAMILY_ORDER if k not in themes]
    if missing:
        raise SystemExit("themes.lua is missing families: " + ", ".join(missing))
    return themes


def read_legacy() -> dict[str, dict]:
    """The hand-tuned original palette from lua/hearthglass/colors.lua."""
    text = COLORS_LUA.read_text()
    palettes = _named_table(text, "palettes")
    accents = _named_table(text, "accents")
    tints = _named_table(text, "dark_tints")

    legacy: dict[str, dict] = {}
    for face in ("dark", "light"):
        at = palettes.find(f"{face} = {{")
        palette_body, _ = _balanced(palettes, at)
        at = accents.find(f"{face} = {{")
        accent_body, _ = _balanced(accents, at)
        legacy[face] = {
            "palette": _hex_map(palette_body),
            "accents": _hex_map(accent_body),
            "tints": _hex_map(tints) if face == "dark" else {},
            "legacy": True,
        }
    return legacy


# ---------------------------------------------------------------------------
# Expansion — the deepwhite contract, per face
# ---------------------------------------------------------------------------

def expand(compact: dict, kind: str) -> dict[str, str]:
    """colors.lua `expand()` for every non-legacy family."""
    fg, bg, comment = compact["fg"], compact["bg"], compact["comment"]

    palette = {
        "base0": fg,
        "base1": blend(comment, fg, 0.57),
        "base2": blend(comment, fg, 0.82),
        "base3": comment,
        "base4": blend(comment, bg, 0.65 if kind == "dark" else 0.80),
        "base5": blend(comment, bg, 0.47 if kind == "dark" else 0.58),
        "base6": compact["bg2"],
        "base7": bg,
    }

    accents = {
        "orange": compact["crimson"],
        "red": compact["red"],
        "yellow": compact["gold"],
        "warning": compact.get("warning", compact["gold"]),
        "green": compact["green"],
        "blue": compact["blue"],
        "cyan": blend(compact["blue"], compact["green"], 0.5),
        "purple": blend(compact["crimson"], compact["blue"], 0.55),
        "pink": compact["terracotta"],
        "rose": blend(blend(compact["crimson"], compact["terracotta"], 0.55), compact["comment"], 0.82),
    }
    return _finish(palette, accents, kind, legacy=False)


def expand_legacy(kind: str) -> dict[str, str]:
    legacy = read_legacy()[kind]
    palette = dict(legacy["palette"])
    accents = dict(legacy["accents"])
    palette = _finish(palette, accents, kind, legacy=True, tints=legacy["tints"])
    return palette


def _finish(palette: dict, accents: dict, kind: str, legacy: bool,
            tints: dict | None = None) -> dict[str, str]:
    palette = dict(palette)
    palette.update(accents)
    palette["iris"] = accents["purple"]
    palette["muted"] = palette["base3"]

    for light_name, accent_name in TINT_NAMES.items():
        if kind == "dark":
            palette[light_name] = (tints or {})[light_name] if legacy \
                else blend(accents[accent_name], palette["base7"], 0.26)
        else:
            palette[light_name] = blend(accents[accent_name], palette["base7"], 0.18)

    if kind == "dark":
        palette["syntax_string"] = blend(palette["base0"], accents["green"], 0.5)
        palette["syntax_constant"] = blend(palette["base0"], accents["yellow"], 0.5)
        palette["syntax_statement"] = blend(palette["base0"], accents["rose"], 0.45 if legacy else 0.55)
    elif legacy:
        palette["syntax_string"] = palette["base0"]
        palette["syntax_constant"] = palette["base0"]
        palette["syntax_statement"] = palette["base0"]
    else:
        palette["syntax_string"] = blend(palette["base0"], accents["green"], 0.5)
        palette["syntax_constant"] = blend(palette["base0"], accents["yellow"], 0.4)
        palette["syntax_statement"] = palette["base0"]

    palette["syntax_type"] = accents["yellow"] if kind == "dark" else accents["orange"]
    return palette


def faces() -> dict[str, dict[str, dict]]:
    """{family: {'dark': palette, 'light': palette}} for all nine families."""
    themes = read_themes()
    out: dict[str, dict] = {}
    for key in FAMILY_ORDER:
        theme = themes[key]
        if theme.get("legacy"):
            out[key] = {"dark": expand_legacy("dark"), "light": expand_legacy("light")}
        else:
            out[key] = {
                "dark": expand(theme["dark"], "dark"),
                "light": expand(theme["light"], "light"),
            }
    return out


def verify_against_kde(all_faces: dict[str, dict]) -> None:
    """Cross-check every slot against the committed Neovim export."""
    if not KDE_PALETTES.is_file():
        return
    exported = json.loads(KDE_PALETTES.read_text())
    drift = []
    for key, pair in all_faces.items():
        for face in ("dark", "light"):
            mine = pair[face]
            theirs = exported.get(key, {}).get(face, {})
            for slot, value in theirs.items():
                if mine.get(slot, "").lower() != str(value).lower():
                    drift.append(f"{key} {face} {slot}: {mine.get(slot)} != {value}")
    if drift:
        print("hermes/build.py: palettes disagree with kde/palettes.json:", file=sys.stderr)
        for line in drift[:20]:
            print("  " + line, file=sys.stderr)
        raise SystemExit(1)


# ---------------------------------------------------------------------------
# Hermes skin mapping
# ---------------------------------------------------------------------------

COLOR_ORDER = [
    "background",
    "ui_accent",
    "banner_accent",
    "banner_title",
    "banner_text",
    "ui_text",
    "banner_dim",
    "banner_border",
    "ui_border",
    "ui_ok",
    "ui_warn",
    "ui_error",
    "ui_label",
    "prompt",
    "input_rule",
    "response_border",
    "status_bar_bg",
    "status_bar_text",
    "status_bar_strong",
    "status_bar_dim",
    "status_bar_good",
    "status_bar_warn",
    "status_bar_bad",
    "status_bar_critical",
    "session_label",
    "session_border",
    "ui_tool",
    "ui_thinking",
    "syntax_string",
    "syntax_number",
    "syntax_keyword",
    "syntax_comment",
    "diff_added",
    "diff_removed",
    "diff_added_word",
    "diff_removed_word",
    "completion_menu_bg",
    "completion_menu_current_bg",
    "completion_menu_meta_bg",
    "selection_bg",
    "shell_dollar",
    "voice_status_bg",
]


def skin_colors(p: dict[str, str]) -> dict[str, str]:
    """The deepwhite palette → the Hermes skin contract."""
    hero = p["orange"]
    # Selection and the current completion row are a lift off the raised panel
    # (base6) toward the ink, not deepwhite's base5: base5 sits close enough to
    # the foreground on the lighter ramps (Leaded Glass) that text on top of it
    # drops under AA.
    selection = blend(p["base0"], p["base6"], 0.16)
    menu_current = blend(p["base0"], p["base6"], 0.10)
    return {
        # Surface and ink.
        "background": p["base7"],
        "banner_text": p["base0"],
        "ui_text": p["base0"],
        "banner_dim": p["base3"],
        "banner_title": hero,
        # Structure.
        "ui_border": p["base4"],
        "banner_border": p["base5"],
        "selection_bg": selection,
        # Status.
        "ui_ok": p["green"],
        "ui_warn": p["warning"],
        "ui_error": p["red"],
        "ui_label": p["yellow"],
        # CLI / TUI chrome.
        "ui_accent": hero,
        "banner_accent": hero,
        "ui_tool": hero,
        "ui_thinking": p["base2"],
        "prompt": p["base0"],
        "input_rule": hero,
        "response_border": hero,
        "session_label": p["yellow"],
        "session_border": p["base5"],
        "shell_dollar": p["blue"],
        "status_bar_bg": p["base6"],
        "status_bar_text": p["base1"],
        "status_bar_strong": hero,
        "status_bar_dim": p["base3"],
        "status_bar_good": p["green"],
        "status_bar_warn": p["warning"],
        "status_bar_bad": p["pink"],
        "status_bar_critical": p["red"],
        "voice_status_bg": p["base6"],
        # Completion menu.
        "completion_menu_bg": p["base6"],
        "completion_menu_current_bg": menu_current,
        "completion_menu_meta_bg": p["base6"],
        # Code.
        "syntax_string": p["syntax_string"],
        "syntax_number": p["syntax_constant"],
        "syntax_keyword": p["syntax_statement"],
        "syntax_comment": p["base3"],
        # Diffs.
        "diff_added": p["green"],
        "diff_removed": p["red"],
        "diff_added_word": blend(p["green"], p["base0"], 0.3),
        "diff_removed_word": blend(p["red"], p["base0"], 0.3),
    }


def custom_css(name: str, p: dict[str, str]) -> str:
    """The two desktop tokens that carry a family's character.

    `--ui-selection-background` paints text selection (styles.css), and the
    diff tints colour tool-card diffs. Both exist in the desktop source; the
    rest of the look comes from the palette keys alone.
    """
    hero = p["orange"]
    return (
        f"html:root[data-hermes-theme='{name}'] {{\n"
        f"  --ui-selection-background: color-mix(in srgb, {hero} 42%, transparent);\n"
        f"  --ui-diff-add-background: color-mix(in srgb, {p['green']} 14%, transparent);\n"
        f"  --ui-diff-remove-background: color-mix(in srgb, {p['red']} 14%, transparent);\n"
        f"}}\n"
    )


def skin_name(key: str, face: str) -> str:
    return key if face == "dark" else f"{key}-light"


def build_skins() -> dict[str, dict]:
    themes = read_themes()
    all_faces = faces()
    verify_against_kde(all_faces)

    skins: dict[str, dict] = {}
    for key in FAMILY_ORDER:
        theme = themes[key]
        for face in ("dark", "light"):
            palette = all_faces[key][face]
            name = skin_name(key, face)
            skins[name] = {
                "name": name,
                "description": f"{theme['name']}, {face} face. {theme['tagline']}",
                "family": key,
                "face": face,
                "colors": skin_colors(palette),
                "customCSS": custom_css(name, palette),
                "palette": palette,
                "label": theme["name"],
            }
    return skins


# ---------------------------------------------------------------------------
# YAML
# ---------------------------------------------------------------------------

def yaml_text(skin: dict) -> str:
    lines = [
        f"# {skin['label']} — {skin['face']} face.",
        "# Generated by hermes/build.py from lua/hearthglass/themes.lua and",
        "# lua/hearthglass/colors.lua. Do not edit; run the script instead.",
        "",
        f"name: {skin['name']}",
        f'description: "{skin["description"]}"',
        "",
        "colors:",
    ]
    for key in COLOR_ORDER:
        lines.append(f'  {key}: "{skin["colors"][key]}"')
    lines += [
        "",
        "branding:",
        '  agent_name: "Hermes Agent"',
        '  prompt_symbol: "❯"',
        "",
        'tool_prefix: "┊"',
        "",
        "customCSS: |",
    ]
    for line in skin["customCSS"].rstrip("\n").splitlines():
        lines.append("  " + line if line else "")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# HTML preview
# ---------------------------------------------------------------------------

PREVIEW_KEYS = [
    ("base7", "bg"),
    ("base0", "ink"),
    ("base3", "muted"),
    ("base5", "rule"),
    ("orange", "hero"),
    ("yellow", "gold"),
    ("green", "green"),
    ("red", "red"),
    ("blue", "blue"),
    ("pink", "terra"),
]


def preview_html(skins: dict[str, dict]) -> str:
    rows = []
    for key in FAMILY_ORDER:
        dark = skins[skin_name(key, "dark")]
        light = skins[skin_name(key, "light")]
        strips = []
        for face, skin in (("dark", dark), ("light", light)):
            swatches = []
            for slot, label in PREVIEW_KEYS:
                value = skin["palette"][slot]
                ink = "#101010" if luminance(value) > 0.35 else "#f5f5f5"
                swatches.append(
                    f'    <div class="sw" style="background:{value};color:{ink}">'
                    f'<span class="tag">{label}</span>'
                    f'<span class="hex">{value}</span></div>'
                )
            strips.append(
                f'  <div class="strip">\n'
                f'   <div class="meta"><span class="face">{face}</span>'
                f'<span class="skin">{skin["name"]}</span></div>\n'
                + "\n".join(swatches) +
                "\n  </div>"
            )
        rows.append(
            f' <section style="background:{light["palette"]["base7"]}">\n'
            f'  <h2 style="color:{light["palette"]["base0"]}">{dark["label"]}</h2>\n'
            f'  <p class="tagline" style="color:{light["palette"]["base3"]}">{dark["description"].split(". ", 1)[1]}</p>\n'
            + "\n".join(strips) +
            "\n </section>"
        )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>hearthglass for Hermes Desktop — 18 skins</title>
<style>
  :root {{ color-scheme: dark; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; padding: 40px 32px 64px; background: #101012; color: #e7e7e4;
         font: 14px/1.5 ui-monospace, "SF Mono", Menlo, Consolas, monospace; }}
  header {{ max-width: 1180px; margin: 0 auto 36px; }}
  h1 {{ font-size: 20px; font-weight: 600; letter-spacing: .01em; margin: 0 0 8px; }}
  header p {{ margin: 0; color: #9b9d9f; max-width: 62ch; }}
  section {{ max-width: 1180px; margin: 0 auto 28px; padding: 20px 22px 22px;
             border-radius: 10px; box-shadow: 0 0 0 1px rgba(255,255,255,.08); }}
  h2 {{ font-size: 15px; font-weight: 600; margin: 0 0 2px; letter-spacing: .01em; }}
  .tagline {{ margin: 0 0 14px; font-size: 12px; }}
  .strip {{ display: grid; grid-template-columns: 84px repeat(10, minmax(0, 1fr));
            gap: 8px; margin-bottom: 8px; }}
  .meta {{ display: flex; flex-direction: column; justify-content: center; gap: 2px;
           font-size: 11px; min-width: 0; }}
  .face {{ text-transform: uppercase; letter-spacing: .08em; opacity: .62; }}
  .skin {{ opacity: .95; }}
  .sw {{ display: flex; flex-direction: column; justify-content: space-between;
         min-width: 0; min-height: 62px; padding: 7px; border-radius: 6px;
         box-shadow: 0 0 0 1px rgba(128,128,128,.25); font-size: 10px;
         overflow: hidden; }}
  .tag {{ text-transform: uppercase; letter-spacing: .06em; opacity: .72;
          white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .hex {{ font-size: 10px; white-space: nowrap; }}
  @media (max-width: 820px) {{
    .strip {{ grid-template-columns: 64px repeat(10, minmax(0, 1fr)); gap: 5px; }}
    .sw {{ padding: 5px; min-height: 54px; }}
    .hex {{ font-size: 9px; }}
    .tag {{ font-size: 9px; }}
  }}
</style>
</head>
<body>
<header>
  <h1>hearthglass — 18 Hermes Desktop skins</h1>
  <p>Nine families, a dark and a light face each, straight from
  <code>lua/hearthglass/themes.lua</code>. Each strip is the palette that face
  ships: surface, body ink, muted, rule, hero, gold, green, red, blue and
  terracotta.</p>
</header>
{chr(10).join(rows)}
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main(argv: list[str]) -> int:
    skins = build_skins()
    outputs: dict[Path, str] = {
        SKINS / f"{name}.yaml": yaml_text(skin) for name, skin in skins.items()
    }
    outputs[PREVIEW] = preview_html(skins)

    if "--check" in argv:
        stale = [str(path.relative_to(REPO)) for path, text in outputs.items()
                 if not path.is_file() or path.read_text() != text]
        if stale:
            print("hermes: stale output, run python3 hermes/build.py", file=sys.stderr)
            for path in stale:
                print("  " + path, file=sys.stderr)
            return 1
        print(f"hermes: {len(skins)} skins and preview.html are up to date")
        return 0

    SKINS.mkdir(parents=True, exist_ok=True)
    for path, text in outputs.items():
        path.write_text(text)
    print(f"wrote {len(skins)} skins to hermes/skins/ and hermes/preview.html")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
