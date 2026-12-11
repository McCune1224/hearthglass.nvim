#!/usr/bin/env python3
"""Audit the hearthglass Hermes Desktop skins.

Three passes, all run from the repository root:

    python3 hermes/audit.py

1. **Contrast.** Every text role the desktop and TUI paint is measured against
   the surface it sits on: body, heading, muted and the syntax slabs clear
   WCAG AA 4.5:1, the status line clears 3:1 for its coloured words and 4.5:1
   for its body text. The thresholds are the ones
   `scripts/audit-contrast.lua` already holds the editor family to, plus the
   Hermes-specific rows.

2. **Shape.** The committed YAML is re-derived and compared byte for byte, so
   a palette change that was not rebuilt fails here. Every colour is checked
   for `#rrggbb` form, the key set for exactness, names for uniqueness and for
   collisions with the desktop's built-in skins.

3. **Plugin.** `hermes/desktop-plugin/plugin.js` is loaded in Node via
   `hermes/check-plugin.mjs` (the sdk import stubbed to the real
   `THEMES_AREA` value). Every registered DesktopTheme is checked against the
   contract in `apps/desktop/src/themes/types.ts` — required colour keys,
   `#rrggbb` values, complete terminal palettes, description length, no
   built-in name collisions — and every slot is compared against the values
   re-derived here from the Lua palette source, so a hand-edited or stale
   plugin cannot drift from `build.py` unnoticed. The committed plugin file
   is also compared byte for byte with a fresh `build.py` generation.

Exits 1 on any failure.
"""

from __future__ import annotations

import json
import math
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build  # noqa: E402  (sibling module, same directory)

HEX = re.compile(r"^#[0-9a-f]{6}$")

BUILTIN_SKINS = {"default", "mono", "slate", "daylight", "warm-lightmode",
                 "poseidon", "sisyphus", "charizard", "ares", "nous-light",
                 "gold"}

AA_TEXT = 4.5
AA_LARGE = 3.0

# (label, foreground key, background key, minimum)
CHECKS = [
    ("body", "ui_text", "background", 7.0),
    ("heading", "banner_title", "background", AA_TEXT),
    ("muted", "banner_dim", "background", AA_TEXT),
    ("accent", "ui_accent", "background", AA_TEXT),
    ("error", "ui_error", "background", AA_TEXT),
    ("ok", "ui_ok", "background", AA_TEXT),
    ("warn", "ui_warn", "background", AA_TEXT),
    ("label", "ui_label", "background", AA_TEXT),
    ("syntax:string", "syntax_string", "background", AA_TEXT),
    ("syntax:number", "syntax_number", "background", AA_TEXT),
    ("syntax:keyword", "syntax_keyword", "background", AA_TEXT),
    ("syntax:comment", "syntax_comment", "background", AA_TEXT),
    ("status:text", "status_bar_text", "status_bar_bg", AA_TEXT),
    ("status:strong", "status_bar_strong", "status_bar_bg", AA_LARGE),
    ("status:good", "status_bar_good", "status_bar_bg", AA_LARGE),
    ("status:warn", "status_bar_warn", "status_bar_bg", AA_LARGE),
    ("status:bad", "status_bar_bad", "status_bar_bg", AA_LARGE),
    ("status:critical", "status_bar_critical", "status_bar_bg", AA_LARGE),
    ("menu:text", "ui_text", "completion_menu_current_bg", AA_TEXT),
    ("selection", "ui_text", "selection_bg", AA_TEXT),
    ("prompt", "prompt", "background", AA_TEXT),
]


def srgb_to_lab(hex_color: str) -> tuple[float, float, float]:
    raw = hex_color.lstrip("#")
    channels = []
    for i in (0, 2, 4):
        value = int(raw[i:i + 2], 16) / 255
        channels.append(value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4)
    r, g, b = channels
    x = (r * 0.4124 + g * 0.3576 + b * 0.1805) / 0.95047
    y = r * 0.2126 + g * 0.7152 + b * 0.0722
    z = (r * 0.0193 + g * 0.1192 + b * 0.9505) / 1.08883

    def f(t: float) -> float:
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116

    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def delta_e(a: str, b: str) -> float:
    return math.dist(srgb_to_lab(a), srgb_to_lab(b))


# ---------------------------------------------------------------------------
# Desktop plugin — cross-check plugin.js against the palette source
# ---------------------------------------------------------------------------

PLUGIN_ID = "hearthglass-themes"


def _check_color_block(label: str, block: dict, failures: list[str]) -> None:
    for key, value in block.items():
        if not isinstance(value, str) or not HEX.match(value):
            failures.append(f"plugin {label}: {key} = {value!r} is not #rrggbb")


