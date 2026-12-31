#!/usr/bin/env python3
"""WP-11 to WP-13 (AT-SVG-12, 13): dashes and strokes. The covered pixels of strokes with every cap and join, of sharp corners, cusps, loops and dots are compared with
those of resvg; the borders of smooth curves are measured against a fine polyline, and so are the ends of dashes."""

from array import array
import math
from pathlib import Path
import random
import re

from suite import Program, spread
import numpy as np

from coverage import coverage, flattened, resvg

program = Program(Path(__file__).with_suffix(".npk"))
rng = random.Random(13)
ONE = 1 << 24
SIZE = 256
CAPS, JOINS = ["butt", "round", "square"], ["miter", "miter-clip", "round", "bevel"]


def case(path: str, width: float = 1, cap: str = "butt", join: str = "miter", miter: float = 4, dashes: tuple = (), offset: float = 0, tolerance: float = 1 / 256, length: float = 0, kind: int = 0) -> tuple:
    data = array("q", [len(dashes), *(round(d * ONE) for d in dashes)]).tobytes() + path.encode()
    return (round(width * ONE), CAPS.index(cap) | JOINS.index(join) << 4 | kind, round(miter * 65536), round(offset * ONE), max(1, round(tolerance * ONE)), round(length * ONE) or -1, data)


def outlines(answer: tuple) -> list[np.ndarray] | None:
    """Rows (kind, hx, hy, x, y) for each closed outline"""
    ok, _, _, _, data = answer
    if not ok:
        return None
    v = np.frombuffer(data, dtype=np.int64).tolist()
    out, i = [], 0
    while i < len(v):
        k = v[i]
        if k == 0:
            assert not out or out[-1][-1] == "closed"
            out.append([(0, 0, 0, v[i + 1] / ONE, v[i + 2] / ONE)])
        elif k == 1:
            out[-1].append((1, 0, 0, v[i + 1] / ONE, v[i + 2] / ONE))
        elif k == 2:
            out[-1].append((2, *(x / ONE for x in v[i + 1:i + 5])))
        else:
            assert k == 3
            out[-1].append("closed")
        i += (3, 3, 5, 1)[k]
    assert all(rows[-1] == "closed" and "closed" not in rows[:-1] for rows in out)
    return [np.array(rows[:-1], dtype=float) for rows in out]


# --- Next to resvg, in a square of 100 units
shapes = []
corner = lambda degrees: f"M20 50L70 50L{70 - 45 * math.cos(math.radians(degrees)):.4f} {50 + 45 * math.sin(math.radians(degrees)):.4f}"
for join in JOINS:
    for degrees in (3, 20, 28, 30, 60, 90, 120, 150, 177):
        shapes.append((corner(degrees), dict(width=9, join=join)))
        shapes.append((corner(-degrees), dict(width=9, join=join, miter=1.5)))
for cap in CAPS:
    shapes += [("M20 50H80", dict(width=20, cap=cap)), ("M20 20L70 80", dict(width=15, cap=cap)), ("M20 50C20 10 80 90 80 50", dict(width=12, cap=cap)), ("M50 50z", dict(width=30, cap=cap)),
               ("M50 50h0", dict(width=30, cap=cap)), ("M50 50", dict(width=30, cap=cap)), ("M20 20h0M50 50L50 50z", dict(width=30, cap=cap)), ("M20 80Q50 -20 80 80", dict(width=10, cap=cap)),
               ("M20 30H80", dict(width=8, cap=cap, dashes=(10, 12))), ("M20 30H80", dict(width=8, cap=cap, dashes=(0, 12))), ("M20 20H80V80H20z", dict(width=6, cap=cap, dashes=(15, 9, 3), offset=-7)),
               ("M50 20A30 30 0 1 1 49.9 20z", dict(width=8, cap=cap, dashes=(20, 10))), ("M20 20L80 20 80 80", dict(width=10, cap=cap, dashes=(40, 15), join="round")),
               ("M20 50C20 10 80 90 80 50", dict(width=6, cap=cap, dashes=(5, 9), offset=100)), ("M20 20H80V80H20z", dict(width=6, cap=cap, dashes=(1, 2), length=30))]
