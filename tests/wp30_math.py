#!/usr/bin/env python3
"""WP-30 (AT-SVG-26): the fixed-point numbers. Products, quotients, roots and decimals are compared with Python's exact numbers, sines and angles
with its floating-point ones. Numbers of every size go in, the largest and the least among them, and nothing traps."""

from array import array
from fractions import Fraction
import math
from pathlib import Path
import random

from suite import Program

program = Program(Path(__file__).with_suffix(".npk"))
rng = random.Random(30)
MOST = (1 << 63) - 1
COUNT = 1 << 18
EDGES = [0, 1, -1, 2, -2, 3, 65535, 65536, 1 << 30, 1 << 31, 1 << 32, 1 << 58, 1 << 59, 1 << 60, 1 << 62, MOST, -MOST, -MOST - 1, MOST - 1]


def anything() -> int:
    if rng.random() < 0.05:
        return rng.choice(EDGES)
    return rng.getrandbits(rng.randrange(64)) * rng.choice((1, -1))


def rounded(n: int, d: int) -> int:
    """n / d to the nearest, halves away from zero"""
    if d < 0:
        n, d = -n, -d
    q = (2 * abs(n) + d) // (2 * d)
    return max(-MOST, min(MOST, q if n >= 0 else -q))


def ask(what: int, rows: list[tuple[int, int, int]]) -> list[int]:
    data = array("q", [v for row in rows for v in row])
    return list(array("q", program.batch([], [(what, data.tobytes())], both=True)[0][-1]))


