#!/usr/bin/env python3
"""Audit the hearthglass Hermes Desktop skins.

Two passes, both run from the repository root:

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

Exits 1 on any failure.
"""

from __future__ import annotations

import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build  # noqa: E402  (sibling module, same directory)

HEX = re.compile(r"^#[0-9a-f]{6}$")

BUILTIN_SKINS = {"default", "mono", "slate", "daylight", "poseidon", "sisyphus",
                 "charizard", "ares", "warm-lightmode"}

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

    print("-" * 78)
    if failures:
        for line in failures:
            print("FAIL " + line)
        print(f"{len(failures)} failure(s)")
        return 1
    print(f"{len(skins)} skins checked, no failures")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
