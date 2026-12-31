#!/usr/bin/env python3
"""WP-06, WP-08, WP-09, WP-10 (AT-SVG-07, 09, 10, 11): paths, shapes, arcs, transforms, view boxes, lengths and colours. Expected values come from a reader that is
written here from the grammar of SVG 2, from exact fractions, and by hand; arcs are checked against the ellipse that they belong to."""

from array import array
import colorsys
from fractions import Fraction as F
import math
from pathlib import Path
import random
import re
import sys

from suite import ROOT, Program, enum, spread

sys.path.insert(0, str(ROOT / "tools"))
import gen_names

program = Program(Path(__file__).with_suffix(".npk"))
rng = random.Random(10)
ONE, WIDE, TURN = 1 << 24, 1 << 36, 1 << 60
MOVE, LINE, QUAD, CUBIC, ARC, CLOSE = range(6)
ENDS = enum("PathEnd", "geom/path_arc_parser.npk")
assert enum("PathVerb", "geom/path_arc_parser.npk") == ["Move", "Line", "Quad", "Cubic", "Arc", "Close"]


def longs(data: bytes) -> list[int]:
    return list(array("q", data))


def packed(*values: int) -> bytes:
    return array("q", values).tobytes()


def near(v: F | float, bits: int = 24) -> int:
    v = F(v) * (1 << bits)
    return math.floor(abs(v) + F(1, 2)) * (1 if v >= 0 else -1)


# --- Paths: a reader made of regular expressions, one segment at a time
NUMBER = r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?"
SPACE = r"[ \t\n\f\r]*"
COMMA = rf"{SPACE},?{SPACE}"
KINDS = {"m": "nn", "l": "nn", "h": "n", "v": "n", "c": "nnnnnn", "s": "nnnn", "q": "nnnn", "t": "nn", "a": "nnnffnn", "z": ""}


def value(text: str) -> F:
    """Exponents have an end here, or these numbers would be longer than the memory"""
    digits, _, exponent = text.lower().partition("e")
    return F(digits) * F(10) ** max(-400, min(400, int(exponent or 0)))


def expected(text: str) -> tuple[str, list[tuple]]:
    """How it ends, and the commands (verb, x1, y1, x2, y2, x, y) before the first error, as fractions"""
    out, at, letter = [], re.match(SPACE, text).end(), ""
    x = y = sx = sy = hx = hy = F(0)
    before, closed = "", False
    while at < len(text):
        again = letter and letter not in "zZ" and re.match(r"[-+.\d]", text[at:])
        if again:
            letter = {"m": "l", "M": "L"}.get(letter, letter)
        else:
            letter = text[at]
            at += 1
            if letter.lower() not in KINDS or not letter.isascii() or (not before and letter not in "mM"):
                return "Error", out
        small, values = letter.lower(), []
        for i, kind in enumerate(KINDS[small]):
            m = re.compile((SPACE if i == 0 else COMMA) + "(" + (NUMBER if kind == "n" else "[01]") + ")").match(text, at)
            if not m or abs(value(m[1])) >= 1 << 31:
                return "Error", out
            values.append(F(near(value(m[1])), ONE) if not (small == "a" and i == 2) else value(m[1]))
            at = m.end()
        ox, oy = (x, y) if letter == small else (F(0), F(0))
        if small == "z":
            out.append((CLOSE, sx, sy, sx, sy, sx, sy))
            x, y, closed, before = sx, sy, True, "z"
            at = re.compile(SPACE).match(text, at).end()
            continue
        if small in "ml":
            nx, ny = ox + values[0], oy + values[1]
            new = (MOVE if small == "m" else LINE, F(0) if small == "l" else 0, 0, 0, 0, nx, ny)
        elif small == "h":
            new = (LINE, 0, 0, 0, 0, ox + values[0], y)
        elif small == "v":
            new = (LINE, 0, 0, 0, 0, x, oy + values[0])
        elif small in "cs":
            if small == "s":
                values = ([2 * x - hx - ox, 2 * y - hy - oy] if before in "cs" else [x - ox, y - oy]) + values
            p = [v + (ox, oy)[i % 2] for i, v in enumerate(values)]
            hx, hy = p[2:4]
            new = (CUBIC, *p)
        elif small in "qt":
            if small == "t":
                values = ([2 * x - hx - ox, 2 * y - hy - oy] if before in "qt" else [x - ox, y - oy]) + values
            p = [v + (ox, oy)[i % 2] for i, v in enumerate(values)]
            hx, hy = p[:2]
            new = (QUAD, p[0], p[1], 0, 0, p[2], p[3])
        else:
            new = (ARC, abs(values[0]), abs(values[1]), values[2], values[3] + 2 * values[4], ox + values[5], oy + values[6])
        used = {MOVE: (5, 6), LINE: (5, 6), QUAD: (1, 2, 5, 6), CUBIC: (1, 2, 3, 4, 5, 6), ARC: (5, 6)}[new[0]]
        if any(abs(new[i]) >= 1 << 31 for i in used):
            return "Error", out
        if closed and small != "m":
            out.append((MOVE, 0, 0, 0, 0, x, y))
        closed = False
        out.append(new)
        x, y, before = new[5], new[6], small
        if small == "m":
            sx, sy = x, y
        comma = re.compile(SPACE + "," + SPACE).match(text, at)
        at = (comma or re.compile(SPACE).match(text, at)).end()
        if comma and not re.match(r"[-+.\d]", text[at:]):
            return "Error", out
    return "Whole", out


