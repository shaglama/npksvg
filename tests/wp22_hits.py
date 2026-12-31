#!/usr/bin/env python3
"""WP-22 (AT-SVG-21): what is under a point. The answers are those of whole numbers for polygons, of the reference renderer for icons, and of the formula for rings and lines of a fixed width."""

from fractions import Fraction as F
import math
import random
import struct

import suite         # says where these are
import numpy as np

from assets import asset as folder
from compiler import ERRORS, compiled, hits, program, svg
from drawing import KINDS, drawn
from suite import spread

rng = random.Random(22)


def one(inside: str, **more):
    [asset] = compiled([svg(inside)], ids=True, **more)
    assert not isinstance(asset, str), (inside, asset)
    return asset


def winding(corners: list[tuple[int, int]], x: F, y: F) -> int:
    n = 0
    for (ax, ay), (bx, by) in zip(corners, corners[1:] + corners[:1]):
        if (ay <= y) != (by <= y):
            along = ax + (y - ay) * F(bx - ax, by - ay)
            n += (1 if by > ay else -1) * (along > x)
    return n


# --- Polygons of whole numbers: points beside every line
count = 0
for even in False, True:
    for i in range(60):
        corners = [(rng.randrange(2, 98), rng.randrange(2, 98)) for _ in range(rng.choice((3, 4, 5, 7, 12)))] if i > 9 else [(a := rng.randrange(40), b := rng.randrange(40)), (a + 9 + i, b), (a + 9 + i, b + 30), (a, b + 30)]
        shape = one(f'<polygon id="p" points="{" ".join(f"{x},{y}" for x, y in corners)}" fill-rule="{"evenodd" if even else "nonzero"}"/>')
        points = [(rng.uniform(0, 100), rng.uniform(0, 100)) for _ in range(40)]
        for (ax, ay), (bx, by) in zip(corners, corners[1:] + corners[:1]):
            length = math.hypot(bx - ax, by - ay)
            if length > 0:
                for t in 0.3, 0.5, 0.71:
                    for away in -1, 1:
                        points.append((ax + (bx - ax) * t + away * (by - ay) / length / 64, ay + (by - ay) * t - away * (bx - ax) / length / 64))
        for p, (node, name) in zip(points, hits(shape, points)):
            n = winding(corners, F(p[0]), F(p[1]))
            inside = n % 2 != 0 if even else n != 0
            assert (node == 0) == inside and name == ("p" if inside else ""), (corners, even, p, node)
            count += 1

# --- Rings, by the radius
for r, w in ((30, 8), (20, 1), (40, 0.5), (5, 9.5), (25, 60)):
    ring = one(f'<circle cx="50" cy="50" r="{r}" fill="none" stroke="red" stroke-width="{w}"/>')
    off = 2 * ring.tolerance / 2 ** ring.shift + 1e-4
    for radius, want in ((r + w / 2 - off, True), (r + w / 2 + off, False), (r - w / 2 + off, True), (r - w / 2 - off, w > 2 * r), (0, w > 2 * r), (r, True)):
        points = [(50 + abs(radius) * math.cos(a), 50 + abs(radius) * math.sin(a)) for a in np.arange(0, 6.28, 0.13)]
        points = [p for p in points if all(0 <= v <= 100 for v in p)]
        assert all((node >= 0) == want for node, _ in hits(ring, points)), (r, w, radius)

# --- What is on top, clips, masks, copies, pictures
R = '<rect {} width="40" height="40"/>'
scene = one(R.format('id="a"') + R.format('id="b" x="20" opacity="0.1"') + '<g id="c">' + R.format('x="60"') + "</g>" + R.format('x="60" y="60"') + R.format('id="d" x="20" y="60" fill="none"'))
assert [name for _, name in hits(scene, [(5, 5), (30, 5), (50, 5), (70, 5), (70, 70), (30, 70), (5, 90)])] == ["a", "b", "b", "c", "", "", ""]
assert [node for node, _ in hits(scene, [(5, 5), (70, 70), (5, 90)])] == [0, 3, -1]
clips = one('<clipPath id="k"><circle cx="20" cy="20" r="10"/></clipPath><clipPath id="r"><rect width="30" height="30"/></clipPath><mask id="m"><rect width="5" height="5" fill="white"/></mask>'
            + R.format('id="a" clip-path="url(#k)"') + '<g clip-path="url(#r)">' + R.format('id="b" x="20" y="20"') + '<g clip-path="url(#k)">' + R.format('id="c"') + "</g>" + R.format('id="d" x="28"') + "</g>"
            + R.format('id="e" x="50" mask="url(#m)"') + R.format('id="f" y="50" visibility="hidden"'))