for join in JOINS:
    shapes += [("M20 20H80V80H20z", dict(width=12, join=join)), ("M50 10L80 90L5 40H95L20 90z", dict(width=5, join=join)), ("M20 20H80V80H20zM40 40V60H60V40z", dict(width=6, join=join)),
               ("M10 80C10 10 60 10 60 60S90 90 90 20", dict(width=8, join=join)), ("M30 30A20 20 0 1 1 30 31z", dict(width=10, join=join)), ("M20 50L80 50L20 50", dict(width=10, join=join)),
               ("M20 50L80 50L20 50z", dict(width=10, join=join, cap="round")), ("M10 50Q50 50 50 10T90 10", dict(width=7, join=join))]
shapes += [("M20 20H80V80H20z", dict(width=8, dashes=d, offset=o, join=j, cap=c)) for d in ((31, 11), (21, 18), (500, 10), (239, 1), (0, 19), (5, 235)) for o in (0, 5, -5) for j, c in (("miter", "butt"), ("round", "square"))]
shapes += [("M10 80C90 10 10 10 90 80", dict(width=5)), ("M20 80C100 0 0 0 80 80", dict(width=6)), ("M10 90C130 -30 -30 -30 90 90", dict(width=3)), ("M30 30C30 30 70 30 70 70", dict(width=10)),
           ("M30 30C70 30 70 70 70 70", dict(width=10)), ("M30 30C30 30 70 70 70 70", dict(width=10)), ("M20 50C90 50 10 50 80 50", dict(width=10)), ("M20 50C120 50 -20 50 80 50", dict(width=10, cap="round")),
           ("M20 50Q90 50 40 50", dict(width=10, cap="round")), ("M50 50C50 20 80 20 50 50", dict(width=4)), ("M20 20L80 80M80 20L20 80", dict(width=10)), ("M45 45h10v10h-10z", dict(width=60)),
           ("M45 45h10v10h-10z", dict(width=60, join="round")), ("M50 40a10 10 0 1 1 -.01 0z", dict(width=40)), ("M20 50h60", dict(width=0.3)), ("M20 20L80 81", dict(width=0.3)), ("M5 95L50 5L95 95", dict(width=2, miter=20)),
           ("M20 30H80M20 60H80", dict(width=8, dashes=(17, 5))), ("M20 20H80V80H20z", dict(width=6, dashes=(0, 0))), ("M20 20H80V80H20z", dict(width=6, dashes=(15, -5))), ("M20 50C20 10 80 90 80 50", dict(width=9, dashes=(300,)))]


def drawing(path: str, width: float = 1, cap: str = "butt", join: str = "miter", miter: float = 4, dashes: tuple = (), offset: float = 0, length: float = 0) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path d="{path}" fill="none" stroke="black" stroke-width="{width}" stroke-linecap="{cap}" stroke-linejoin="{join}" '
            f'stroke-miterlimit="{miter}"' + (f' stroke-dasharray="{" ".join(map(str, dashes))}" stroke-dashoffset="{offset}"' if dashes else "") + (f' pathLength="{length}"' if length else "") + "/></svg>")


def difference(job: tuple) -> tuple[float, float]:
    (path, style), answer = job
    found = outlines(answer)
    assert found is not None, (path, style)
    mine = coverage(flattened(found, SIZE / 100), SIZE, SIZE) if found else np.zeros((SIZE, SIZE))
    theirs = resvg(drawing(path, **style), SIZE, SIZE)[..., 3]
    return float(np.abs(mine - theirs).max()), float(np.abs(mine - theirs).mean())