def agree(case: tuple[str, tuple]) -> bool:
    text, got = case
    how, commands = expected(text)
    mine = longs(got[-1])
    mine = [tuple(mine[i:i + 7]) for i in range(0, len(mine), 7)]
    assert ENDS[got[0]] == how, (text, ENDS[got[0]], how, len(commands), len(mine))
    assert len(mine) == len(commands), (text, mine, commands)
    for a, b in zip(mine, commands):
        assert a[0] == b[0], text
        used = {MOVE: (5, 6), LINE: (5, 6), QUAD: (1, 2, 5, 6), CUBIC: (1, 2, 3, 4, 5, 6), ARC: (1, 2, 5, 6), CLOSE: (5, 6)}[b[0]]
        assert all(a[i] == near(b[i]) for i in used), (text, a, b)
        if b[0] == ARC:
            off = abs(F(a[3], TURN) - b[3] / 360 % 1)
            assert min(off, 1 - off) < F(1, 1 << 38) + abs(b[3]) / 10**17 and a[4] == b[4], (text, a, b)
    return how == "Whole"


def points(text: str) -> str:
    """The commands of a path by hand: M1,2 L3,4 ..."""
    out = []
    for c in expected(text)[1]:
        name = "MLQCAZ"[c[0]]
        used = {"M": (5, 6), "L": (5, 6), "Q": (1, 2, 5, 6), "C": (1, 2, 3, 4, 5, 6), "A": (1, 2, 3, 4, 5, 6), "Z": ()}[name]
        out.append(name + ",".join(f"{round(float(c[i]), 6):g}" for i in used))
    return " ".join(out)


