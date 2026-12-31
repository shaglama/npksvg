#!/usr/bin/env python3
"""WP-21 (AT-SVG-22): 50,000 drawings that something is wrong with, plain and packed. Each is refused with a reason, or becomes an asset that is good, can be emitted for any renderer and searched. None
ends the program, takes more memory than the budget has, or a long time. --count and --seed give others."""

import argparse
from base64 import b64encode
from collections import Counter
import gzip
import random
import re
import resource

from assets import asset as folder
from compiler import ERRORS, program
from suite import ROOT, spread

options = argparse.ArgumentParser()
options.add_argument("--count", type=int, default=50000)
options.add_argument("--seed", type=int, default=21)
options = options.parse_args()

seeds = [p.read_bytes() for part in ("shapes", "structure", "painting", "masking", "paint-servers", "text", "filters") for p in sorted((folder("resvg") / "tests" / part).rglob("*.svg"))]
seeds += [p.read_bytes() for p in sorted((ROOT / "tests/corpus").glob("*.svg")) if p.stat().st_size < 30000]
seeds = [s for s in seeds if len(s) < 40000]
ATTRIBUTE = re.compile(rb"""\s([\w:-]+)\s*=\s*("[^"]*"|'[^']*')""")
ELEMENT = re.compile(rb"<[a-zA-Z][^<>]*/>")
NUMBER = re.compile(rb"-?\d*\.?\d+(?:e-?\d+)?")
values: dict[bytes, list[bytes]] = {}
for s in seeds:
    for m in ATTRIBUTE.finditer(s):
        values.setdefault(m[1], []).append(m[2][1:-1])
names, elements = sorted(values), sorted({m[0] for s in seeds for m in ELEMENT.finditer(s) if len(m[0]) < 400})
NUMBERS = [b"0", b"-1", b"1e9", b"-1e9", b"1e38", b"1e-38", b"9223372036854775807", b"-9223372036854775808", b"99999999999999999999999", b"0.0000001", b"2147483648", b"1e400", b"50%", b"-0", b"1e", b".", b"NaN", b"1px", b"3em", b"1000"]
ODD = [b"<", b">", b"&", b'"', b"]]>", b"--", b"<!--", b"url(#", b")", b"(", b";", b"{", b"}", b"\0", b"\xff", b"\xe2\x82", b"none", b"inherit", b"var(--a)", b"calc(1 + 2)", b"<g>", b"</g>", b"M", b"Z", b"A1 1 0 0 0", b",", b" ", b"%", b"#", b"!important"]


def spoiled(chance: random.Random) -> bytes:
    if chance.random() < 0.1:               # drawings in a drawing, one of which may be good
        inside = [spoiled(chance) if chance.random() < 0.7 else chance.choice(seeds) for _ in range(chance.choice((1, 2, 3)))]
        return b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><style>rect{fill:red}</style>' + b"".join(
            b'<image id="a" width="50" height="50" href="data:image/svg+xml;base64,' + b64encode(d) + b'"/><rect width="9" height="9"/>' for d in inside) + b"</svg>"
    d = bytearray(chance.choice(seeds))
    for _ in range(chance.choice((1, 1, 2, 3, 5, 9))):
        kind = chance.random()
        at = chance.randrange(len(d) + 1)
        if kind < 0.3 and (found := list(NUMBER.finditer(d))):
            m = chance.choice(found)
            d[m.start():m.end()] = chance.choice(NUMBERS) if chance.random() < 0.7 else b"%d" % chance.randrange(-10 ** chance.randrange(1, 12), 10 ** chance.randrange(1, 12))
        elif kind < 0.6 and (found := list(ATTRIBUTE.finditer(d))):
            m = chance.choice(found)
            if chance.random() < 0.7:           # another value that this attribute has somewhere
                d[m.start(2) + 1:m.end(2) - 1] = chance.choice(values.get(m[1], [b""])).replace(m[2][:1], b"")
            else:                               # another attribute
                name = chance.choice(names)
                d[m.start():m.end()] = b" " + name + b'="' + chance.choice(values[name]).replace(b'"', b"") + b'"'
        elif kind < 0.72:
            at = d.find(b"<", at)
            if at > 0:
                d[at:at] = chance.choice(elements)
        elif kind < 0.8:
            d[at:at] = chance.choice(ODD)
        elif kind < 0.86 and d:
            d[at % len(d)] ^= 1 << chance.randrange(8)
        elif kind < 0.92:
            del d[at:at + chance.choice((1, 2, 9, 50))]
        elif kind < 0.98:
            to = chance.randrange(len(d) + 1)
            d[at:at] = d[min(at, to):max(at, to)][:3000]
        else:
            del d[at:]
    if chance.random() < 0.1:
        d = bytearray(gzip.compress(bytes(d), 1, mtime=0))
        if chance.random() < 0.5:
            d[chance.randrange(len(d))] ^= 1 << chance.randrange(8)
    return bytes(d)


def ask(cases: list[bytes], both: bool) -> tuple[list[tuple], float]:
    begin = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime
    answers = program.batch([], [(0, 4 | i % 4, c) for i, c in enumerate(cases)], both=both)
    return answers, resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime - begin


def narrowed(cases: list[bytes], is_wrong) -> list[bytes]:
    """The one case for which something is wrong"""
    while len(cases) > 1:
        # Which kind of text and ids a case gets depends on its place
        half = max(4, len(cases) // 8 * 4) if len(cases) > 4 else 1
        first = next((part for part in (cases[i:i + half] for i in range(0, len(cases), half)) if is_wrong(part)), None)
        if first is None:
            break
        cases = first
    return cases


def traps(cases: list[bytes]) -> bool:
    try:
        ask(cases, False)
    except AssertionError:
        return True
    return False


SIZE = 200


def work(number: int) -> tuple:
    chance = random.Random(f"{options.seed} {number}")
    cases = [spoiled(chance) for _ in range(SIZE)]
    try:
        answers, seconds = ask(cases, number % 10 == 0)
    except AssertionError as error:
        return str(error), narrowed(cases, traps)[0][:3000]
    if seconds > 8:
        slow = narrowed(cases, lambda part: ask(part, False)[1] > 2)
        if len(slow) == 1:
            return f"{seconds:.1f} s", slow[0][:3000]
    bad = [c[:3000] for c, (code, said, _, _, _) in zip(cases, answers) if code == 0 and ERRORS[said] not in ("None", "ScratchFull") or said < 0]
    if bad:
        return "not a good asset", bad[0]
    return Counter(ERRORS[code] for code, *_ in answers), max(a[3] for a in answers), max(a[2] for a in answers), seconds


rows = spread(work, list(range(options.count // SIZE)))
wrong = [r for r in rows if len(r) == 2]
for why, what in wrong[:5]:
    print(why, what, sep="\n")
assert not wrong, len(wrong)
said = sum((r[0] for r in rows), Counter())
assert said["None"] > options.count // 4 and max(r[1] for r in rows) <= (64 << 20) + 65536 and max(r[2] for r in rows) <= 65536
print(f"WP-21 PASS: of {options.count} spoiled drawings {said['None']} become good assets, and the others are refused: { {k: n for k, n in said.most_common() if k != 'None'} }; at most {max(r[1] for r in rows) >> 20} MiB, "
      f"and {max(r[3] for r in rows) / SIZE * 1000:.1f} ms for one on average in the slowest {SIZE}")
