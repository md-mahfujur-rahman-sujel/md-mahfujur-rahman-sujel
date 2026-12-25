#!/usr/bin/env python3
"""Pre-render the animated README scene (assets/scene/*.webp).

The README is one tall scene cut into slices so each part can carry its own
link. A web thread runs down x = RAIL through every slice, and light travels
along it at one speed, so the slices read as a single picture.

Run by hand after changing the art or text (name slices to build only those):

    pip install pillow
    python scripts/build_scene.py [slice ...]

Why pre-rendered WebP: GitHub's mobile client ghosts animated SVGs, and GitHub
hides .gif files until its player script loads. Each slice also gets a still
for visitors who ask for reduced motion.
Needs Chrome, Chromium or Edge (set CHROME to its path if it is not found).
"""

from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

ASSETS = Path(__file__).resolve().parent.parent / "assets"
FRAMES, DELAY_MS = 100, 60  # one 6 s loop
PER_SHEET = 8
BG = "#0D1117"  # GitHub's dark page colour, so the scene has no visible edges
RAIL = 40
TEXT, MUTED = "#F5F8FC", "#A8B5C7"
GAP, TRAVEL = 360, 1440  # light spacing and distance per loop (a multiple of GAP)
CHROMES = (
    os.environ.get("CHROME", ""),
    "google-chrome",
    "chromium",
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
)


# ---------------------------------------------------------------- motion

def bump(t: float, start: float, length: float) -> float:
    """Smooth 0 -> 1 -> 0 pulse over [start, start + length], wrapping at 1."""
    x = ((t - start) % 1) / length
    return math.sin(math.pi * x) ** 2 if x < 1 else 0.0


def ramp(t: float, start: float, end: float) -> float:
    """Smooth 0 -> 1 between start and end."""
    x = min(max((t - start) / (end - start), 0), 1)
    return x * x * (3 - 2 * x)


def hold(t: float, start: float, end: float, soft: float = 0.05) -> float:
    """Ease in at start, stay at 1, ease out by end."""
    return ramp(t, start, start + soft) * (1 - ramp(t, end - soft, end))


def tri(x: float) -> float:
    """Triangle wave 0 -> 1 -> 0 with period 1."""
    x %= 1
    return 2 * x if x < 0.5 else 2 - 2 * x


# ---------------------------------------------------------------- drawing

def label(x, y, size, value, fill=TEXT, weight=400, anchor="start", extra="") -> str:
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" fill="{fill}" '
            f'text-anchor="{anchor}" {extra}>{value}</text>')