# By hand: what is read, and whether to the end
TABLE = """M10-20.5.3-4a25,25-30 0150,-25z | M10,-20.5 L0.3,-4 A25,25,-30,2,50.3,-29 Z |
M10-20.5.3a25,25-30 0150,-25z | M10,-20.5 | !
M 10 20 | M10,20 |
m 10 20 30 40 | M10,20 L40,60 |
M10,20,30,40 | M10,20 L30,40 |
M0 0L1 1 2 2 | M0,0 L1,1 L2,2 |
M0 0l1 1 2 2 | M0,0 L1,1 L3,3 |
M0 0H5 6 7 | M0,0 L5,0 L6,0 L7,0 |
M0 0h5 6 7 | M0,0 L5,0 L11,0 L18,0 |
M1 1V5 6 | M1,1 L1,5 L1,6 |
M1 1v5-6 | M1,1 L1,6 L1,0 |
M0 0C1 2 3 4 5 6 7 8 9 10 11 12 | M0,0 C1,2,3,4,5,6 C7,8,9,10,11,12 |
M1 1c1 2 3 4 5 6 1 1 1 1 1 1 | M1,1 C2,3,4,5,6,7 C7,8,7,8,7,8 |
M0 0C1 2 3 4 5 6S7 8 9 10 | M0,0 C1,2,3,4,5,6 C7,8,7,8,9,10 |
M0 0C1 2 3 4 6 6S7 8 9 10 | M0,0 C1,2,3,4,6,6 C9,8,7,8,9,10 |
M3 3S7 8 9 10 | M3,3 C3,3,7,8,9,10 |
M3 3Q5 5 7 3S7 8 9 10 | M3,3 Q5,5,7,3 C7,3,7,8,9,10 |
M3 3s1 1 2 2 1 1 2 2 | M3,3 C3,3,4,4,5,5 C6,6,6,6,7,7 |
M0 0Q1 2 3 4 5 6 7 8 | M0,0 Q1,2,3,4 Q5,6,7,8 |
M0 0Q1 2 3 4T5 6 7 8 | M0,0 Q1,2,3,4 Q5,6,5,6 Q5,6,7,8 |
M0 0q1 2 3 4t5 6 | M0,0 Q1,2,3,4 Q5,6,8,10 |
M2 2T5 6 | M2,2 Q2,2,5,6 |
M2 2C1 1 1 1 3 3T5 6 | M2,2 C1,1,1,1,3,3 Q3,3,5,6 |
M0 0A5 6 7 0 1 8 9 | M0,0 A5,6,7,2,8,9 |
M0 0A5 6 7 1 0 8 9 1 2 3 1 1 4 5 | M0,0 A5,6,7,1,8,9 A1,2,3,3,4,5 |
M0 0a5 6 7 118 9 | M0,0 A5,6,7,3,8,9 |
M0 0a5 6 7 11.8.9 | M0,0 A5,6,7,3,0.8,0.9 |
M0 0a5 6 7 01-8-9 | M0,0 A5,6,7,2,-8,-9 |
M0 0a5 6 7,0,1,8,9 | M0,0 A5,6,7,2,8,9 |
M0 0a-5-6 7 0 1 8 9 | M0,0 A5,6,7,2,8,9 |
M0 0A5 6 7 2 1 8 9 | M0,0 | !
M0 0A5 6 7 0 0.5 8 9 | M0,0 A5,6,7,0,0.5,8 | !
M0 0A5 6 7 0,8 9 | M0,0 | !
M0 0h1e-3 | M0,0 L0.001,0 |
M0 0h2E+2 | M0,0 L200,0 |
M0 0h2e2-1 | M0,0 L200,0 L199,0 |
M0 0h5. | M0,0 L5,0 |
M0 0h5.5.5 | M0,0 L5.5,0 L6,0 |
M0 0h.5.5 | M0,0 L0.5,0 L1,0 |
M0 0h+5 | M0,0 L5,0 |
M0 0h5e | M0,0 L5,0 | !
M0 0h5e1.5 | M0,0 L50,0 L50.5,0 |
M0 0z | M0,0 Z |
M1 2h3zh4 | M1,2 L4,2 Z M1,2 L5,2 |
M1 2h3zm4 5h1 | M1,2 L4,2 Z M5,7 L6,7 |
M1 2h3zz | M1,2 L4,2 Z Z |
M1 2h3z5 | M1,2 L4,2 Z | !
M1 2z1 2 | M1,2 Z | !
L1 2 | | !
10 20 | | !
 M1 2 | M1,2 |
m1 2m3 4 | M1,2 M4,6 |
M1 2M3 4 5 6 | M1,2 M3,4 L5,6 |
M1 2 3 | M1,2 | !
M1 | | !
M | | !
M1 2L3 4 5 | M1,2 L3,4 | !
M1 2L3 4x5 6 | M1,2 L3,4 | !
M1 2L3 4,5,6 | M1,2 L3,4 L5,6 |
M1 2L3 4,,5 6 | M1,2 L3,4 | !
M1,,2 | | !
M,1 2 | | !
M1 2, | M1,2 | !
M1 2,L3 4 | M1,2 | !
M1 2L 3 4 ;5 6 | M1,2 L3,4 | !
M1 2l3000000000 1 | M1,2 | !
M2000000000 0h1000000000v1 | M2e+09,0 | !
M1 2R3 4 | M1,2 | !
M1 2c1 2 3 4 5 | M1,2 | !
M1 2q1 2 3 | M1,2 | !
M 1 2 h 3 v 4 h -3 z | M1,2 L4,2 L4,6 L1,6 Z |"""
rows = [row.split("|") for row in TABLE.splitlines()]
for text, want, wrong in rows:
    text = text[:-1]
    how, _ = expected(text)
    assert points(text) == want.strip() and (how == "Error") == ("!" in wrong), (text, points(text), how)
texts = [row[0][:-1] for row in rows] + ["", "   ", "none", "M\t1\n2\r3\f4", "M1é2", "é"]


def some_number(flag: bool = False) -> str:
    if flag:
        return rng.choice("01")
    if rng.random() < 0.02:
        return rng.choice(["1e9", "3e9", "-2147483647", "1e-20", "0.0000001", "123456789.123456789", "1e999", "0e5"])
    whole, part = str(rng.randrange(10 ** rng.randrange(1, 5))), str(rng.randrange(10 ** rng.randrange(1, 5)))
    text = rng.choice(["", "-", "-", "+" if rng.random() < 0.1 else ""]) + rng.choice([whole, f"{whole}.{part}", f".{part}", f"{whole}." if rng.random() < 0.1 else whole])
    return text + (rng.choice(["e1", "e-2", "E+1", "e0"]) if rng.random() < 0.05 else "")


def some_path() -> str:
    text = rng.choice("mM")
    kinds = "nn"
    for _ in range(rng.randrange(1, 12)):
        for _ in range(rng.choice((1, 1, 1, 2, 3))):
            last = text[-1]
            for kind in kinds:
                n = some_number(kind == "f")
                tight = last in "mMlLhHvVcCsSqQtTaA" or (n[0] in "-+") or (n[0] == "." and "." in re.split(r"[ ,eE+-]|(?<=[a-zA-Z])", text)[-1])
                text += (rng.choice(["", " "]) if tight else rng.choice([" ", ",", " , ", "\n"])) + n
                last = "0"
                if kind == "f" and rng.random() < 0.5:
                    last = "a"
        if rng.random() < 0.2:
            text += rng.choice(["z", " Z ", "z"])
        letter = rng.choice("mMlLhHvVcCsSqQtTaA")
        kinds = KINDS[letter.lower()]
        text += rng.choice(["", " "]) + letter
    return text[:-1] if rng.random() < 0.9 else text


