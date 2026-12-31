#!/usr/bin/env python3
"""WP-01 (AT-SVG-01): the words of an asset are read without leaving them, and maps of the plane are put together, turned back and used as exact numbers say."""

from array import array
from fractions import Fraction
from pathlib import Path
import random

from suite import Program

program = Program(Path(__file__).with_suffix(".npk"))
rng = random.Random(1)
MOST, ONE = (1 << 63) - 1, 1 << 36


def narrowed(v: int) -> int:
    return max(-MOST, min(MOST, v))


def rounded(v: Fraction) -> int:
    """To the nearest, halves upward"""
    return (2 * v.numerator + v.denominator) // (2 * v.denominator)


def entry() -> int:
    return rng.choice((0, ONE, -ONE, ONE // 2, rng.randrange(-4 * ONE, 4 * ONE), rng.getrandbits(rng.randrange(1, 63)) * rng.choice((1, -1))))


def some_map() -> list[int]:
    return [entry() for _ in range(4)] + [rng.getrandbits(rng.randrange(1, 56)) * rng.choice((1, -1)) for _ in range(2)]


rows = [(some_map(), some_map(), [rng.getrandbits(rng.randrange(1, 56)) * rng.choice((1, -1)) for _ in range(2)]) for _ in range(40000)]
data = array("q", [v for m, n, p in rows for v in m + n + p])
got = array("q", program.batch([], [(0, data.tobytes())], both=True)[0][-1])
assert len(got) == 17 * len(rows)
turned_back = 0
for i, ((a, b, c, d, e, f), (p, q, r, s, t, u), (x, y)) in enumerate(rows):
    mine = list(got[17 * i:17 * i + 17])
    row = lambda k, l, m, n: narrowed((k * l + m * n + (ONE >> 1)) >> 36)
    assert mine[:6] == [row(a, p, c, q), row(b, p, d, q), row(a, r, c, s), row(b, r, d, s), narrowed(row(a, t, c, u) + e), narrowed(row(b, t, d, u) + f)]
    assert mine[12:14] == [narrowed(row(a, x, c, y) + e), narrowed(row(b, x, d, y) + f)]
    det = a * d - b * c
    assert mine[14] == narrowed((det + (ONE >> 1)) >> 36)
    # The largest singular value, from above and never far
    s2 = (Fraction(a * a + b * b + c * c + d * d) ** 2 - 4 * det * det)
    stretch, total = mine[15], a * a + b * b + c * c + d * d
    good = ((total + float(s2) ** 0.5) / 2) ** 0.5
    assert good * (1 - 1e-12) <= stretch or stretch >= MOST >> 1, (good, stretch)
    assert stretch <= good * (1 + 1e-12) + 4
    assert mine[16] == (det != 0 and all(abs(v) < 1 << 62 for v in (a, b, c, d)) and abs(e) < 1 << 55 and abs(f) < 1 << 55)
    if det and all(abs(v) < 1 << 61 for v in (a, b, c, d)):
        for v, w in zip(mine[6:10], (d, -b, -c, a)):
            exact = Fraction(w * ONE * ONE, det)
            if abs(exact) < MOST and abs(det) >= 1 << 12:
                assert abs(v - exact) <= 1 + abs(exact) * Fraction(1 << 10, abs(det)), (v, float(exact), det)
                turned_back += 1

for level in "O0", "O2":
    program.run(level=level)
program.no_floats()
program.prove("proof_maps", "proof_words", domains="interval")
print(f"WP-01 PASS: {len(rows)} maps are put together and used exactly, {turned_back} entries of maps back are right")