assert [name for _, name in hits(clips, [(20, 12), (12, 12), (25, 25), (35, 35), (22, 22), (29, 5), (31, 5), (70, 20), (2, 2), (10, 60)])] == ["c", "", "c", "", "c", "d", "", "e", "", ""]
copies = one('<defs><rect id="a" width="9" height="9"/><g id="g"><rect id="b" width="9" height="9"/><rect x="20" width="9" height="9"/></g></defs><use id="u" xlink:href="#a"/><use id="v" y="20" xlink:href="#g"/><use y="40" xlink:href="#g"/>')
assert [name for _, name in hits(copies, [(5, 5), (5, 25), (25, 25), (5, 45), (25, 45)])] in (["u", "v", "v", "b", "g"], ["a", "b", "v", "b", "g"], ["a", "b", "g", "b", "g"]), hits(copies, [(5, 5), (5, 25), (25, 25), (5, 45), (25, 45)])
PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAoAAAAKCAIAAAACUFjqAAAAEklEQVR4nGP4z8CABzGMSjNgCRYAt8pjnQuW9k0AAAAASUVORK5CYII="
picture = one(f'<image id="i" x="20" y="20" width="40" height="40" transform="rotate(45 40 40)" xlink:href="{PNG}"/>')
assert [name for _, name in hits(picture, [(40, 40), (40, 13), (40, 11), (13, 40), (11, 40), (22, 22), (67, 40), (69, 40)])] == ["i", "i", "", "i", "", "", "i", ""]
line = one('<path id="p" d="M10 50H90M50 10Q90 10 90 40" fill="none" stroke="red" stroke-width="4" vector-effect="non-scaling-stroke"/>')
for size, scale in ((100, 120), (400, 120), (400, 240), (50, 180)):
    half = 2 * scale / 120 * 100 / size             # in units of the document
    assert [node >= 0 for node, _ in hits(line, [(30, 50 + 0.95 * half), (30, 50 + 1.05 * half), (90 + 0.9 * half, 50), (90 + 1.1 * half, 50), (80, 17.5), (50, 10 - 0.95 * half), (50, 10 - 1.05 * half)], size, size, scale)] \
        == [True, False, True, False, True, True, False], (size, scale)
assert hits(scene, [(-2000, 5), (5, 1e6), (-0.5, 5)]) == [(-1, "")] * 3

# --- Any numbers at all: a viewport or a point that makes no sense shows nothing, and ends nothing
NUMBERS = [0, 1, -1, 64, 6400, 1 << 26, 1 << 31, 1 << 40, (1 << 40) + 1, 1 << 53, 1 << 60, 1 << 62, (1 << 63) - 1, -(1 << 62), -(1 << 63)]
cases = [[rng.choice(NUMBERS) for _ in range(7)] for _ in range(20000)] + [[0, 0, 6400, 6400, 120, 640, 3200]]
for asset in line, scene, picture:
    answers = program.batch([], [(6, struct.pack("<7q", *c) + asset.data) for c in cases], both=True)
    assert all(ERRORS[code] in ("None", "ScratchFull") and (node < 0 or c[2] > 0 and c[3] > 0) for (node, _, code, _, _), c in zip(answers, cases))
    if asset is line:
        assert answers[-1][0] == 0

# --- Icons, at the middles of 256 x 256 pixels
files = [f for name, inside in (("lucide", "package/icons"), ("tabler", "package/icons/filled"), ("mdi", "package/svg"), ("codicons", "package/src/icons")) for f in sorted((folder(name) / inside).glob("*.svg"))[::97][:15]]


def compare(path) -> int:
    [asset] = compiled([path.read_bytes()])
    alpha = drawn(asset, 256, 256, finer=1)[..., 3]
    w, h = asset.view[2:]
    points = [(asset.view[0] + (x + 0.5) * w / 256, asset.view[1] + (y + 0.5) * h / 256) for y in range(256) for x in range(256)]
    found = np.array([node >= 0 for node, _ in hits(asset, points, 256, 256)]).reshape(256, 256)
    assert w == h and not (found & (alpha < 1e-6)).any() and not (~found & (alpha > 1 - 1e-6)).any(), path
    return int((alpha > 1 - 1e-6).sum())


covered = spread(compare, files)
assert len(files) > 50 and min(covered) > 100
program.no_floats()
print(f"WP-22 PASS: {count} points beside the lines of polygons are found as whole numbers say, rings and lines as wide as they are, and {len(files) * 65536} points of {len(files)} icons as they are drawn")