rows = [(anything(), anything(), anything()) for _ in range(COUNT)]
rows += [(a, b, c) for a in EDGES for b in EDGES for c in EDGES]
near = [(q * d // b + rng.randrange(-1, 2), b, d) for q, b, d in ((anything() >> 2, anything() >> 34 or 1, anything() >> 34 or 1) for _ in range(COUNT // 4))]
near = [r for r in near if abs(r[0]) <= MOST]
# Where a guess of a digit of the quotient is farthest off: the upper half of the divisor is as small as it can be, and the lower one as large
hard = [(((1 << 62) + (1 << rng.randrange(1, 33)) - 1) >> rng.randrange(30), rng.getrandbits(rng.randrange(1, 63))) for _ in range(COUNT // 8)]
hard = [(d, q, d) for d, q in hard] + [((d * q + r) // b, b, d) for d, q in hard for b in (rng.getrandbits(62) | 1 << 61,) for r in (-1, 0, d - 1) if abs(d * q + r) // b <= MOST]
near += hard
assert ask(0, rows + near) == [rounded(a * b, d) if d else 0 for a, b, d in rows + near]
toward_zero = lambda n, d: max(-MOST, min(MOST, abs(n) // abs(d) * (1 if (n < 0) == (d < 0) else -1))) if d else 0
assert ask(11, rows + near) == [toward_zero(a * b, max(d, -MOST)) for a, b, d in rows + near]
shifts = [(a, b, rng.randrange(-1, 65)) for a, b, _ in rows]
assert ask(1, shifts) == [max(-MOST, min(MOST, (a * b + (1 << (s - 1))) >> s)) if 1 <= s <= 62 else 0 for a, b, s in shifts]

squares = [((r := rng.getrandbits(rng.randrange(1, 32))) ** 2 + d, 0, 0) for d in (-1, 0, 1) for _ in range(COUNT // 8)]
assert ask(2, rows + squares) == [math.isqrt(max(a, 0)) for a, _, _ in rows + squares]
lengths = [(a >> 1, b >> 1, 0) for a, b, _ in rows]
assert ask(3, lengths) == [math.isqrt(a * a + b * b) for a, b, _ in lengths]
assert ask(8, rows) == [max(a, 0).bit_length() for a, _, _ in rows]
assert ask(9, rows) == [v for a, b, _ in rows for v in (min(abs(a), MOST), min(a, b), max(a, b))]

TURN = 1 << 60
got = ask(4, rows + [(k << 57, 0, 0) for k in range(-9, 10)])
worst = 0.0
for i, (a, _, _) in enumerate(rows + [(k << 57, 0, 0) for k in range(-9, 10)]):
    angle = 2 * math.pi * ((a % TURN) / TURN)
    worst = max(worst, abs(got[2 * i] / 2**30 - math.sin(angle)), abs(got[2 * i + 1] / 2**30 - math.cos(angle)))
    if a % (TURN // 4) == 0:
        k = a // (TURN // 4) % 4
        assert got[2 * i:2 * i + 2] == [[0, 1 << 30], [1 << 30, 0], [0, -(1 << 30)], [-(1 << 30), 0]][k]
assert worst < 2**-29, worst
fine = ask(10, rows)
worst_fine = 0.0
for i, (a, _, _) in enumerate(rows):
    angle = 2 * math.pi * ((a % TURN) / TURN)
    worst_fine = max(worst_fine, abs(fine[2 * i] / 2**60 - math.sin(angle)), abs(fine[2 * i + 1] / 2**60 - math.cos(angle)))
assert worst_fine < 2**-38, worst_fine
said = f"sines within 2^{math.log2(worst):.1f}"
got = ask(5, rows)
worst = 0.0
for angle, (y, x, _) in zip(got, rows):
    good = math.atan2(y, x)
    off = abs(angle / TURN * 2 * math.pi - good)
    worst = max(worst, min(off, 2 * math.pi - off))
assert worst < 2**-31, worst
assert [ask(5, [(y, x, 0)])[0] for y, x in ((0, 0), (0, 5), (7, 0), (0, -3), (-2, 0))] == [0, 0, TURN // 4, TURN // 2, -TURN // 4]
said += f", angles within 2^{math.log2(worst):.1f}"
assert ask(6, rows) == [rounded((abs(a) % (360 << 32) * (1 if a >= 0 else -1)) % (360 << 32) * TURN, 360 << 32) for a, _, _ in rows]
got = ask(7, rows)
assert all(abs(g - max(-TURN, min(TURN, a)) / TURN * 2 * math.pi * 2**30) < 1 for g, (a, _, _) in zip(got, rows))

# Decimals: what a number is, where it ends, and what it is worth
BIG = 1 << 31


def number(text: str) -> tuple[int, str, int]:
    """length, digits without sign and exponent, exponent, read by the rules and not by a parser of someone else"""
    at = 0
    if text[at:at + 1] in ("+", "-"):
        at += 1
    start = at
    while text[at:at + 1].isdigit() or (text[at:at + 1] == "." and "." not in text[start:at]):
        at += 1
    digits = text[start:at]
    if not any(c.isdigit() for c in digits):
        return 0, "", 0
    exponent = 0
    if text[at:at + 1] in ("e", "E"):
        end = at + 1
        if text[end:end + 1] in ("+", "-"):
            end += 1
        if text[end:end + 1].isdigit():
            while text[end:end + 1].isdigit():
                end += 1
            exponent = int(text[at + 1:end])
            at = end
    return at, digits, exponent


def some_digits(most: int) -> str:
    return "".join(rng.choice("0123456789") for _ in range(rng.randrange(most + 1)))


def some_decimal() -> str:
    whole, part = some_digits(rng.choice((1, 3, 6, 10, 20))), some_digits(rng.choice((1, 3, 6, 12, 25)))
    if rng.random() < 0.2:
        whole = "0" * rng.randrange(30) + whole
    if rng.random() < 0.2:
        part = "0" * rng.randrange(30) + part
    text = rng.choice(("", "", "-", "+")) + whole + rng.choice((".", ".", "")) + part
    if rng.random() < 0.3:
        text += rng.choice("eE") + rng.choice(("", "+", "-")) + rng.choice((str(rng.randrange(12)), str(rng.randrange(45)), "", "0" * 9 + "2", "9" * 30))
    return text + rng.choice(("", "", "", "px", " ", ",", "-", ".", "e", "em", "%", "e-", "3.5", "%.1"))


lines = ["5.", ".5", "-.5", "+5", "1e-3", "2E+2", ".", "-", "+", "", "e5", ".e5", "1e", "1e+", "1em", "1e5m", "0", "-0", "0.5.5", "--1", "+-1", "1..2", "2147483647.99999", "2147483648",
         "-2147483648", "1e40", "1e-40", "0." + "0" * 40 + "1e41", "1" + "0" * 40 + "e-40", "0e999999999999999999999", "1e999999999999999999999", "1e-99999999999999999999",
         "0.00000762939453125", "0.00000762939453124", "999999999999999999", "0.999999999999999999", "123456789012345678e-17"]
lines += [some_decimal() for _ in range(COUNT // 2)]
slack = 0
for bits in 16, 24, 32, 36, 40, 0:
    most = min(BIG << bits, MOST)
    data = array("q", program.batch([], [(100, bits, "\n".join(lines).encode() + b"\n")], both=True)[0][-1])
    for i, line in enumerate(lines):
        value, more = data[2 * i], data[2 * i + 1]
        length, digits, exponent = number(line)
        assert (more >> 2, more & 1) == (length, length > 0), (line, more)
        if not length:
            assert value == 0
            continue
        if abs(exponent) > 5000:
            exponent = 5000 if exponent > 0 else -5000
        whole, _, part = digits.partition(".")
        mantissa = int(whole + part)
        exact = Fraction(mantissa) * Fraction(10) ** (exponent - len(part))
        size = min(math.floor(exact * 2**bits + Fraction(1, 2)), most)
        short = len(str(mantissa)) <= 18
        off = abs(abs(value) - size)
        assert off == 0 or (not short and off <= 1 + size // 10**17), (line, bits, value, size)
        slack += off
        assert value <= 0 if line.startswith("-") else value >= 0
        assert (more >> 1) & 1 == (abs(value) >= most), line

for level in "O0", "O2":
    program.run(level=level)
program.no_floats()
program.prove("proof_products", "proof_roots", "proof_angles", "proof_decimals", domains="interval")
print(f"WP-30 PASS: {len(rows) + len(near)} products and quotients, {len(rows) + len(squares)} roots, {len(lengths)} lengths and {6 * len(lines)} decimals are exact "
      f"({slack} of more than 18 digits end one unit away), {said}")
