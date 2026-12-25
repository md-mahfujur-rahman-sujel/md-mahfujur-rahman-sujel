#!/usr/bin/env python3
"""Render the live contribution panel (assets/telemetry.svg).

Phones show this panel at about a third of its size, so it carries few numbers
and no text under 22 units.
"""

from __future__ import annotations

from common import (
    LANG_COLORS,
    USER,
    build_weeks,
    contribution_stats,
    esc,
    fetch_contributions,
    fetch_language_totals,
    spider,
    stamp,
    write_asset,
)

W, H = 840, 640
# Finished size: the panel is the last slice of the scene in build_scene.py, so it
# shares that page colour and carries the thread at the same x.
PAGE_W, PAGE_H, RAIL, SCALE = 1280, 930, 40, 1.5
M = 44
INNER = W - M * 2
WEEKS = 26
CHART_BASE, CHART_H = 392, 120
MUTED = "#A8B5C7"

# The panel stays static: GitHub's mobile client ghosts animated SVGs.
CSS = ".s{font-family:'Segoe UI',system-ui,-apple-system,Roboto,Helvetica,Arial,sans-serif}"


def text(x: float, y: float, size: float, fill: str, value, weight: int = 400, anchor: str = "start") -> str:
    return (
        f'<text class="s" x="{x:.1f}" y="{y}" font-size="{size}" font-weight="{weight}" '
        f'text-anchor="{anchor}" fill="{fill}">{esc(value)}</text>'
    )


def render(days: list[dict], total: int, languages: list[tuple[str, int]]) -> str:
    stats = contribution_stats(days, total)
    weeks = build_weeks(days, WEEKS)
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {PAGE_W} {PAGE_H}" role="img" '
        f'aria-label="GitHub activity for {esc(USER)}: {stats["total"]} contributions in the last year, '
        f'{stats["active_days"]} active days, longest streak {stats["longest"]} days">',
        f"<defs><style>{CSS}</style></defs>",
        f'<path d="M0 0H{PAGE_W}V{PAGE_H - 18}a18 18 0 0 1 -18 18H18a18 18 0 0 1 -18 -18Z" fill="#0D1117"/>',
        f'<path d="M{RAIL} 0V{PAGE_H - 92}" stroke="#C7D3E3" stroke-opacity=".38" stroke-width="2.5"/>',
        spider(RAIL, PAGE_H - 70),
        f'<g transform="translate({100 - M * SCALE} -56) scale({SCALE})">',
    ]

    metrics = (
        (stats["total"], "contributions", "#F5F8FC"),
        (stats["active_days"], "active days", "#FF6B6B"),
        (stats["longest"], "day best streak", "#6C9FE0"),
    )
    for index, (value, label, color) in enumerate(metrics):
        x = M + index * INNER / 3
        out.append(text(x, 124, 92, color, value, 800))
        out.append(text(x, 164, 27, MUTED, label))

    out.append(text(M, 238, 24, "#E7EEF7", f"Last {WEEKS} weeks", 600))
    peak = max((week["total"] for week in weeks), default=0) or 1
    step = INNER / WEEKS
    for index, week in enumerate(weeks):
        height = 6 + week["total"] / peak * (CHART_H - 6) if week["total"] else 6
        color = "#1E2C48" if not week["total"] else "#FF6B6B" if week["total"] == peak else "#D9232E"
        out.append(
            f'<rect x="{M + index * step:.1f}" y="{CHART_BASE - height:.1f}" width="{step - 6:.1f}" '
            f'height="{height:.1f}" rx="3" fill="{color}"/>'
        )

    # languages: one bar, then a two-column legend
    size = sum(count for _, count in languages) or 1
    out.append(text(M, 456, 24, "#E7EEF7", "Languages", 600))
    out.append(f'<clipPath id="bar"><rect x="{M}" y="474" width="{INNER}" height="16" rx="8"/></clipPath>')
    out.append(f'<g clip-path="url(#bar)"><rect x="{M}" y="474" width="{INNER}" height="16" fill="#1E2C48"/>')
    x = float(M)
    for name, count in languages[:4]:
        width = INNER * count / size
        out.append(f'<rect x="{x:.1f}" y="474" width="{max(width - 3, 1):.1f}" height="16" fill="{LANG_COLORS.get(name, "#8FA1B6")}"/>')
        x += width
    out.append("</g>")
    for index, (name, count) in enumerate(languages[:4]):
        x, y = M + index % 2 * INNER / 2, 534 + index // 2 * 40
        out.append(f'<circle cx="{x + 8:.1f}" cy="{y - 8}" r="8" fill="{LANG_COLORS.get(name, "#8FA1B6")}"/>')
        out.append(text(x + 28, y, 25, "#E7EEF7", name))
        out.append(text(x + INNER / 2 - 40, y, 25, MUTED, f"{count / size * 100:.0f}%", anchor="end"))

    out.append(text(W - M, 238, 22, "#8FA1B6", stamp(), anchor="end"))
    out.append("</g></svg>")
    return "".join(out)


def main() -> None:
    days, total = fetch_contributions()
    languages = fetch_language_totals()
    if not days or not languages:
        print("GitHub data unavailable; keeping the last good panel")
        return
    write_asset("telemetry.svg", render(days, total, languages))


if __name__ == "__main__":
    main()