# What resvg does otherwise, and why
UNLIKE = {("M20 20H80V80H20z", "length"): "resvg has no pathLength", ("M50 40a10 10 0 1 1 -.01 0z", "width"): "resvg leaves a hole in a circle whose line is wider than it"}
kept = [s for s in shapes if not any(s[0] == p and k in s[1] for p, k in UNLIKE)]
answers = program.batch([], [case(p, **s) for p, s in kept], both=True)
results = spread(difference, list(zip(kept, answers)))
for (path, style), (most, mean) in zip(kept, results):
    assert most <= 32 / 255 and mean <= 2 / 255, (path, style, most * 255, mean * 255)
print(f"{len(kept)} strokes next to resvg: no pixel is off by more than {max(r[0] for r in results) * 255:.1f} of 255")


# --- Closed shapes with lines that are as wide as they are, or nearly: what is near the line is covered, also when nothing is left open


def curve_points(p: np.ndarray, n: int) -> np.ndarray:
    t = np.linspace(0, 1, n + 1)[:, None]
    return (1 - t) ** 3 * p[0] + 3 * t * (1 - t) ** 2 * p[1] + 3 * t * t * (1 - t) * p[2] + t ** 3 * p[3]


def flat(path: str) -> np.ndarray:
    """The corners of a path of M, C and Z, with many of them on its curves"""
    v = [float(x) for x in re.findall(r"[-.\d]+", path)]
    points = [np.array(v[:2])]
    for i in range(2, len(v), 6):
        points += list(curve_points(np.array([points[-1], *np.reshape(v[i:i + 6], (3, 2))]), 200)[1:])
    return np.array([*points, points[0]])


def oval(x: float, y: float, turned: float = 0) -> str:
    k, c, s = 0.5522847, math.cos(math.radians(turned)), math.sin(math.radians(turned))
    around = [(1, 0), (1, k), (k, 1), (0, 1), (-k, 1), (-1, k), (-1, 0), (-1, -k), (-k, -1), (0, -1), (k, -1), (1, -k), (1, 0)]
    row = [f"{50 + p * x * c - q * y * s:.6f} {50 + p * x * s + q * y * c:.6f}" for p, q in around]
    return f"M{row[0]}C{' '.join(row[1:])}Z"


def uncovered(job: tuple) -> tuple[int, int]:
    """How many pixels in the line are open, and how many far from it aren't"""
    (path, width), answer = job
    mine = coverage(flattened(outlines(answer), 1), 100, 100)
    p = flat(path)
    a, d = p[:-1], np.diff(p, axis=0)
    x = np.stack(np.meshgrid(np.arange(100) + 0.5, np.arange(100) + 0.5), axis=-1).reshape(-1, 1, 2)
    along = np.clip(((x - a) * d).sum(axis=2) / np.maximum((d * d).sum(axis=1), 1e-18), 0, 1)
    away = np.sqrt((((a + along[..., None] * d) - x) ** 2).sum(axis=2).min(axis=1)).reshape(100, 100)
    return int(((away < width / 2 - 0.8) & (mine < 0.99)).sum()), int(((away > width / 2 + 0.8) & (mine > 0.01)).sum())


closed = [oval(*s) for s in ((10, 10), (25, 10), (8, 20, 30), (25, 24, 45))] + ["M50 50C80 20 90 60 50 60C10 60 20 20 50 50Z", "M40 40C60 30 70 50 50 65C40 72 30 45 40 40Z", "M30 30C90 30 90 70 30 70Z", "M50 20C50 20 80 70 80 70C80 70 20 70 20 70Z"]
wide = [(p, w) for p in closed for w in (4, 12, 16, 19, 21, 24, 30, 38, 42, 47)] + [(p, w) for p in closed if "M50 50C" not in p for w in (60, 75, 140)]
found = spread(uncovered, list(zip(wide, program.batch([], [case(p, w, join="round", tolerance=1 / 64) for p, w in wide]))))
assert not any(max(f) for f in found), [(w, f) for w, f in zip(wide, found) if max(f)]

