#!/usr/bin/env python3
"""Build the project cards (assets/card-*.png) from assets/covers.

Run by hand after changing a cover or the text below:

    pip install pillow
    python scripts/build_cards.py
"""

from __future__ import annotations

import base64

from build_animations import ASSETS, shoot

W, H = 800, 560
PAD = 10  # transparent margin, so stacked cards never touch
COVER = 330
# slug, cover file, cover background, (x, y, width, height) of the cover art, accent, tag, two lines, stack, action
CARDS = [
    ("telelink", "telelink.svg", "#0A0F1E", (150, 40, 500, 250), "#6C9FE0", "Android TV",
     "Control your Android TV from your", "phone. Local network, no cloud.", "Kotlin · Android", "View code"),
    ("apex-arcade", "apex-arcade.webp", "#0C2A3C", (0, -60, 800, 450), "#22D3EE", "Web",
     "50 browser games in one place.", "Installable, with offline play.", "React · TypeScript · Vite", "Play it live"),
    ("unrot", "unrot.webp", "#1B2C42", (0, -60, 800, 450), "#9BD8F5", "Android",
     "Locks distracting apps. Earn time", "back by solving math challenges.", "Kotlin · Android", "View code"),
    ("oppzy", "oppzy.webp", "#10203F", (-139, -100, 940, 529), "#4FA3E3", "Web · Team",
     "Matches students with internships", "and research opportunities.", "Spring Boot · React · MySQL", "View code"),
]


def card(cover, back, box, accent, tag, line1, line2, stack, action) -> str:
    data = base64.b64encode((ASSETS / "covers" / cover).read_bytes()).decode()
    mime = "image/svg+xml" if cover.endswith(".svg") else "image/webp"
    x, y, w, h = box
    pill = 32 + len(tag) * 12.5
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-PAD} {-PAD} {W + PAD * 2} {H + PAD * 2}" font-family="Segoe UI,Roboto,Arial,sans-serif">
<defs><clipPath id="f"><rect width="{W}" height="{H}" rx="28"/></clipPath><clipPath id="c"><rect width="{W}" height="{COVER}"/></clipPath></defs>
<g clip-path="url(#f)"><rect width="{W}" height="{H}" fill="#0A1223"/>
<g clip-path="url(#c)"><rect width="{W}" height="{COVER}" fill="{back}"/>
<image href="data:{mime};base64,{data}" x="{x}" y="{y}" width="{w}" height="{h}"/></g>
<rect y="{COVER}" width="{W}" height="4" fill="{accent}"/>
<rect x="{W - 28 - pill}" y="26" width="{pill}" height="42" rx="21" fill="#060A13" fill-opacity=".72"/>
<text x="{W - 28 - pill / 2}" y="55" text-anchor="middle" font-size="24" font-weight="600" fill="#E7EEF7">{tag}</text>
<text x="40" y="394" font-size="36" font-weight="600" fill="#F5F8FC">{line1}</text>
<text x="40" y="440" font-size="36" font-weight="600" fill="#F5F8FC">{line2}</text>
<text x="40" y="514" font-size="27" fill="#A8B5C7">{stack}</text>
<text x="724" y="514" text-anchor="end" font-size="27" font-weight="700" fill="{accent}">{action}</text>
<path d="M738 505h20M750 496l9 9-9 9" fill="none" stroke="{accent}" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"/>
<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="27" fill="none" stroke="#2A3B5C" stroke-width="2"/></g></svg>'''


def main() -> None:
    for (slug, *_), image in zip(CARDS, shoot([card(*c[1:]) for c in CARDS], W + PAD * 2, H + PAD * 2)):
        image.save(ASSETS / f"card-{slug}.png", optimize=True)
        print(f"wrote assets/card-{slug}.png")


if __name__ == "__main__":
    main()
