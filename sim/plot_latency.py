#!/usr/bin/env python3
"""Draw results/latency_flood.csv as an SVG bar chart (no extra libraries)."""
import csv
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = os.path.join(ROOT, "results")

# (label, upper limit in microseconds, not included)
BINS = [("&lt; 1", 1), ("1–2", 2), ("2–5", 5), ("5–10", 10), ("10–20", 20),
        ("20–50", 50), ("50–100", 100), ("≥ 100", float("inf"))]

WIDTH, HEIGHT = 760, 440
LEFT, RIGHT, TOP, BOTTOM = 48, 24, 92, 64
SURFACE, INK, MUTED, GRID, BAR = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df", "#2a78d6"


def text(x, y, body, size=13, fill=MUTED, anchor="middle", weight=400):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" '
            f'text-anchor="{anchor}" font-weight="{weight}">{body}</text>')


def bar(x, y, width, height):
    r = min(4, height)  # rounded top, square on the baseline
    return (f'<path fill="{BAR}" d="M{x:.1f},{y + height:.1f} v{r - height:.1f} '
            f'q0,{-r} {r},{-r} h{width - 2 * r:.1f} q{r},0 {r},{r} v{height - r:.1f} z"/>')


def main():
    counts = [0] * len(BINS)
    with open(os.path.join(RESULTS, "latency_flood.csv")) as f:
        for row in csv.DictReader(f):
            us = int(row["latency_us"])
            counts[next(i for i, (_, top) in enumerate(BINS) if us < top)] += int(row["count"])
    with open(os.path.join(RESULTS, "latency.json")) as f:
        s = json.load(f)["flood"]
    total = sum(counts)
    percent = [100 * c / total for c in counts]

    plot_h = HEIGHT - TOP - BOTTOM
    base = TOP + plot_h
    slot = (WIDTH - LEFT - RIGHT) / len(BINS)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" '
           f'width="{WIDTH}" height="{HEIGHT}" font-family="system-ui, sans-serif">',
           f'<rect width="100%" height="100%" fill="{SURFACE}"/>',
           text(LEFT, 30, "Time per message inside the gateway, under flood (Linux)",
                18, INK, "start", 600),
           text(LEFT, 52, f"{int(s['messages']):,} messages · average {s['avg_us']:.1f} µs · "
                f"99% within {s['p99_us']:.1f} µs · slowest {s['max_us']:.1f} µs",
                13, MUTED, "start")]
    for tick in (0, 25, 50, 75, 100):
        y = base - plot_h * tick / 100
        out.append(f'<line x1="{LEFT}" x2="{WIDTH - RIGHT}" y1="{y}" y2="{y}" stroke="{GRID}"/>')
        out.append(text(LEFT - 8, y + 4, f"{tick}%", 12, MUTED, "end"))
    for i, ((label, _), p, c) in enumerate(zip(BINS, percent, counts)):
        x = LEFT + i * slot + slot * 0.2
        h = plot_h * p / 100
        if c:
            h = max(h, 1.5)  # a few messages must still be visible
            out.append(bar(x, base - h, slot * 0.6, h))
        shown = "0" if not c else f"{p:.1f}%" if p >= 0.1 else "&lt;0.1%"
        out.append(text(x + slot * 0.3, base - h - 8, shown, 12, INK))
        out.append(text(x + slot * 0.3, base + 20, label))
    out.append(text(LEFT + (WIDTH - LEFT - RIGHT) / 2, HEIGHT - 18,
                    "processing time, microseconds"))
    out.append("</svg>")
    with open(os.path.join(RESULTS, "latency_flood.svg"), "w") as f:
        f.write("\n".join(out))
    print("wrote results/latency_flood.svg")


if __name__ == "__main__":
    main()
