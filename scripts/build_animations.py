#!/usr/bin/env python3
"""Pre-render the hero and Arsenal animations to GIF.

Run by hand after editing assets/hero-v7.svg or assets/stack-v6.svg:

    pip install pillow
    python scripts/build_animations.py

Animated SVGs are drawn by each viewer, and GitHub's mobile client ghosts or
ignores them. A GIF carries finished frames, so every device shows the same
picture, and one that cannot animate still shows a complete first frame.
Needs Chrome, Chromium or Edge (set CHROME to its path if it is not found).
"""

from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter

ASSETS = Path(__file__).resolve().parent.parent / "assets"
FRAMES = 75
DELAY_MS = 80  # GIF time is in 10 ms steps; under 20 ms some viewers slow down
PER_SHEET = 8
CLEAR = 255  # palette slot kept for the transparent corners
CHROMES = (
    os.environ.get("CHROME", ""),
    "google-chrome",
    "chromium",
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
)


def swap(svg: str, old: str, new: str) -> str:
    if svg.count(old) != 1:
        raise SystemExit(f"expected exactly one {old!r} in the source SVG")
    return svg.replace(old, new)


def bump(t: float, start: float, length: float) -> float:
    """Smooth 0 -> 1 -> 0 pulse inside [start, start + length], else 0."""
    x = (t - start) / length
    return math.sin(math.pi * x) ** 2 if 0 < x < 1 else 0.0


def hero(svg: str, t: float) -> str:
    """One hero frame; t runs 0..1 and every motion is periodic in it."""
    turn = 2 * math.pi * t

    # hanging spider drops and climbs back
    drop = 17 * (1 - math.cos(turn))
    svg = swap(svg, 'width="1" height="112"', f'width="1" height="{112 + drop:.2f}"')
    svg = swap(svg, "translate(790 130)", f"translate(790 {130 + drop:.2f})")
    # corner spider sways
    svg = swap(svg, "rotate(22)", f"rotate({22 + 7 * math.sin(turn):.2f})")
    # lenses squint once, about their own centre line
    squint = 1.1286 * (1 - 0.5 * bump(t, 0.40, 0.16))
    svg = swap(svg, 'transform="scale(1 1.1286)"',
               f'transform="translate(0 {5 * (1.1286 - squint):.3f}) scale(1 {squint:.4f})"')
    # spider-sense: dashed ring turns by whole dashes, two waves leave the mask
    svg = swap(svg, 'r="205" stroke-dasharray="1.5 9"',
               'r="205" pathLength="1291.5" stroke-dasharray="1.5 9" '
               f'transform="rotate({360 * 5 / 123 * t:.3f} 1008 232)"')
    waves = ""
    for offset in (0.0, 0.5):
        p = (t + offset) % 1
        waves += (f'<circle cx="1008" cy="232" r="{168 + 50 * p:.2f}" fill="none" stroke="#FF6B6B" '
                  f'stroke-width="2" stroke-opacity="{0.6 * math.sin(math.pi * p) * (1 - p):.3f}"/>')
    svg = swap(svg, '<g stroke="#D9232E" stroke-opacity=".2" fill="none">',
               waves + '<g stroke="#D9232E" stroke-opacity=".2" fill="none">')
    svg = swap(svg, '<circle cx="1010" cy="404" r="3.5" fill="#D9232E"/>',
               f'<circle cx="1010" cy="404" r="4" fill="#FF3A41" fill-opacity="{0.65 + 0.35 * math.cos(2 * turn):.3f}"/>')
    # a glint crosses the red rule
    x = 78 - 30 + 150 * min(t / 0.3, 1)
    left, right = max(x, 78), min(x + 30, 198)
    if right > left:
        bar = '<rect x="78" y="330" width="120" height="4" fill="#D9232E"/>'
        svg = swap(svg, bar, bar + f'<rect x="{left:.1f}" y="330" width="{right - left:.1f}" height="4" fill="#FFB4B4"/>')
    return svg