def damaged(text: str) -> str:
    at = rng.randrange(len(text) + 1)
    kind = rng.randrange(3)
    if kind == 0:
        return text[:at] + rng.choice("mzaAlLcCqQ0123456789.-+eE, x%;") + text[at:]
    if kind == 1:
        return text[:at] + text[at + rng.randrange(1, 4):]
    return text[:at] + rng.choice("mzaAlLcCqQ0123456789.-+eE, x%;") + text[at + 1:]


good = [some_path() for _ in range(20000)]
texts = good + texts + [damaged(rng.choice(good)) for _ in range(40000)]
whole = spread(agree, list(zip(texts, program.batch([], [(0, t.encode()) for t in texts], both=True))))
assert sum(whole[:len(good)]) > 0.6 * len(good)
[(how, count, _, _, _)] = program.batch([], [(0, 100, b"M0 0" + b"h1" * 200)])
assert ENDS[how] == "TooLong" and count <= 100

# --- Shapes
cases = [(1 + i % 2, f"{t}".encode()) for i, t in enumerate([" 1 2 3 4 5 6", "1,2 3,4 5", "1,2,3,4,5,6 ", "1-2-3.5.5", "", "1", "x", "1 2 x 3 4", "1 2,,3 4", "1 2, 3 4", "7 8"] * 2)]
for (kind, text), (how, _, _, _, data) in zip(cases, program.batch([], cases, both=True)):
    numbers = []
    at = 0
    while m := re.compile((COMMA if at else SPACE) + "(" + NUMBER + ")").match(text.decode(), at):
        numbers.append(near(F(m[1])))
        at = m.end()
    pairs = list(zip(numbers[::2], numbers[1::2]))
    mine = longs(data)
    mine = [(mine[i], *mine[i + 5:i + 7]) for i in range(0, len(mine), 7)]
    assert mine == [(LINE if i else MOVE, *p) for i, p in enumerate(pairs)] + ([(CLOSE, *pairs[0])] if kind == 2 and pairs else []), (text, mine)
box = lambda *v: packed(*(round(a * ONE) for a in v))
shapes = [longs(a[-1]) for a in program.batch([], [(3, box(1, 2, 30, 40, 0, 0)), (3, box(1, 2, 30, 40, 5, 6)), (3, box(1, 2, 30, 40, 50, 60)), (3, box(1, 2, 0, 40, 0, 0)), (3, box(1, 2, 30, -1, 0, 0)),
                                                  (4, box(10, 20, 3, 4)), (4, box(10, 20, 0, 4))], both=True)]
short = lambda s: " ".join("MLQCAZ"[s[i]] + (f"{s[i + 5] / ONE:g},{s[i + 6] / ONE:g}" if s[i] != CLOSE else "") for i in range(0, len(s), 7))
assert [short(s) for s in shapes] == ["M1,2 L31,2 L31,42 L1,42 Z", "M6,2 L26,2 A31,8 L31,36 A26,42 L6,42 A1,36 L1,8 A6,2 Z", "M16,2 A31,22 A16,42 A1,22 A16,2 Z", "", "", "M13,20 A10,24 A7,20 A10,16 A13,20 Z", ""]

# --- Arcs: each point of the curves lies on the ellipse of SVG 2, B.2.4, in the right order, and goes round the right way


def centre(x0, y0, rx, ry, turn, large, sweep, x, y):
    c, s = math.cos(turn), math.sin(turn)
    px, py = (c * (x0 - x) + s * (y0 - y)) / 2, (c * (y0 - y) - s * (x0 - x)) / 2
    size = math.hypot(px / rx, py / ry)
    if size > 1:
        rx, ry = rx * size, ry * size
    k = math.sqrt(max(0.0, (1 - min(size, 1.0) ** 2) / min(size, 1.0) ** 2)) * (1 if large != sweep else -1)
    qx, qy = k * rx * py / ry, -k * ry * px / rx
    return c * qx - s * qy + (x0 + x) / 2, s * qx + c * qy + (y0 + y) / 2, rx, ry, size


arcs = []
for i in range(6000):
    size = 10 ** rng.uniform(-2, 5)
    rx, ry = size * rng.uniform(0.1, 1), size * rng.uniform(0.1, 1)
    chord = size * rng.choice((0.001, 0.05, 0.5, 1, 1.9, 4.2))
    a = rng.uniform(0, 7)
    x0, y0 = rng.uniform(-size, size), rng.uniform(-size, size)
    if i % 10 == 0:
        ry = rx
    arcs.append((x0, y0, rx, ry, 7 * (i % 52), i & 1, i >> 1 & 1, x0 + chord * math.cos(a), y0 + chord * math.sin(a), size * rng.choice((1e-2, 1e-4, 1e-6, 1e-8))))
cases = [(5, packed(*(round(v * ONE) for v in (x0, y0, rx, ry)), round(turn * TURN / 360), large + 2 * sweep, *(round(v * ONE) for v in (x, y)), max(1, round(tolerance * ONE))))
         for x0, y0, rx, ry, turn, large, sweep, x, y, tolerance in arcs]