def audit_plugin(failures: list[str]) -> int:
    """Load plugin.js in Node and hold every payload to the derivation.

    Returns the number of themes checked (0 when the plugin cannot load).
    The expected values are re-derived here from the same Lua inputs build.py
    reads — the plugin is never compared against build.py's own output alone,
    so drift in build.py's table would still show up against the source.
    """
    plugin_path = build.DESKTOP_PLUGIN
    if not plugin_path.is_file():
        failures.append(f"missing {plugin_path.relative_to(build.REPO)}; "
                        "run python3 hermes/build.py")
        return 0

    # Committed file must be exactly what build.py generates now.
    if plugin_path.read_text() != build.desktop_plugin_js(build.desktop_themes()):
        failures.append(f"{plugin_path.relative_to(build.REPO)} is stale; "
                        "run python3 hermes/build.py")

    extractor = Path(__file__).resolve().parent / "check-plugin.mjs"
    proc = subprocess.run(
        ["node", str(extractor), str(plugin_path)],
        capture_output=True, text=True, timeout=60,
    )
    if proc.returncode != 0:
        failures.append(f"plugin extractor failed (exit {proc.returncode}): "
                        f"{proc.stderr.strip()[:300]}")
        return 0
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as error:
        failures.append(f"plugin extractor output is not JSON: {error}")
        return 0

    if payload.get("id") != PLUGIN_ID:
        failures.append(f"plugin id = {payload.get('id')!r}, expected {PLUGIN_ID!r} "
                        "(must match the install folder name)")
    if not payload.get("name"):
        failures.append("plugin has no display name")

    regs = payload.get("registrations") or []
    if len(regs) != len(build.FAMILY_ORDER):
        failures.append(f"plugin registers {len(regs)} themes, expected "
                        f"{len(build.FAMILY_ORDER)}")

    # Re-derive the expected payload straight from the palette source.
    derived = build.desktop_themes()
    faces = build.faces()
    custom_total = 0
    by_name = {}
    for reg in regs:
        if reg.get("area") != "themes":
            failures.append(f"plugin {reg.get('id')!r}: area = {reg.get('area')!r}, "
                            "expected 'themes' (THEMES_AREA)")
        data = reg.get("data") or {}
        name = data.get("name")
        by_name[name] = data
        if reg.get("id") != name:
            failures.append(f"plugin registration id {reg.get('id')!r} != "
                            f"theme name {name!r}")
        for field in ("name", "label", "description"):
            if not isinstance(data.get(field), str) or not data[field]:
                failures.append(f"plugin {name}: {field} missing or not a string")
        if isinstance(data.get("description"), str) and len(data["description"]) > 60:
            failures.append(f"plugin {name}: description is "
                            f"{len(data['description'])} chars, over the 60-char cap")
        if name in BUILTIN_SKINS:
            failures.append(f"plugin {name}: collides with a built-in desktop theme")

        for block_key in ("colors", "darkColors"):
            block = data.get(block_key) or {}
            for required in build.REQUIRED_DESKTOP_KEYS:
                if required not in block:
                    failures.append(f"plugin {name} {block_key}: missing required "
                                    f"key {required!r}")
            _check_color_block(f"{name} {block_key}", block, failures)

        for term_key in ("terminal", "darkTerminal"):
            block = data.get(term_key) or {}
            missing = [k for k in build.TERMINAL_KEYS if k not in block]
            if missing:
                failures.append(f"plugin {name} {term_key}: missing "
                                f"{', '.join(missing)}")
            _check_color_block(f"{name} {term_key}", block, failures)

        css = data.get("customCSS") or ""
        custom_total += len(css.encode())
        if not css:
            failures.append(f"plugin {name}: customCSS empty")

        # Slot-for-slot equality with the values re-derived from the source.
        expected_theme = derived.get(name or "")
        if expected_theme is None:
            failures.append(f"plugin {name}: not one of the nine families")
            continue
        for block_key in ("colors", "darkColors", "terminal", "darkTerminal"):
            got = data.get(block_key) or {}
            want = expected_theme[block_key]
            for slot, value in want.items():
                if str(got.get(slot, "")).lower() != value.lower():
                    failures.append(f"plugin {name} {block_key}.{slot}: shipped "
                                    f"{got.get(slot)!r}, derivation implies {value!r}")
            extra = sorted(set(got) - set(want))
            if extra:
                failures.append(f"plugin {name} {block_key}: unexpected slots {extra}")
        # Face polarity: each face's sidebar sits on its own paper's side.
        for block_key, face in (("colors", "light"), ("darkColors", "dark")):
            rail = (data.get(block_key) or {}).get("sidebarBackground", "")
            if not rail:
                continue
            paper = faces[name][face]["base7"]
            # Same luminance side of mid-grey as the paper: light rails stay
            # light (~0.8), dark rails stay dark (~0.03).
            if (build.luminance(rail) > 0.5) != (build.luminance(paper) > 0.5):
                failures.append(f"plugin {name} {block_key}: sidebarBackground "
                                f"{rail} sits on the wrong side of {face} "
                                f"paper {paper}")

    for key in build.FAMILY_ORDER:
        if key not in by_name:
            failures.append(f"plugin: family {key} never registered")

    if custom_total > 32768:
        failures.append(f"plugin: customCSS total is {custom_total} bytes, "
                        "over the 32 KiB cap")

    print(f"plugin: {len(regs)} DesktopThemes, {custom_total} bytes customCSS")
    return len(regs)