# --- The borders of smooth curves are half of the width away from them



def gentle(p: np.ndarray, half: float) -> bool:
    """Whether the curve nowhere turns as sharply as its border, and doesn't come back to itself"""
    q = curve_points(p, 400)
    d1, d2 = np.gradient(q, axis=0), np.gradient(np.gradient(q, axis=0), axis=0)
    speed = np.hypot(*d1.T)
    if speed.min() < 1e-9:
        return False
    bend = np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]) / speed**3
    turned = np.unwrap(np.arctan2(d1[:, 1], d1[:, 0]))
    return bend.max() * half < 0.5 and np.ptp(turned) < 2.8


def off_border(job: tuple) -> tuple[float, int]:
    (p, width, tolerance), answer = job
    [rows] = outlines(answer)
    fine = curve_points(p, 4096)
    a, b = fine[:-1], fine[1:]
    q0 = rows[:-1, 3:5]
    points = [((1 - t) ** 2 * q0 + 2 * t * (1 - t) * rows[1:, 1:3] + t * t * rows[1:, 3:5])[rows[1:, 0] == 2] for t in np.linspace(0, 1, 9)]
    points = np.concatenate(points)
    worst = 0.0
    for x in points:
        d = b - a
        t = np.clip(((x - a) * d).sum(axis=1) / (d * d).sum(axis=1), 0, 1)
        worst = max(worst, abs(np.hypot(*(a + t[:, None] * d - x).T).min() - width / 2))
    return worst / tolerance, len(rows)


jobs = []
while len(jobs) < 400:
    scale = 10 ** rng.uniform(-1, 3)
    p = np.array([[round(rng.uniform(-scale, scale) * ONE) / ONE for _ in range(2)] for _ in range(4)])
    width = scale * 10 ** rng.uniform(-3, 0)
    tolerance = max(scale * 10 ** rng.uniform(-5, -2), 64 / ONE)
    if gentle(p, width / 2):
        jobs.append((p, width, tolerance))
number = lambda v: f"{v:.8f}"
answers = program.batch([], [case("M" + " ".join(map(number, p[0])) + "C" + " ".join(map(number, p[1:].ravel())), width=w, tolerance=t) for p, w, t in jobs], both=True)
borders = spread(off_border, list(zip(jobs, answers)))
assert max(b[0] for b in borders) <= 2, max(b[0] for b in borders)
# --- Dashes end where a polyline of 4096 parts says that they do, on curves of all kinds
CURVES = {"a circle": "M50 0A50 50 0 0 1 50 100A50 50 0 0 1 50 0", "uneven": "M0 0Q5 0 100 80", "an S": "M0 0C100 0 -50 100 100 100", "a cusp": "M0 0C100 100 0 100 100 0", "a loop": "M0 0C150 100 -50 100 100 0",
          "back and forth": "M0 0C120 0 -20 0 100 0", "lines": "M0 0L30 40H90"}


def fine_polyline(path: str) -> np.ndarray:
    if "A" in path:
        a = np.linspace(-math.pi / 2, 1.5 * math.pi, 8193)
        return np.stack([50 + 50 * np.cos(a), 50 + 50 * np.sin(a)], axis=1)
    v = [float(x) for x in path.replace("M", " ").replace("C", " ").replace("Q", " ").replace("L", " ").replace("H", " ").split()]
    if "Q" in path:
        p = np.array(v).reshape(-1, 2)
        p = np.array([p[0], p[0] + 2 / 3 * (p[1] - p[0]), p[2] + 2 / 3 * (p[1] - p[2]), p[2]])
    elif "C" in path:
        p = np.array(v).reshape(-1, 2)
    else:
        return np.array([[0, 0], [30, 40], [90, 40]], float)
    return curve_points(p, 65536)