def on_ellipse(case: tuple) -> tuple[float, int]:
    """How far the curves are from the ellipse, as a part of what is allowed, and how many there are"""
    (x0, y0, rx, ry, turn, large, sweep, x, y, tolerance), (_, count, _, _, data) = case
    worst = 0.0
    x0, y0, rx, ry, x, y = (round(v * ONE) / ONE for v in (x0, y0, rx, ry, x, y))
    turn = math.radians(turn)
    cx, cy, rx, ry, size = centre(x0, y0, rx, ry, turn, large, sweep, x, y)
    values = [v / ONE for v in longs(data)]
    c, s = math.cos(turn), math.sin(turn)
    unit = lambda px, py: ((c * (px - cx) + s * (py - cy)) / rx, (c * (py - cy) - s * (px - cx)) / ry)
    at, angles, slack = (x0, y0), [], max(tolerance, 4 / ONE) + 1e-9 * max(rx, ry) / max(min(size, 1), 1e-3)
    for i in range(count):
        curve = [at, *zip(values[7 * i + 1:7 * i + 7:2], values[7 * i + 2:7 * i + 7:2])]
        for k in range(17):
            t = k / 16
            weights = ((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3)
            u, v = unit(*(sum(w * p[j] for w, p in zip(weights, curve)) for j in (0, 1)))
            off = abs(math.hypot(u, v) - 1) * min(rx, ry)
            worst = max(worst, off / slack)
            assert off <= slack, (x0, y0, rx, ry, turn, large, sweep, x, y, tolerance, off, slack, count)
            angles.append(math.atan2(v, u))
        at = curve[3]
    assert at == (x, y)
    total = sum((b - a + math.pi) % (2 * math.pi) - math.pi for a, b in zip(angles, angles[1:]))
    if size < 0.999:
        assert (total > 0) == bool(sweep) and (abs(total) > math.pi) == bool(large), (total, large, sweep, size)
    else:
        assert abs(abs(total) - math.pi) < 0.1 or size < 1.001, (total, size)
        assert (total > 0) == bool(sweep)
    return worst, count


checked = spread(on_ellipse, list(zip(arcs, program.batch([], cases, both=True))))
worst, pieces = max(w for w, _ in checked), sum(n for _, n in checked)
lines = program.batch([], [(5, packed(*(v * ONE for v in (0, 0, rx, ry)), 0, 3, x * ONE, y * ONE, 100)) for rx, ry, x, y in ((0, 5, 7, 8), (5, 0, 7, 8), (5, 5, 0, 0))])
assert [(longs(d[-1])[0], longs(d[-1])[5] // ONE) for d in lines] == [(LINE, 7), (LINE, 7), (LINE, 0)]

# --- transform


def times(m, n):
    a, b, c, d, e, f = m
    p, q, r, s, t, u = n
    return a * p + c * q, b * p + d * q, a * r + c * s, b * r + d * s, a * t + c * u + e, b * t + d * u + f


def some_transform(css: bool) -> tuple[str, tuple]:
    kind = rng.choice(["matrix", "translate", "scale", "rotate", "skewX", "skewY"] + (["translateX", "scaleY"] if css else []))
    v = [rng.choice((0, 1, -1, 0.5, 2, 10, rng.uniform(-3, 3), rng.uniform(-100, 100))) for _ in range(6)]
    angle = rng.choice((0, 90, 45, 30, -90, 180, 360, 12.5, rng.uniform(-400, 400)))
    if kind == "matrix":
        n, m = 6, tuple(v)
    elif kind == "translate":
        n = rng.choice((1, 2))
        m = 1, 0, 0, 1, v[0], v[1] if n == 2 else 0
    elif kind == "scale":
        n = rng.choice((1, 2))
        m = v[0], 0, 0, v[1] if n == 2 else v[0], 0, 0
    elif kind == "rotate":
        n = rng.choice((1, 3))
        v[0] = angle
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        m = c, s, -s, c, 0, 0
        if n == 3:
            m = times(times((1, 0, 0, 1, v[1], v[2]), m), (1, 0, 0, 1, -v[1], -v[2]))
    elif kind in ("translateX", "scaleY"):
        n, m = 1, (1, 0, 0, 1, v[0], 0) if kind == "translateX" else (1, 0, 0, v[0], 0, 0)
    else:
        n = 1
        v[0] = angle = rng.uniform(-80, 80)
        t = math.tan(math.radians(angle))
        m = (1, 0, t, 1, 0, 0) if kind == "skewX" else (1, t, 0, 1, 0, 0)
    words = [f"{x:.12f}".rstrip("0").rstrip(".") if rng.random() < 0.8 else f"{x:.15e}" for x in v[:n]]
    if css:
        if kind in ("rotate", "skewX", "skewY"):
            words[0] = rng.choice([f"{angle:.12f}deg", f"{math.radians(angle):.15f}rad", f"{angle / 360:.15f}turn", f"{angle / 0.9:.12f}GRAD"])
        if kind.startswith("translate"):
            words = [w + "px" for w in words]
    pad = lambda: rng.choice(["", "", " "])
    body = f"{kind if not css else rng.choice([kind, kind.lower()])}{'' if css else pad()}({pad()}" + rng.choice([" ", ",", " , "]).join(words) + f"{pad()})"
    return body, m


transforms = []
for i in range(20000):
    css = i % 3 == 0
    text, m = "", (1, 0, 0, 1, 0, 0)
    for _ in range(rng.choice((1, 1, 2, 3, 5))):
        body, n = some_transform(css)
        text += ("" if not text else rng.choice([" ", ",", "", " , "])) + body
        m = times(m, n)
    transforms.append((css, rng.choice(["", " "]) + text + rng.choice(["", " "]), m))
exact = 0
for (css, text, m), (ok, _, _, _, data) in zip(transforms, program.batch([], [(7 if css else 6, t.encode()) for css, t, _ in transforms], both=True)):
    assert ok, text
    got = longs(data)
    size = 1 + max(map(abs, m))
    if size > 1 << 25:
        continue
    exact += 1
    for i in range(6):
        off = abs(got[i] / (WIDE if i < 4 else ONE) - m[i])
        assert off <= 1e-7 * size * (1 if i < 4 else 100), (text, i, got[i] / (WIDE if i < 4 else ONE), m[i])
wrong = ["matrix(1 2 3 4 5)", "matrix(1 2 3 4 5 6 7)", "translate()", "translate(1 2 3)", "scale(1,2,3)", "rotate(1 2)", "rotate(1 2 3 4)", "skewX()", "skewX(1 2)", "skewx(5)", "Scale(2)", "foo(1)", "scale(1", "scale 1", "scale(1))",
         "scale(1),", ",scale(1)", "scale(1,)", "scale(,1)", "scale(1,,2)", "scale(a)", "scale(1) x", "scale(1px)", "rotate(1deg)", "none", "translateX(3)", "scale(3e9)"]
assert not any(a[0] for a in program.batch([], [(6, t.encode()) for t in wrong])), [t for t, a in zip(wrong, program.batch([], [(6, t.encode()) for t in wrong])) if a[0]]
assert [a[0] for a in program.batch([], [(k, t.encode()) for k, t in ((6, ""), (6, " "), (7, "none"), (7, "SCALE(2)"), (7, "rotate (5deg)"), (6, "scale (2)"))])] == [1, 1, 1, 1, 0, 1]
quarter = longs(program.batch([], [(6, b"rotate(90)")])[0][-1])
assert quarter == [0, WIDE, -WIDE, 0, 0, 0]

# --- viewBox and preserveAspectRatio
boxes = {"0 0 24 24": (0, 0, 24, 24), " -5,-6.5 , 7 8 ": (-5, -6.5, 7, 8), "0 0 0 5": (0, 0, 0, 5), "1 2 3": None, "1 2 3 4 5": None, "0 0 -1 5": None, "a": None, "": None, "0 0 10 10,": None, "0 0 1e3 1e-1": (0, 0, 1000, 0.1),
         "0 0 10px 10": None, "0,,0 1 1": None}
for (text, want), (ok, _, _, _, data) in zip(boxes.items(), program.batch([], [(8, t.encode()) for t in boxes], both=True)):
    assert bool(ok) == (want is not None) and (not want or longs(data) == [near(F(str(v))) for v in want]), text
MODES = {"none": 0x110} | {f"x{a}Y{b}{more}": fit | i << 4 | j << 8 for i, a in enumerate(("Min", "Mid", "Max")) for j, b in enumerate(("Min", "Mid", "Max")) for more, fit in (("", 1), (" meet", 1), (" slice", 2))}
odd = {"": 0x111, "none slice": 0x110, "defer xMinYMin": 1, "xmidymid": 0x111, "xMinYMin foo": 0x111, "xMinYMinslice": 0x111, " xMaxYMax  slice ": 0x222, "xMinYMin meet x": 0x111, "nonexMin": 0x111}
modes = MODES | odd
for (text, want), got in zip(modes.items(), program.batch([], [(9, t.encode()) for t in modes], both=True)):
    assert got[0] == want, (text, hex(got[0]), hex(want))
cases, wants = [], []
for _ in range(400):
    for mode in sorted(set(MODES.values())):
        x, y = rng.uniform(-512, 512), rng.uniform(-512, 512)
        w, h, pw, ph = (rng.choice((1, 24, 100, 512, rng.uniform(1, 512))) for _ in range(4))
        cases.append((10, mode, packed(*(round(v * ONE) for v in (x, y, w, h, pw, ph)))))
worst_box = 0.0
for (_, mode, data), (_, _, _, _, out) in zip(cases, program.batch([], cases, both=True)):
    x, y, w, h, pw, ph = (F(v, ONE) for v in longs(data))
    sx, sy = pw / w, ph / h
    fit, i, j = mode & 15, mode >> 4 & 15, mode >> 8
    if fit:
        sx = sy = min(sx, sy) if fit == 1 else max(sx, sy)
    tx, ty = ((pw - w * sx) * i / 2, (ph - h * sy) * j / 2) if fit else (0, 0)
    a, b, c, d, e, f = longs(out)
    assert b == c == 0
    for px, py in ((x, y), (x + w, y + h), (x, y + h)):
        ox = F(a, WIDE) * px + F(e, ONE) - ((px - x) * sx + tx)
        oy = F(d, WIDE) * py + F(f, ONE) - ((py - y) * sy + ty)
        worst_box = max(worst_box, abs(float(ox)), abs(float(oy)))
assert worst_box <= 2 / 64 / 1000, worst_box
assert longs(program.batch([], [(10, 0x111, packed(0, 0, 0, ONE, ONE, ONE))])[0][-1]) == [0] * 6

# --- Lengths and parts
UNITS = {"": 1, "px": 1, "pt": F(4, 3), "pc": 16, "in": 96, "cm": F(9600, 254), "mm": F(960, 254), "em": 20, "ex": 10, "%": 3}      # the font has 20 units, and the whole 300
lengths = [(rng.choice([str(rng.randrange(-50, 500)), f"{rng.uniform(-5, 5):.5f}", ".5", "1e2"]), rng.choice(list(UNITS))) for _ in range(5000)]
for (n, u), (ok, _, _, _, data) in zip(lengths, program.batch([], [(11, 20 * ONE, 300 * ONE, f" {n}{rng.choice([u, u.upper()])} ".encode()) for n, u in lengths], both=True)):
    assert ok and abs(longs(data)[0] - F(near(F(n))) * UNITS[u]) <= 1, (n, u, longs(data)[0], float(F(n) * UNITS[u]))
bad = ["", "px", "5 px", "5rem", "5vw", "5pxx", "5%%", "a", "5,", "3e9", "--5", "5e", "100000000in"]
assert not any(a[0] for a in program.batch([], [(11, t.encode()) for t in bad]))
parts = {"1": 65536, "0": 0, "0.5": 32768, "50%": 32768, "-1": 0, "2": 65536, "150%": 65536, " .25 ": 16384, "33.3333%": 21845, "x": None, "": None, "1 1": None, "5px": None, "1e9": 65536, "1e30": 65536}
for (text, want), (ok, _, _, _, data) in zip(parts.items(), program.batch([], [(12, t.encode()) for t in parts], both=True)):
    assert bool(ok) == (want is not None) and (not ok or longs(data) == [want]), (text, longs(data))

# --- Colours
SLOT = {n: i for i, n in enumerate(enum("SvgSlotKind", "contracts/compiled_ir.npk"))}


def slots(lines: list[str], otherwise: int = -1) -> tuple[list[int], list[tuple], list[str], bool]:
    text = "\n".join(lines).encode() + b"\n"
    [(full, count, n, m, data)] = program.batch([], [(13, otherwise, text)], both=True)
    values = longs(data)
    assert count == len(lines)
    table = [tuple(values[count + 4 * i:count + 4 * i + 4]) for i in range(n)]
    spans = values[count + 4 * n:]
    return values[:count], table, [text[spans[2 * i]:spans[2 * i + 1]].decode() for i in range(m)], bool(full)


def plain(lines: list[str]) -> list[int | None]:
    places, table, names, _ = slots(lines)
    assert not names
    return [None if p < 0 else table[p][1] for p in places]


COLOURS = {n: int(v, 16) for n, v in zip(gen_names.COLOURS[::2], gen_names.COLOURS[1::2])}
assert plain(list(COLOURS)) == [0xFF000000 | v for v in COLOURS.values()] and plain([n.upper() for n in COLOURS]) == [0xFF000000 | v for v in COLOURS.values()]
TABLE = {"#abc": 0xFFAABBCC, "#ABCD": 0xDDAABBCC, "#012345": 0xFF012345, "#01234567": 0x67012345, "#ab": None, "#abcde": None, "#xyz": None, "#": None, "transparent": 0, "rgb(1,2,3)": 0xFF010203,
         "rgb( 1 , 2 , 3 )": 0xFF010203, "RGB(1 2 3)": 0xFF010203, "rgb(1 2 3 / 0.5)": 0x80010203, "rgb(1 2 3 / 50%)": 0x80010203, "rgba(1,2,3,0.5)": 0x80010203, "rgba(1,2,3,1)": 0xFF010203,
         "rgb(1,2,3,0)": 0x00010203, "rgb(100%,0%,50%)": 0xFFFF0080, "rgb(300,-5,2.6)": 0xFFFF0003, "rgb(110%,-5%,20%)": 0xFFFF0033, "rgb(1,2)": None, "rgb(1,2,3,4,5)": None, "rgb(1 2,3)": None,
         "rgb(1,2 3)": None, "rgb(1 2 3 0.5)": None, "rgb(1,2,3/0.5)": None, "rgb(1/2/3)": None, "rgb 1,2,3": None, "rgb(1,2,3": None, "rgb(1,2,3)x": None, "rgb(a,b,c)": None, "rgb()": None,
         "hsl(0,100%,50%)": 0xFFFF0000, "hsl(120,100%,50%)": 0xFF00FF00, "hsl(240 100% 50%)": 0xFF0000FF, "hsl(120,100%,25%)": 0xFF008000, "hsl(-120,100%,50%)": 0xFF0000FF, "hsl(480deg 100% 50%)": 0xFF00FF00,
         "hsl(0.5turn 100% 50%)": 0xFF00FFFF, "hsl(200grad 100% 50%)": 0xFF00FFFF, "hsla(0,0%,50%,0.5)": 0x80808080, "hsl(0 0% 100% / 25%)": 0x40FFFFFF, "hsl(30,100%,50%)": 0xFFFF8000, "hsl(10%,1%,1%)": None,
         "hsl(3.14159265rad 100% 50%)": 0xFF00FFFF, "#123456 icc-color(foo, 0.1, 0.2)": None, "rgb(1,50%,3)": None, "rgb(1 50% 3)": 0xFF018003, "red blue": None, "": None, "color(srgb 1 0 0)": None, "lab(1 2 3)": None,
         "oklch(0.5 0.1 20)": None, "color-mix(in srgb, red, blue)": None, "CanvasText": None, "reddish": None, "  red  ": 0xFFFF0000, "none": None, "rgb(1.4,1.5,1.6)": 0xFF010202}
assert plain(list(TABLE)) == list(TABLE.values()), [(k, v, w) for (k, v), w in zip(TABLE.items(), plain(list(TABLE))) if v != w]
some = [(rng.uniform(-400, 800), rng.uniform(0, 100), rng.uniform(0, 100)) for _ in range(20000)]
for (h, s, l), got in zip(some, plain([f"hsl({h:.6f}, {s:.6f}%, {l:.6f}%)" for h, s, l in some])):
    want = [c * 255 for c in colorsys.hls_to_rgb(h / 360 % 1, l / 100, s / 100)]
    assert all(abs((got >> shift & 255) - c) <= 0.5001 for shift, c in zip((16, 8, 0), want)), (h, s, l, hex(got), want)

lines = ["currentColor", "currentcolor", "var(--a)", "var(--a, red)", "var( --a , red )", "var(--b,var(--a,var(--c, #123)))", "var(--a, currentColor)", "var(--a, none)", "VAR(--A)", "var(--a", "var(a)", "var(--)", "var(--a red)",
         "var(--a,)", "var(--a, bad)", "var(--a) x"]
places, table, names, full = slots(lines, 7)
assert names[:4] == ["--a", "--b", "--c", "--A"] and not full
kinds = lambda p: [] if p < 0 else [table[p]] + kinds(table[p][3] if table[p][0] == SLOT["ThemeVar"] and table[p][3] != 7 else -1)
assert all(places[i] == places[0] for i in (0, 1)) and table[places[0]][0] == SLOT["CurrentColor"]
assert table[places[2]] == (SLOT["ThemeVar"], 0, 0, 7) and places[3] == places[4]
assert [k[:3] for k in kinds(places[3])] == [(SLOT["ThemeVar"], 0, 0), (SLOT["Literal"], 0xFFFF0000, 0)]
assert [k[:3] for k in kinds(places[5])] == [(SLOT["ThemeVar"], 0, 1), (SLOT["ThemeVar"], 0, 0), (SLOT["ThemeVar"], 0, 2), (SLOT["Literal"], 0xFF112233, 0)]
assert [k[0] for k in kinds(places[6])] == [SLOT["ThemeVar"], SLOT["CurrentColor"]] and [k[0] for k in kinds(places[7])] == [SLOT["ThemeVar"], SLOT["None"]]
assert table[places[8]][2] == 3 and all(p == -1 for p in places[9:])
assert all(t[3] < i or t[3] == 7 for i, t in enumerate(table))
nested = lambda n: "var(--a," * n + "red" + ")" * n
places, table, _, _ = slots([nested(8), nested(9)])
assert places[0] >= 0 and places[1] == -1
assert not slots([f"var(--v{i})" for i in range(64)] * 2)[3] and slots([f"var(--v{i})" for i in range(65)])[3]

for level in "O0", "O2":
    program.run(level=level)
program.no_floats()
program.prove("proof_transforms", "proof_boxes", "proof_arcs", "proof_colours", domains="interval")
print(f"WP-10 PASS: {len(texts)} paths are read as the grammar says, {len(arcs)} arcs become {pieces} curves within {worst:.2f} of what is allowed, {exact} lists of transforms, {len(cases)} view boxes within "
      f"{worst_box:.1e} units, {len(COLOURS)} names and {len(TABLE) + len(some)} other colours")
