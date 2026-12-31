#!/usr/bin/env python3
"""WP-16, WP-20 (AT-SVG-14, 18, 23): the records of a drawing in different sizes and themes. Only the map changes with the size, and only colours with the theme. Strokes of a fixed width have
that width in every size, also where the drawing is stretched. A renderer that can do less gets less, and is told so, and rows that are too short are an answer and no accident."""

from fractions import Fraction as F
import math
import random

import suite         # says where these are
import numpy as np

from assets import asset as folder
from compiler import ERRORS, all_emitted, compiled, emitted, program, svg
from drawing import KINDS

rng = random.Random(20)
STOPS = '<stop offset="0" stop-color="currentColor"/><stop offset="1" stop-color="var(--b, lime)" stop-opacity="0.5"/>'
R = '<rect width="40" height="40" {}/>'


def one(document: str, **more):
    [asset] = compiled([document], both=True, **more)
    assert not isinstance(asset, str), (document, asset)
    return asset


# --- The map from asset space to pixels, next to fractions
modes = ["none"] + [f"x{a}Y{b} {m}" for a in ("Min", "Mid", "Max") for b in ("Min", "Mid", "Max") for m in ("meet", "slice")]
jobs, wants = [], []
for _ in range(60):
    x, y = (round(rng.uniform(-512, 512), 3) for _ in range(2))
    w, h = (round(rng.choice((1, 24, 100, rng.uniform(1, 512))), 3) for _ in range(2))
    documents = compiled([svg(R.format(""), f'viewBox="{x} {y} {w} {h}" preserveAspectRatio="{m}"') for m in modes])
    for mode, a in zip(modes, documents):
        pw, ph = (F(round(64 * rng.choice((16, 24, 100, 512, rng.uniform(1, 4000)))), 64) for _ in range(2))
        jobs.append((a, float(pw), float(ph), 120, 0, 0, 0, 0))
        wants.append((mode, pw, ph))
worst = 0.0
for (a, *_), (mode, pw, ph), e in zip(jobs, wants, all_emitted(jobs)):
    begin, *_, stop = e.records
    assert (begin.kind, stop.kind) == ("Begin", "End")
    view = [F(v) for v in a.view]
    sx, sy = pw / view[2], ph / view[3]
    if mode != "none":
        sx = sy = min(sx, sy) if "meet" in mode else max(sx, sy)
    i, j = (0, 0) if mode == "none" else (("Min", "Mid", "Max").index(mode[1:4]), ("Min", "Mid", "Max").index(mode[5:8]))
    for u in 0, 1:
        for k, (s, whole, v, place) in enumerate(((sx, pw, view[2], i), (sy, ph, view[3], j))):
            want = u * v * s + (whole - v * s) * place / 2 if mode != "none" else u * v * s
            got = F(((a.extent[k] * u * begin.scale[k] + (1 << 26)) >> 27) + begin.shift[k], 64)
            worst = max(worst, abs(float(got - want)))
assert worst <= 2 / 64, worst

# --- Cubic curves as quadratic ones: as near as they have to be, which is half of what an outline may be off, and no more of them than that takes
cubics = [[[rng.uniform(0, 100) for _ in range(2)] for _ in range(4)] for _ in range(400)] + [[[50 + rng.uniform(-r, r) for _ in range(2)] for _ in range(4)] for r in (0.01, 0.1, 1, 5) for _ in range(50)]
path = lambda p: "M{:.6f} {:.6f}C{:.6f} {:.6f} {:.6f} {:.6f} {:.6f} {:.6f}".format(*(v for q in p for v in q))
curved, worst_curve, pieces = compiled([svg(f'<path d="{path(p)}"/>') for p in cubics]), 0.0, 0
for p, a in zip(cubics, curved):
    unit = 2.0 ** a.shift
    corners = np.round(np.array(p), 6) * unit
    v = a.outlines.tolist()
    assert v[0] == 0 and v[-1] == 3 and set(v[3:-1:5]) == {2}
    quads = np.array([v[1:3], *(v[i:i + 2] for k in range(3, len(v) - 1, 5) for i in (k + 1, k + 3))], dtype=float)
    n = len(quads) // 2
    bound = math.sqrt(3) / 36 * math.hypot(*(corners[3] - 3 * corners[2] + 3 * corners[1] - corners[0]))
    assert n == 1 or bound / (n - 1) ** 3 > 0.97 * a.tolerance / 2, (p, n)
    for k in range(n):
        for u in 0.2, 0.5, 0.8:
            x = (k + u) / n
            want = (1 - x) ** 3 * corners[0] + 3 * x * (1 - x) ** 2 * corners[1] + 3 * x * x * (1 - x) * corners[2] + x ** 3 * corners[3]
            got = (1 - u) ** 2 * quads[2 * k] + 2 * u * (1 - u) * quads[2 * k + 1] + u * u * quads[2 * k + 2]
            worst_curve = max(worst_curve, math.hypot(*(got - want)) / (a.tolerance / 2))
    pieces += n