for name, path in CURVES.items():
    fine = fine_polyline(path)
    steps = np.hypot(*np.diff(fine, axis=0).T)
    along = np.r_[0, np.cumsum(steps)]
    for dashes, offset in ((7, 3), 0), ((1, 2, 3), 1.5), ((0.5, 0.25), -3), ((1000,), 0):
        tolerance = 1 / 256
        [answer] = program.batch([], [case(path, width=0.01, dashes=dashes, offset=offset, tolerance=tolerance)], both=True)
        found = outlines(answer)
        parts = list(dashes) * 2 if len(dashes) % 2 else list(dashes)
        at, i, want = -(offset % sum(parts)), 0, []
        while at < along[-1]:
            if i % 2 == 0 and at + parts[i % len(parts)] > 0:
                want.append((max(at, 0), min(at + parts[i % len(parts)], along[-1])))
            at += parts[i % len(parts)]
            i += 1
        assert abs(len(found) - len(want)) <= 1, (name, dashes, len(found), len(want))
        place = lambda s: np.array([np.interp(s, along, fine[:, 0]), np.interp(s, along, fine[:, 1])])
        for rows, (a, b) in zip(found, want):
            # The outline begins at the left of the beginning, and its two caps are where both borders meet
            corners = rows[:, 3:5]
            for s in a, b:
                assert np.hypot(*(corners - place(s)).T).min() <= 0.005 + 2 * tolerance, (name, dashes, s, np.hypot(*(corners - place(s)).T).min())
    [(_, _, _, _, data)] = program.batch([], [case(path, kind=256, tolerance=1 / 4096)], both=True)
    length, *box = (v / ONE for v in array("q", data))
    assert abs(length - along[-1]) < 1e-3 * (1 + along[-1] / 100), (name, length, along[-1])
    if "A" not in path:
        assert np.abs(np.array(box) - np.r_[fine.min(axis=0), fine.max(axis=0)]).max() < 1e-5, (name, box)

# A pattern that adds up to nothing is a whole line, and one with a negative part too. One that never ends does end
same = program.batch([], [case("M0 0H9", dashes=d) for d in ((), (0, 0), (0,), (3, -1))], both=True)
assert len({a[-1] for a in same}) == 1 and same[0][0]
assert not program.batch([], [case("M0 0H100000", dashes=(0.001,))])[0][0] and not program.batch([], [case("M0 0H100000", dashes=(0, 0.001))])[0][0]

# Numbers of any size, and nothing traps
wild = []
for _ in range(20000):
    size = 10 ** rng.uniform(-8, 9.3)
    v = lambda: f"{rng.choice((0, 1, -1, rng.uniform(-1, 1), rng.uniform(-1, 1))) * size:.7f}"
    path = f"M{v()} {v()}" + "".join(rng.choice(["L{} {}", "C{} {} {} {} {} {}", "Q{} {} {} {}", "z", "A{} {} 20 0 1 {} {}", "M{} {}"]).format(*(v() for _ in range(6))) for _ in range(rng.randrange(1, 6)))
    wild.append(case(path, width=min(size * 10 ** rng.uniform(-6, 3), 2e9), cap=rng.choice(CAPS), join=rng.choice(JOINS), miter=rng.choice((1, 4, 64)), dashes=rng.choice(((), (), (size / 10, size / 7), (size,), (0, size))),
                     offset=rng.choice((0, size, -size)), tolerance=min(size * 10 ** rng.uniform(-7, -1), 1000), length=rng.choice((0, 0, size))))
done = program.batch([], wild)
assert sum(a[0] for a in done) > 0.98 * len(wild), sum(a[0] for a in done)

for level in "O0", "O2":
    program.run(level=level)
program.no_floats()
program.prove("proof_curves", "proof_dashes", domains="interval")
print(f"WP-13 PASS: {len(kept)} strokes cover what they cover in resvg, {len(wide)} wide ones what is near them, the borders of {len(borders)} smooth curves are never farther off than {max(b[0] for b in borders):.2f} times the tolerance, "
      f"dashes on {len(CURVES)} kinds of curves end where they should, and {len(wild)} others of any size end")