def main() -> int:
    skins = build.build_skins()
    failures: list[str] = []

    # -- shape ------------------------------------------------------------
    expected = build.COLOR_ORDER
    for name, skin in skins.items():
        colors = skin["colors"]
        if set(colors) != set(expected):
            failures.append(f"{name}: color keys differ from the contract "
                            f"(extra {sorted(set(colors) - set(expected))}, "
                            f"missing {sorted(set(expected) - set(colors))})")
        for key, value in colors.items():
            if not HEX.match(value):
                failures.append(f"{name}: {key} = {value!r} is not #rrggbb")
        if name in BUILTIN_SKINS:
            failures.append(f"{name}: collides with a built-in desktop skin")
        length = len(skin["customCSS"])
        if length > 32768:
            failures.append(f"{name}: customCSS is {length} bytes, over the 32 KiB cap")

    names = [skin["name"] for skin in skins.values()]
    if len(set(names)) != len(names):
        failures.append("duplicate skin names: " + ", ".join(sorted(names)))

    # -- committed output is current --------------------------------------
    for name, skin in skins.items():
        path = build.SKINS / f"{name}.yaml"
        if not path.is_file():
            failures.append(f"missing {path.relative_to(build.REPO)}")
        elif path.read_text() != build.yaml_text(skin):
            failures.append(f"{path.relative_to(build.REPO)} is stale; run python3 hermes/build.py")

    # -- contrast ---------------------------------------------------------
    print("hearthglass → Hermes Desktop contrast")
    print(f"{'skin':<22}{'body':>7}{'head':>7}{'mute':>7}{'stat':>7}{'syn':>7}{'menu':>7}  hero")
    print("-" * 78)
    for name, skin in skins.items():
        colors = skin["colors"]
        measured: dict[str, float] = {}
        failed_here = []
        for label, fg, bg, minimum in CHECKS:
            ratio = build.contrast(colors[fg], colors[bg])
            measured[label] = ratio
            if ratio + 1e-9 < minimum:
                failed_here.append(f"{name}: {label} {colors[fg]} on {colors[bg]} = "
                                   f"{ratio:.2f}:1 < {minimum:.1f}:1")
        syntax_min = min(measured["syntax:string"], measured["syntax:number"],
                         measured["syntax:keyword"], measured["syntax:comment"])
        print(f"{name:<22}{measured['body']:>7.2f}{measured['heading']:>7.2f}"
              f"{measured['muted']:>7.2f}{measured['status:text']:>7.2f}"
              f"{syntax_min:>7.2f}{measured['menu:text']:>7.2f}  {colors['ui_accent']}")
        failures.extend(failed_here)

    # -- families stay visibly distinct -----------------------------------
    # A pair reads alike when its surface and ink are both within a step of one
    # another AND no accent separates them; two warm-paper light faces still
    # read apart when their heroes differ.
    print("-" * 78)
    print("family separation (CIE76 ΔE)")
    accents = ("ui_accent", "ui_label", "ui_ok", "syntax_keyword")
    for face in ("dark", "light"):
        families = [(key, skins[build.skin_name(key, face)]) for key in build.FAMILY_ORDER]
        closest = None
        for index, (key_a, skin_a) in enumerate(families):
            for key_b, skin_b in families[index + 1:]:
                bg = delta_e(skin_a["colors"]["background"], skin_b["colors"]["background"])
                ink = delta_e(skin_a["colors"]["ui_text"], skin_b["colors"]["ui_text"])
                accent = max(delta_e(skin_a["colors"][slot], skin_b["colors"][slot])
                             for slot in accents)
                if closest is None or bg < closest[0]:
                    closest = (bg, key_a, key_b)
                if bg < 4.0 and ink < 8.0 and accent < 8.0:
                    failures.append(f"{key_a}-{face} and {key_b}-{face} read alike "
                                    f"(ΔE bg {bg:.1f}, ink {ink:.1f}, accent {accent:.1f})")
        print(f"  {face}: {len(families)} families, closest surface pair "
              f"{closest[1]}/{closest[2]} ΔE {closest[0]:.1f}")

    themes_checked = audit_plugin(failures)

    print("-" * 78)
    if failures:
        for line in failures:
            print("FAIL " + line)
        print(f"{len(failures)} failure(s)")
        return 1
    print(f"{len(skins)} skins checked, {themes_checked} plugin themes checked, "
          "no failures")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