assert worst_curve < 1.03, worst_curve

# --- One asset in all sizes and themes
files = sorted((folder("lucide") / "package/icons").glob("*.svg"))[::7][:250]
icons = compiled([f.read_bytes() for f in files])
assert not any(isinstance(a, str) for a in icons)
sizes = {s: all_emitted([(a, s, s, 120, 0, 0, 0, 0) for a in icons]) for s in (16, 32, 128, 512)}
without_map = lambda e: [(*vars(r).values(),)[:-2] for r in e.records]
for s in 32, 128, 512:
    assert all(without_map(p) == without_map(q) and abs(p.records[0].scale[0] * s / 16 - q.records[0].scale[0]) <= s / 16 for p, q in zip(sizes[16], sizes[s]))
assert all(r.at + r.count <= len(a.outlines) and not r.in_scratch for a, e in zip(icons, sizes[16]) for r in e.records if r.kind == "Path")

theme = one(svg(R.format('fill="currentColor"') + R.format('fill="var(--a)" fill-opacity="0.5"') + R.format('fill="var(--x, red)"') + R.format('fill="var(--x)" stroke="var(--x)"') + R.format('fill="var(--x, var(--a, red))"')
                + f'<linearGradient id="g">{STOPS}</linearGradient>' + R.format('fill="url(#g)"') + '<g color="blue">' + R.format('fill="currentColor"') + R.format('fill="var(--x, currentColor)"') + "</g>"))
assert theme.names == ["--a", "--x", "--b"]
e = emitted(theme, 100, 100, both=True)
name = lambda n: 0xFF000000 + sum(ord(c) * 65793 & 1118481 for c in n)
paths = [r for r in e.records if r.kind == "Path"]
assert [r.color for r in paths if r.gradient is None] == [0xFF112233, name("--a") & 0xFFFFFF | 0x80000000, 0xFFFF0000, 0xFF000000, 0, name("--a"), 0xFF0000FF, 0xFF0000FF], [hex(r.color) for r in paths]
assert e.colours == [0xFF112233, name("--b") & 0xFFFFFF | 0x80000000]

# --- What a renderer can't do
busy = one(svg('<mask id="m"><rect width="50" height="50"/></mask><mask id="n" mask-type="alpha"><rect width="50" height="50"/></mask><radialGradient id="g"><stop/><stop offset="1" stop-color="red"/></radialGradient>'
               '<rect width="40" height="20" fill="url(#g)"/><g mask="url(#m)" style="mix-blend-mode:multiply"><rect width="9" height="9"/><g opacity="0.5"><rect width="9" height="9"/><circle r="5"/></g></g>'))
kinds = lambda e: " ".join(r.kind for r in e.records[1:-1])
full = emitted(busy, 100, 100)
assert not full.degraded and kinds(full) == "Path Layer Path Layer Path Path PopLayer Mask Path EndMask PopLayer" and full.records[2].blend == 1 and full.records[8].luminance
less = [emitted(busy, 100, 100, lacks=bits, both=True) for bits in (1, 2, 4, 8 | 1 << 8, 8)]
assert all(e.degraded for e in less) and not less[0].records[8].luminance and less[1].records[2].blend == 0 and kinds(less[2]) == kinds(full)
assert kinds(less[3]) == "Path Layer Path Path Path PopLayer" and kinds(less[4]) == "Path Path Path Path"
circle = one(svg('<radialGradient id="g"><stop/><stop offset="1" stop-color="red"/></radialGradient><rect width="40" height="40" fill="url(#g)"/>'))
assert not emitted(circle, 100, 100, lacks=7).degraded