def stack(svg: str, t: float) -> str:
    """One Arsenal frame: tile borders light up in a diagonal wave."""
    parts = svg.split('stroke-opacity=".7" stroke-width="2"/>')
    if len(parts) != 16:
        raise SystemExit("expected 15 tiles in the Arsenal SVG")
    out = parts[0]
    for index, part in enumerate(parts[1:]):
        lit = bump(t, 0.08 + 0.1 * (index % 5 + index // 5), 0.24)
        out += f'stroke-opacity="{0.55 + 0.45 * lit:.3f}" stroke-width="{2 + 2 * lit:.2f}"/>' + part
    return out


def browser() -> str:
    for name in CHROMES:
        path = name and (shutil.which(name) or (name if Path(name).is_file() else ""))
        if path:
            return path
    raise SystemExit("Chrome, Chromium or Edge not found; set CHROME to its path")


def shoot(frames: list[str], width: int, height: int) -> list[Image.Image]:
    """Rasterize SVG frames, several per screenshot because startup is slow."""
    chrome = browser()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)

        def sheet(start: int) -> list[Image.Image]:
            batch = frames[start : start + PER_SHEET]
            tags = ""
            for i, svg in enumerate(batch, start):
                (root / f"{i}.svg").write_text(svg, encoding="utf-8")
                tags += f'<img src="{i}.svg" width="{width}" height="{height}">'
            page, shot = root / f"p{start}.html", root / f"p{start}.png"
            page.write_text(f"<style>body{{margin:0}}img{{display:block}}</style>{tags}", encoding="utf-8")
            subprocess.run(
                [chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                 "--force-device-scale-factor=1", "--default-background-color=00000000",
                 f"--user-data-dir={root / f'u{start}'}", f"--window-size={width},{height * PER_SHEET}",
                 f"--screenshot={shot}", page.as_uri()],
                check=True, capture_output=True, timeout=90,
            )
            with Image.open(shot) as image:
                full = image.convert("RGBA")
            return [full.crop((0, i * height, width, (i + 1) * height)) for i in range(len(batch))]

        with ThreadPoolExecutor(4) as pool:
            return [f for part in pool.map(sheet, range(0, len(frames), PER_SHEET)) for f in part]


def encode(shots: list[Image.Image], svg: str, target: Path) -> None:
    width, height = shots[0].size
    rgb = [shot.convert("RGB") for shot in shots]
    # one palette for every frame, so colours cannot shift between frames
    sample = Image.new("RGB", (width, height * 5))
    for i in range(5):
        sample.paste(rgb[i * len(rgb) // 5], (0, i * height))
    # reserve exact slots for the artwork's own colours, so text and icons stay solid
    exact = sorted(set(re.findall(r'(?:fill|stroke)="#([0-9A-Fa-f]{6})"', svg)))
    colors = sample.quantize(CLEAR - len(exact), method=Image.Quantize.MEDIANCUT).getpalette()
    palette = Image.new("P", (1, 1))
    palette.putpalette(colors[: 3 * (CLEAR - len(exact))] + list(bytes.fromhex("".join(exact))))
    base = rgb[0].quantize(palette=palette, dither=Image.Dither.FLOYDSTEINBERG)
    corners = shots[0].getchannel("A").point(lambda a: 255 if a < 128 else 0)

    output = []
    for frame in rgb:
        # Reuse frame 0's pixels wherever nothing moved: no dither shimmer, small file.
        r, g, b = ImageChops.difference(frame, rgb[0]).split()
        moved = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v > 5 else 0)
        indexed = base.copy()
        indexed.paste(frame.quantize(palette=palette, dither=Image.Dither.FLOYDSTEINBERG),
                      mask=moved.filter(ImageFilter.MaxFilter(3)))
        indexed.paste(CLEAR, mask=corners)
        output.append(indexed)
    output[0].save(target, save_all=True, append_images=output[1:], duration=DELAY_MS, loop=0,
                   transparency=CLEAR, disposal=1, optimize=True)
    print(f"wrote assets/{target.name} ({target.stat().st_size / 1e6:.2f} MB)")


def main() -> None:
    for source, animate, size in (("hero-v7", hero, (1280, 460)), ("stack-v6", stack, (1280, 656))):
        svg = (ASSETS / f"{source}.svg").read_text(encoding="utf-8")
        frames = [animate(svg, i / FRAMES) for i in range(FRAMES)]
        encode(shoot(frames, *size), svg, ASSETS / f"{source}.gif")


if __name__ == "__main__":
    main()