def rail(t: float, top: int, height: int, start: int = 0) -> str:
    """The thread, with lights falling along it. `top` is the slice's page offset."""
    out = (f'<path d="M{RAIL} {start}V{height}" stroke="#C7D3E3" stroke-opacity=".38" stroke-width="2.5"/>'
           '<defs><linearGradient id="light" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FF6B6B" stop-opacity="0"/>'
           '<stop offset="1" stop-color="#FF6B6B"/></linearGradient></defs>')
    first = (TRAVEL * t - top) % GAP - GAP
    for k in range(height // GAP + 3):
        y = first + k * GAP
        out += (f'<rect x="{RAIL - 2.5}" y="{y - 110:.1f}" width="5" height="110" rx="2.5" fill="url(#light)"/>'
                f'<circle cx="{RAIL}" cy="{y:.1f}" r="11" fill="#FF6B6B" fill-opacity=".22"/>'
                f'<circle cx="{RAIL}" cy="{y:.1f}" r="5" fill="#FFE3E3"/>')
    return out


def arrival(t: float, top: int, y: float) -> float:
    """1 just as a light reaches height y of this slice, then fading."""
    since = (TRAVEL * t - top - y) % GAP / GAP
    return (1 - since) ** 2


def node(t: float, top: int, y: float, color: str) -> str:
    hit = arrival(t, top, y)
    return (f'<circle cx="{RAIL}" cy="{y}" r="{12 + 22 * (1 - hit):.1f}" fill="none" stroke="{color}" stroke-width="2.5" stroke-opacity="{hit * .8:.3f}"/>'
            f'<circle cx="{RAIL}" cy="{y}" r="11" fill="{BG}" stroke="{color}" stroke-width="4"/>'
            f'<circle cx="{RAIL}" cy="{y}" r="5" fill="{color}" fill-opacity="{.35 + .65 * hit:.3f}"/>')


def heading(t: float, top: int, y: float, value: str) -> str:
    return (node(t, top, y - 18, "#FF6B6B") + f'<path d="M{RAIL + 12} {y - 18}H92" stroke="#C7D3E3" stroke-opacity=".38" stroke-width="2.5"/>'
            + label(104, y, 56, value, weight=800))


def svg(width: int, height: int, body: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
            f'font-family="Segoe UI,Roboto,Arial,sans-serif"><rect width="{width}" height="{height}" fill="{BG}"/>{body}</svg>')


# ---------------------------------------------------------------- slices

def swap(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise SystemExit(f"expected exactly one {old!r} in the source art")
    return source.replace(old, new)


def hero(t: float, top: int) -> str:
    s = (ASSETS / "source" / "hero.svg").read_text(encoding="utf-8")
    turn = 2 * math.pi * t
    drop = 48 * (1 - math.cos(turn))
    s = swap(s, 'width="1" height="112"', f'width="1.5" height="{112 + drop:.2f}"')
    s = swap(s, "translate(790 130)", f"translate(790 {130 + drop:.2f}) rotate({5 * math.sin(2 * turn):.2f}) scale(1.25)")
    s = swap(s, "rotate(22)", f"rotate({22 + 14 * math.sin(2 * turn):.2f})")
    # the mask breathes and tilts; the lenses narrow twice
    s = swap(s, "translate(0 -2) scale(2.08)",
             f"translate(0 {-2 + 5 * math.sin(turn):.2f}) rotate({2.2 * math.sin(turn + 1):.2f}) scale({2.08 + .035 * math.sin(2 * turn):.4f})")
    squint = 1.1286 * (1 - 0.55 * max(bump(t, 0.30, 0.13), bump(t, 0.46, 0.13)))
    s = swap(s, 'transform="scale(1 1.1286)"', f'transform="translate(0 {5 * (1.1286 - squint):.3f}) scale(1 {squint:.4f})"')
    ring = '<g stroke="#D9232E" stroke-opacity=".2" fill="none">'
    waves = ""
    for k in range(3):
        p = (t * 2 + k / 3) % 1 if k < 3 else 0
        waves += (f'<circle cx="1008" cy="232" r="{168 + 56 * p:.2f}" fill="none" stroke="#FF6B6B" stroke-width="2.5" '
                  f'stroke-opacity="{.75 * math.sin(math.pi * p) * (1 - p):.3f}"/>')
    s = swap(s, ring, waves + ring)
    # signals run down the big web
    web = re.search(r'<path d="(M1352 -70L[^"]+)"/>', s)
    strands = ""
    for k, end in enumerate(re.findall(r"L([\d.]+ [\d.-]+)", web.group(1))[:7]):
        strands += (f'<path d="M1352 -70L{end}" pathLength="1000" stroke="#FF6B6B" stroke-opacity=".9" stroke-width="2.4" '
                    f'stroke-linecap="round" stroke-dasharray="70 930" stroke-dashoffset="{-1000 * ((2 * t + k * .37) % 1):.1f}"/>')
    s = swap(s, web.group(0), web.group(0) + strands)
    # colour sweeps across the name
    x = -300 + 1500 * ramp(t, 0.02, 0.5)
    sheen = (f'<defs><linearGradient id="sheen" gradientUnits="userSpaceOnUse" x1="{x:.1f}" y1="150" x2="{x + 240:.1f}" y2="210">'
             '<stop offset="0" stop-color="#FF6B6B" stop-opacity="0"/><stop offset=".5" stop-color="#FF6B6B"/>'
             '<stop offset="1" stop-color="#FF6B6B" stop-opacity="0"/></linearGradient></defs>'
             '<text class="s" x="76" y="220" font-size="84" font-weight="800" letter-spacing="-1.5" fill="url(#sheen)">MD MAHFUJUR</text>'
             '<text class="s" x="76" y="302" font-size="84" font-weight="800" letter-spacing="-1.5" fill="url(#sheen)">RAHMAN</text>')
    tail = s.rindex("</g>")
    return s[:tail] + sheen + rail(t, top, 460) + s[tail:]


def button(t: float, top: int, name: str, x: int, with_rail: bool) -> str:
    glow = bump(t, 0.1 if with_rail else 0.35, 0.4)
    body = f'<path d="M{RAIL if with_rail else 0} 60H{x if with_rail else 640}" stroke="#C7D3E3" stroke-opacity=".38" stroke-width="2.5"/>'
    if with_rail:
        body += '<path d="M610 60H640" stroke="#C7D3E3" stroke-opacity=".38" stroke-width="2.5"/>' + rail(t, top, 120) + node(t, top, 60, "#FF6B6B")
    else:
        body = f'<path d="M0 60H{x}" stroke="#C7D3E3" stroke-opacity=".38" stroke-width="2.5"/>'
    width = 506
    body += (f'<rect x="{x}" y="16" width="{width}" height="88" rx="44" fill="#D9232E" fill-opacity="{.16 + .3 * glow:.3f}" stroke="#FF6B6B" stroke-width="3" stroke-opacity="{.55 + .45 * glow:.3f}"/>'
             + label(x + width / 2 - 18, 75, 44, name, weight=700, anchor="middle")
             + f'<g transform="translate({x + width / 2 + 12 * len(name) + 18:.1f} {60 - 5 * glow:.1f})"><path d="M-9 9L9 -9M-6 -9H9V6" fill="none" stroke="{TEXT}" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round"/></g>')
    return svg(640, 120, body)


def telelink_scene(t: float, c: str) -> str:
    """Pressing the phone's d-pad moves the highlight on the TV."""
    spots = [(0, 0), (1, 0), (2, 0), (2, 1), (1, 1), (0, 1)]
    keys = [(1, 0), (1, 0), (0, 1), (-1, 0), (-1, 0), (0, -1)]
    step = int(t * 6) % 6
    p = t * 6 % 1
    go = ramp(p, 0.3, 0.6)
    a, b = spots[step], spots[(step + 1) % 6]
    cx, cy = a[0] + (b[0] - a[0]) * go, a[1] + (b[1] - a[1]) * go
    out = '<rect x="24" y="34" width="286" height="190" rx="14" fill="#05070D" stroke="#C7D3E3" stroke-width="4"/><path d="M130 224l-12 24h98l-12-24" fill="#2A3B5C"/>'
    for i, color in enumerate(("#D9232E", "#22D3EE", "#FFC857", "#6DB33F", "#9B7BE0", "#4FA3E3")):
        x, y = 40 + i % 3 * 88, 52 + i // 3 * 80
        out += f'<rect x="{x}" y="{y}" width="78" height="70" rx="8" fill="{color}" fill-opacity=".45"/>'
    out += f'<rect x="{36 + cx * 88:.1f}" y="{48 + cy * 80:.1f}" width="86" height="78" rx="11" fill="#FFFFFF" fill-opacity=".16" stroke="#FFFFFF" stroke-width="5"/>'
    out += '<rect x="338" y="96" width="98" height="222" rx="18" fill="#101A2E" stroke="#C7D3E3" stroke-width="4"/>'
    press = bump(p, 0.05, 0.45)
    out += f'<circle cx="387" cy="184" r="36" fill="{c}" fill-opacity=".22" stroke="{c}" stroke-width="3"/>'
    dx, dy = keys[step]
    out += f'<circle cx="{387 + dx * 23}" cy="{184 + dy * 23}" r="{6 + 6 * press:.1f}" fill="#FFFFFF" fill-opacity="{.3 + .7 * press:.2f}"/>'
    out += f'<circle cx="368" cy="262" r="9" fill="{c}"/><circle cx="406" cy="262" r="9" fill="#FF6B6B"/>'
    for k in range(3):
        q = min(max(p * 1.6 - k * .2, 0), 1)
        out += f'<path d="M{373 - k * 12} {80 - k * 10}A{20 + k * 15} {20 + k * 15} 0 0 1 {401 + k * 12} {80 - k * 10}" fill="none" stroke="{c}" stroke-width="5" stroke-linecap="round" stroke-opacity="{math.sin(math.pi * q):.2f}"/>'
    return out


def apex_scene(t: float, c: str) -> str:
    """A ball clears bricks and the paddle keeps up."""
    left, right, high, low = 30, 420, 112, 288
    ball = lambda s: (left + (right - left) * tri(2 * s + .13), low - (low - high) * tri(3 * s))
    x, y = ball(t)
    back = 1 - ramp(t, 0.93, 1.0)
    out = ""
    hits = [((k + .5) / 3, ball((k + .5) / 3)[0]) for k in range(3)]
    for i in range(12):
        bx, by = 22 + i % 6 * 69, 28 + i // 6 * 38
        gone, flash = 0.0, 0.0
        for when, at in hits:
            if i >= 6 and bx - 4 <= at < bx + 65:
                gone, flash = ramp(t, when, when + .05) * back, bump(t, when, .1) if t >= when else 0
        color = ("#FF6B6B", "#FFC857", "#6DB33F", c, "#9B7BE0", "#4FA3E3")[(i + i // 6) % 6]
        out += f'<rect x="{bx}" y="{by}" width="61" height="28" rx="6" fill="{color}" fill-opacity="{.9 * (1 - gone):.3f}"/>'
        if flash:
            out += f'<circle cx="{bx + 30}" cy="{by + 14}" r="{18 + 26 * flash:.1f}" fill="none" stroke="#FFFFFF" stroke-width="4" stroke-opacity="{flash:.2f}"/>'
    for k in range(5, 0, -1):
        gx, gy = ball(t - k * .008)
        out += f'<circle cx="{gx:.1f}" cy="{gy:.1f}" r="{12 - k * 1.5:.1f}" fill="{c}" fill-opacity="{.4 - k * .06:.2f}"/>'
    out += f'<circle cx="{x:.1f}" cy="{y:.1f}" r="12" fill="#FFFFFF"/>'
    paddle = min(max(x, 72), 378)
    return out + f'<rect x="{paddle - 52:.1f}" y="304" width="104" height="16" rx="8" fill="{c}"/>'


def unrot_scene(t: float, c: str) -> str:
    """Timer runs down, the sum is solved, the apps come back."""
    left = 1 - ramp(t, 0.04, 0.44) if t < .94 else ramp(t, 0.94, 1.0)
    free = hold(t, 0.66, 1.0, 0.07)
    out = '<rect x="30" y="16" width="176" height="318" rx="26" fill="#101A2E" stroke="#C7D3E3" stroke-width="4"/>'
    for i, color in enumerate(("#FF6B6B", "#FFC857", "#6DB33F", "#22D3EE", "#9B7BE0", "#4FA3E3")):
        x, y = 50 + i % 3 * 49, 208 + i // 3 * 54
        out += f'<rect x="{x}" y="{y - 6 * bump(t, .68 + i * .025, .12):.1f}" width="40" height="40" rx="10" fill="#33425F"/>'
        out += f'<rect x="{x}" y="{y - 6 * bump(t, .68 + i * .025, .12):.1f}" width="40" height="40" rx="10" fill="{color}" fill-opacity="{free:.3f}"/>'
    around = 2 * math.pi * 58
    out += (f'<circle cx="118" cy="112" r="58" fill="none" stroke="#2A3B5C" stroke-width="11"/>'
            f'<circle cx="118" cy="112" r="58" fill="none" stroke="{c}" stroke-width="11" stroke-linecap="round" transform="rotate(-90 118 112)" '
            f'stroke-dasharray="{around * left:.1f} {around + 9:.1f}" stroke-opacity="{1 if left > .01 else 0}"/>')
    out += (f'<g transform="translate(118 116)"><path d="M-14 -4V-15A14 14 0 0 1 14 -15V-4" fill="none" stroke="#FFFFFF" stroke-width="6" transform="rotate({-38 * free:.1f} -14 -4)"/>'
            f'<rect x="-22" y="-5" width="44" height="33" rx="7" fill="{"#6DD58C" if free > .5 else "#FFFFFF"}"/></g>')
    ask = hold(t, 0.40, 0.98)
    solved = hold(t, 0.56, 0.98)
    out += f'<g opacity="{ask:.3f}"><path d="M222 96h198a14 14 0 0 1 14 14v124a14 14 0 0 1 -14 14h-184a14 14 0 0 1 -14 -14z" fill="#FFFFFF" fill-opacity=".08" stroke="{c}" stroke-width="3"/>'
    out += label(328, 158, 46, "7 × 8", weight=800, anchor="middle")
    out += label(328, 222, 54, "= ?", MUTED, 800, "middle", f'opacity="{1 - solved:.3f}"')
    out += label(328, 222, 54, "= 56", "#6DD58C", 800, "middle", f'opacity="{solved:.3f}"') + "</g>"
    wait = 1 - ramp(t, .36, .42) if t < .5 else ramp(t, .97, 1)
    return out + f'<g opacity="{wait:.3f}">' + label(328, 166, 40, "Focus", weight=800, anchor="middle") + label(328, 210, 32, "stay locked", MUTED, 400, "middle") + "</g>"


def oppzy_scene(t: float, c: str) -> str:
    """Paper planes carry each student to a match."""
    out = ""
    colors = ("#FFC857", "#FF6B6B", "#6DD58C")
    pairs = ((0, 1), (1, 2), (2, 0))
    for i in range(3):
        y = 66 + i * 109
        out += f'<circle cx="62" cy="{y}" r="38" fill="{colors[i]}" fill-opacity=".2" stroke="{colors[i]}" stroke-width="4"/><circle cx="62" cy="{y - 9}" r="11" fill="{colors[i]}"/><path d="M40 {y + 23}a22 19 0 0 1 44 0z" fill="{colors[i]}"/>'
    done = {}
    for k, (a, b) in enumerate(pairs):
        begin = .04 + k * .27
        p = ramp(t, begin, begin + .22)
        fade = 1 - ramp(t, .93, .99)
        y0, y1 = 66 + a * 109, 66 + b * 109
        q = 1 - p
        at = lambda u: (104 + (290 - 104) * u, (1 - u) ** 2 * (1 + 2 * u) * y0 + u * u * (3 - 2 * u) * y1)
        pts = " ".join(f"{at(p * j / 24)[0]:.1f},{at(p * j / 24)[1]:.1f}" for j in range(25))
        out += f'<polyline points="{pts}" fill="none" stroke="{colors[a]}" stroke-width="5" stroke-linecap="round" stroke-dasharray="3 11" stroke-opacity="{fade if p else 0:.3f}"/>'
        done[b] = (ramp(t, begin + .2, begin + .26) * fade, colors[a])
        if 0 < p < 1:
            (x, y), (x2, y2) = at(p), at(min(p + .02, 1.02))
            angle = math.degrees(math.atan2(y2 - y, x2 - x))
            out += f'<g transform="translate({x:.1f} {y:.1f}) rotate({angle:.1f})"><path d="M22 0L-18 -17L-9 0L-18 17Z" fill="#FFFFFF"/></g>'
    for i in range(3):
        y, (ok, color) = 66 + i * 109, done[i]
        out += (f'<rect x="298" y="{y - 38}" width="132" height="76" rx="13" fill="#101A2E" stroke="#33425F" stroke-width="4"/>'
                f'<rect x="298" y="{y - 38}" width="132" height="76" rx="13" fill="{color}" fill-opacity="{.2 * ok:.3f}" stroke="{color}" stroke-width="4" stroke-opacity="{ok:.3f}"/>'
                f'<rect x="314" y="{y - 16}" width="56" height="9" rx="4.5" fill="#C7D3E3"/><rect x="314" y="{y + 6}" width="40" height="9" rx="4.5" fill="#5C6B85"/>'
                f'<g transform="translate(400 {y}) scale({ok:.3f})"><circle r="17" fill="{color}"/><path d="M-8 0L-2 7L9 -6" fill="none" stroke="#0A0F1E" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></g>')
    return out


PROJECTS = {
    "telelink": (telelink_scene, "#6C9FE0", "Android TV", ("Tele", "Link"),
                 ("Control your Android TV from", "your phone. No cloud needed."), "Kotlin · Android", "View code"),
    "apex-arcade": (apex_scene, "#22D3EE", "Web", ("Apex ", "Arcade"),
                    ("50 browser games in one place.", "Installable, with offline play."), "React · TypeScript · Vite", "Play it live"),
    "unrot": (unrot_scene, "#9BD8F5", "Android", ("Un", "rot"),
              ("Locks distracting apps. Solve", "math to earn your time back."), "Kotlin · Android", "View code"),
    "oppzy": (oppzy_scene, "#4FA3E3", "Web · Team project", ("Opp", "zy"),
              ("Matches students with internships", "and research opportunities."), "Spring Boot · React · MySQL", "View code"),
}


def project(name: str, t: float, top: int) -> str:
    scene, c, tag, (one, two), lines, stack, action = PROJECTS[name]
    shift = 130 if name == "telelink" else 0
    body = heading(t, top, 78, "Selected work") if shift else ""
    # a side strand feeds light from the thread into the scene
    y = shift + 44
    sent = ramp(t * 2 % 1, 0, .55)
    strand = f"M{RAIL} {y}Q410 {y + 26} 786 {y + 6}"
    hit = bump(t * 2 % 1, .48, .4)
    body += (f'<path d="{strand}" fill="none" stroke="#C7D3E3" stroke-opacity=".3" stroke-width="2.5"/>'
             f'<path d="{strand}" fill="none" pathLength="1000" stroke="{c}" stroke-width="5" stroke-linecap="round" '
             f'stroke-dasharray="110 2000" stroke-dashoffset="{110 - 1110 * sent:.1f}"/>')
    body += rail(t, top, 440 + shift) + node(t, top, y, c)
    body += f'<g transform="translate(0 {shift})">'
    body += label(104, 118, 27, tag, c, 600) + label(101, 190, 74, f'{one}<tspan fill="{c}">{two}</tspan>', weight=800)
    body += label(104, 246, 38, lines[0], "#DCE5F0") + label(104, 294, 38, lines[1], "#DCE5F0")
    body += label(104, 350, 29, stack, MUTED)
    nudge = 9 * bump(t * 2 % 1, .5, .4)
    body += label(104, 404, 32, action, c, 700)
    body += f'<path d="M{282 + nudge:.1f} 393h26m-10 -10l10 10l-10 10" fill="none" stroke="{c}" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round"/>'
    body += (f'<g transform="translate(780 44)"><rect width="458" height="352" rx="24" fill="#0A1020" stroke="{c}" stroke-width="{3 + 2 * hit:.2f}" stroke-opacity="{.4 + .6 * hit:.3f}"/>'
             f'<g transform="translate(4 1)">{scene(t, c)}</g></g></g>')
    return svg(1280, 440 + shift, body)


def arsenal(t: float, top: int) -> str:
    source = (ASSETS / "source" / "arsenal.svg").read_text(encoding="utf-8")
    source = re.sub(r"<style>.*?</style>", "", source, flags=re.S)
    inner = source[source.index("</defs>") + 7 : source.rindex("</svg>")]
    inner = re.sub(r'^\s*<rect x="16"[^>]*fill="url\(#panel\)"/>', "", inner)
    count = 0

    def tile(match: re.Match) -> str:
        nonlocal count
        i, count = count, count + 1
        lit = bump(t * 2 % 1, 0.02 + .11 * (i % 5 + i // 5), .34)
        rect = match.group(1).replace('stroke-opacity=".7" stroke-width="2"',
                                      f'stroke-opacity="{.5 + .5 * lit:.3f}" stroke-width="{2 + 2.4 * lit:.2f}"')
        color = re.search(r'stroke="(#\w+)"', rect).group(1)
        glow = re.sub(r'stroke="[^"]*".*', "/>", rect.replace("url(#tile)", color)).replace("/>", f' fill-opacity="{.2 * lit:.3f}"/>')
        return f'<g transform="translate(0 {-7 * lit:.2f})">{rect}{glow}'

    inner = re.sub(r'<g>\s*(<rect x="\d+" y="\d+" width="160"[^>]*/>)', tile, inner)
    if count != 15:
        raise SystemExit(f"expected 15 tiles in the Arsenal art, found {count}")
    tint = '<defs><linearGradient id="tile" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#141F36"/><stop offset="1" stop-color="#0C1424"/></linearGradient></defs>'
    return svg(1280, 710, tint + rail(t, top, 710) + heading(t, top, 84, "Arsenal")
               + f'<g transform="translate(56 126) scale(1.272)">{inner}</g>')


def heartbeat(t: float, top: int) -> str:
    beat = [(0, 0), (60, 0), (80, -12), (100, 0), (124, 0), (136, 14), (154, -78), (174, 46), (188, 0), (222, 0), (246, -20), (272, 0), (376, 0)]
    points = [(104 + k * 376 + x, 176 + y) for k in range(3) for x, y in beat]
    path = "M" + "L".join(f"{x} {y}" for x, y in points)
    head = 104 + (1128 + 520) * (t * 2 % 1)
    i = next((k for k in range(1, len(points)) if points[k][0] >= head), None)
    dot = ""
    if i:
        (x0, y0), (x1, y1) = points[i - 1], points[i]
        y = y0 + (y1 - y0) * (head - x0) / ((x1 - x0) or 1)
        dot = f'<circle cx="{head:.1f}" cy="{y:.1f}" r="17" fill="#FF6B6B" fill-opacity=".25"/><circle cx="{head:.1f}" cy="{y:.1f}" r="8" fill="#FFE3E3"/>'
    fade = (f'<defs><linearGradient id="beat" gradientUnits="userSpaceOnUse" x1="{head - 520:.1f}" y1="0" x2="{head:.1f}" y2="0">'
            '<stop offset="0" stop-color="#FF6B6B" stop-opacity="0"/><stop offset=".999" stop-color="#FF6B6B"/><stop offset="1" stop-color="#FF6B6B" stop-opacity="0"/></linearGradient></defs>')
    return svg(1280, 250, fade + rail(t, top, 250) + heading(t, top, 78, "Pulse")
               + f'<path d="M{RAIL} 176H104" stroke="#C7D3E3" stroke-opacity=".38" stroke-width="2.5"/>'
               f'<path d="{path}" fill="none" stroke="#2A3B5C" stroke-width="3"/>'
               f'<path d="{path}" fill="none" stroke="url(#beat)" stroke-width="6" stroke-linejoin="round" stroke-linecap="round"/>{dot}')


# name -> (draw, width, height, page offset); offsets keep the lights continuous
SLICES = {
    "hero": (hero, 1280, 460, 0),
    "website": (lambda t, top: button(t, top, "Website", 104, True), 640, 120, 460),
    "linkedin": (lambda t, top: button(t, top, "LinkedIn", 94, False), 640, 120, 460),
    "telelink": (lambda t, top: project("telelink", t, top), 1280, 570, 580),
    "apex-arcade": (lambda t, top: project("apex-arcade", t, top), 1280, 440, 1150),
    "unrot": (lambda t, top: project("unrot", t, top), 1280, 440, 1590),
    "oppzy": (lambda t, top: project("oppzy", t, top), 1280, 440, 2030),
    "arsenal": (arsenal, 1280, 710, 2470),
    "heartbeat": (heartbeat, 1280, 250, 3180),
}

LOSSLESS = {"website", "linkedin"}


# ---------------------------------------------------------------- output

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
            for i, frame in enumerate(batch, start):
                (root / f"{i}.svg").write_text(frame, encoding="utf-8")
                tags += f'<img src="{i}.svg" width="{width}" height="{height}">'
            page, shot = root / f"p{start}.html", root / f"p{start}.png"
            page.write_text(f"<style>body{{margin:0}}img{{display:block}}</style>{tags}", encoding="utf-8")
            command = (
                [chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                 "--force-device-scale-factor=1", "--default-background-color=00000000",
                 f"--user-data-dir={root / f'u{start}'}", f"--window-size={width},{height * PER_SHEET}",
                 f"--screenshot={shot}", page.as_uri()]
            )
            for attempt in range(3):  # a busy machine can make Chrome exit early
                if subprocess.run(command, capture_output=True, timeout=90).returncode == 0 and shot.is_file():
                    break
            else:
                raise SystemExit("Chrome could not render the frames")
            with Image.open(shot) as image:
                full = image.convert("RGBA")
            return [full.crop((0, i * height, width, (i + 1) * height)) for i in range(len(batch))]

        with ThreadPoolExecutor(3) as pool:
            return [f for part in pool.map(sheet, range(0, len(frames), PER_SHEET)) for f in part]


def build(name: str) -> None:
    draw, width, height, top = SLICES[name]
    shots = shoot([draw(i / FRAMES, top) for i in range(FRAMES)], width, height)
    target = ASSETS / "scene" / f"{name}.webp"
    shots[0].save(target, save_all=True, append_images=shots[1:], duration=DELAY_MS, loop=0,
                  kmin=0, kmax=0, method=3,
                  # lossy residue shows on the flat tinted shapes, which are cheap to keep exact
                  lossless=name in LOSSLESS, quality=86 if name == "arsenal" else 78)
    shots[0].save(ASSETS / "scene" / f"{name}-still.webp", quality=90, method=6)
    print(f"wrote assets/scene/{target.name} ({target.stat().st_size / 1e6:.2f} MB)", flush=True)


if __name__ == "__main__":
    for slice_name in sys.argv[1:] or SLICES:
        build(slice_name)