# --- Rows that are too short
assert emitted(theme, 100, 100, less_records=1).error == "SinkFull" and emitted(theme, 100, 100, less_colours=1).error == "SinkFull"
line = one(svg('<path d="M10 10H90V90" fill="none" stroke="red" stroke-width="2" vector-effect="non-scaling-stroke"/>'))
needs = min(n for n in range(200) if emitted(line, 100, 100, room=n).error == "None")
assert needs > 9 and all(emitted(line, 100, 100, room=n).error == "ScratchFull" for n in range(needs)) and emitted(line, 0, 100).error == "None" and len(emitted(line, 0, 100).records) == 2

# Rows that grow give the same
dashed = one(svg('<path d="M10 10H90V90" fill="none" stroke="red" stroke-width="2" stroke-dasharray="0.01 0.02" vector-effect="non-scaling-stroke"/>'))
for a, room in (theme, 0), (busy, 0), (line, 512), (dashed, 1 << 18):
    assert emitted(a, 100, 100, room=-1, both=True) == emitted(a, 100, 100, room=room) and emitted(a, 100, 100).error == ("None" if room == 0 else "ScratchFull")

# --- A stroke of a fixed width has it in every size and in both directions
drawing = lambda path, more="": svg(f'<path d="{path}" fill="none" stroke="red" stroke-width="2" vector-effect="non-scaling-stroke" {more}/>', 'viewBox="0 0 100 100" preserveAspectRatio="none"')
PATHS = {"M10 10L90 90": [((10, 10), (90, 90))], "M10 90L50 10L90 90": [((10, 90), (50, 10)), ((50, 10), (90, 90))], "M10 50H90M50 10V90": [((10, 50), (90, 50)), ((50, 10), (50, 90))]}
measured = 0
for path, segments in PATHS.items():
    a = one(drawing(path, 'stroke-linejoin="round" stroke-linecap="round"'))
    for (w, h), scale in (((100, 100), 120), ((1000, 100), 120), ((100, 1000), 120), ((100, 100), 240)):
        e = emitted(a, w, h, scale=scale, room=4096, both=True)
        [r] = [r for r in e.records if r.kind == "Path"]
        assert e.error == "None" and r.in_scratch and r.path == -1
        v, i, corners = e.outlines[r.at:r.at + r.count], 0, []
        while i < len(v):
            if v[i] < 3:
                corners.append(v[i + (3 if v[i] == 2 else 1):][:2])
            i += (3, 3, 5, 1)[v[i]]
        k = [w / a.extent[0], h / a.extent[1]]
        for x, y in corners:
            x, y = x * k[0], y * k[1]
            best = 1e9
            for (x0, y0), (x1, y1) in segments:
                x0, x1, y0, y1 = x0 * w / 100, x1 * w / 100, y0 * h / 100, y1 * h / 100
                t = min(1, max(0, ((x - x0) * (x1 - x0) + (y - y0) * (y1 - y0)) / ((x1 - x0) ** 2 + (y1 - y0) ** 2)))
                best = min(best, math.hypot(x - x0 - t * (x1 - x0), y - y0 - t * (y1 - y0)))
            # The inner border goes through the corner itself, and near it it is near the other line
            half = scale / 120
            at_corner = len(segments) == 2 and math.hypot(x - segments[0][1][0] * w / 100, y - segments[0][1][1] * h / 100) < 3 * half
            assert best <= half + 1 / 16 and (at_corner or best >= half - 1 / 16), (path, w, h, best)
            measured += 1
dashes = emitted(one(drawing("M0 50H100", 'stroke-dasharray="10 10"')), 200, 50, room=4096)
assert sum(v == 0 for v in dashes.outlines[::13]) == 10 or len([r for r in dashes.records if r.kind == "Path"]) == 1

for level in "O0", "O2":
    program.run(level=level)
program.no_floats()
print(f"WP-20 PASS: {len(jobs)} maps are within {worst * 64:.2f} of 1/64 of a pixel, {len(cubics)} cubic curves become {pieces} quadratic ones within {worst_curve:.2f} of what is allowed, {len(icons)} icons have the same outlines in four sizes, themes change colours only, and {measured} points of strokes "
      "are where a width in pixels puts them")
