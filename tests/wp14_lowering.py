#!/usr/bin/env python3
"""WP-14, WP-16, WP-28 (AT-SVG-15, 16, 24): what gradients, clips, opacity, masks, blend modes, patterns and markers become. The nodes of an asset are compared with what is written here by hand,
and points with numbers that were worked out."""

import math

from compiler import FEATURES, compiled, emitted, program, shapes, svg
from drawing import KINDS

R = '<rect width="40" height="40" {}/>'
STOPS = '<stop offset="0" stop-color="red"/><stop offset="1" stop-color="blue"/>'


def one(document: str, **more):
    [asset] = compiled([document], both=True, **more)
    assert not isinstance(asset, str), (document, asset)
    return asset


def argb(asset, slot: int) -> int:
    return int(asset.slots[slot][1]) & 0xFFFFFFFF


def kinds(asset) -> str:
    return " ".join(KINDS[k & 15] for k in asset.nodes[:, 0].tolist())


def points(asset, g: list[int]) -> list[tuple[float, float]]:
    unit = 2.0 ** (asset.shift - g[11])
    return [(g[1] / unit + asset.view[0], g[2] / unit + asset.view[1]), (g[3] / unit, g[4] / unit), (g[5] / unit, g[6] / unit)]


near = lambda a, b, off=2 / 335000: all(abs(x - y) <= off for x, y in zip(a, b))         # two units of asset space

# --- Gradients: where they go from and to
LINEAR = {
    ('', 'x="10" y="20"'): ((10, 20), (50, 20)), ('x1="0" y1="0" x2="0" y2="1"', ''): ((0, 0), (0, 40)), ('x1="25%" x2="75%"', ''): ((10, 0), (30, 0)),
    ('gradientUnits="userSpaceOnUse" x1="5" y1="6" x2="25" y2="6"', ''): ((5, 6), (25, 6)), ('gradientUnits="userSpaceOnUse"', ''): ((0, 0), (100, 0)),
    ('gradientUnits="userSpaceOnUse" x1="10" x2="20" gradientTransform="translate(5 7) scale(2)"', ''): ((25, 7), (45, 7)),
    ('gradientUnits="userSpaceOnUse" x1="10" x2="20" gradientTransform="rotate(90)"', ''): ((0, 10), (0, 20)),
    # A line of one colour goes along (1, 1) after this, so that the colours change across it: from (10, 0) by half of (10, -10)
    ('gradientUnits="userSpaceOnUse" x1="10" x2="20" gradientTransform="skewX(45)"', ''): ((10, 0), (15, -5)),
}
assets = compiled([svg(f'<linearGradient id="g" {g}>{STOPS}</linearGradient>' + R.format(f'fill="url(#g)" {r}')) for g, r in LINEAR], both=True)
for ((g, r), (start, end)), a in zip(LINEAR.items(), assets):
    [row] = a.gradients.tolist()
    p, q, _ = points(a, row)
    assert row[0] == 0 and near(p, start) and near((q[0] + a.view[0], q[1] + a.view[1]), end), (g, p, q)
# A box that isn't square turns the direction of a slanted gradient
a = one(svg(f'<linearGradient id="g" x2="1" y2="1">{STOPS}</linearGradient><rect width="40" height="20" fill="url(#g)"/>'))
p, q, _ = points(a, a.gradients[0].tolist())
assert near(p, (0, 0)) and near(q, (16, 32))                    # the line of one colour through (40, 20) goes to (80, 0)
RADIAL = {
    '': ((20, 20), (20, 0), (0, 20), (0, 0), 0), 'cx="0" cy="0" r="1"': ((0, 0), (40, 0), (0, 40), (0, 0), 0), 'fx="0.75"': ((20, 20), (20, 0), (0, 20), (0.5, 0), 0),
    'fr="10%"': ((20, 20), (20, 0), (0, 20), (0, 0), 0.2), 'gradientUnits="userSpaceOnUse" cx="10" cy="10" r="5" gradientTransform="matrix(2 1 0 3 4 5)"': ((24, 45), (10, 5), (0, 15), (0, 0), 0),
    'gradientUnits="userSpaceOnUse" cx="50%" cy="10" r="10%"': ((50, 10), (10, 0), (0, 10), (0, 0), 0),
}
assets = compiled([svg(f'<radialGradient id="g" {g}>{STOPS}</radialGradient>' + R.format('fill="url(#g)"')) for g in RADIAL], both=True)
for (g, (middle, u, v, focus, inner)), a in zip(RADIAL.items(), assets):
    [row] = a.gradients.tolist()
    p, q, r = points(a, row)
    assert row[0] == 1 and near(p, middle) and near(q, u) and near(r, v) and near((row[7] / 65536, row[8] / 65536, row[12] / 65536), (*focus, inner), 1e-4), (g, p, q, r)
spreads = compiled([svg(f'<linearGradient id="g" spreadMethod="{s}">{STOPS}</linearGradient>' + R.format('fill="url(#g)"')) for s in ("pad", "reflect", "repeat", "x")])
assert [a.gradients[0][0] >> 4 for a in spreads] == [0, 1, 2, 0]


def painted(gradient: str, shape: str = R.format('fill="url(#g) lime"')) -> str:
    """What a gradient becomes: its stops, or the one colour that is left of it, or nothing"""
    a = one(svg(gradient + shape))
    if not len(a.nodes):
        return "nothing"
    if a.nodes[0][0] & 64:
        return " ".join(f"{o / 65536:g}:{argb(a, s):08x}" + (f"*{alpha / 65536:g}" if alpha < 65536 else "") for o, s, alpha in a.stops.tolist())
    return f"{argb(a, a.nodes[0][3]):08x}" + (f"*{a.nodes[0][4] / 65536:g}" if a.nodes[0][4] < 65536 else "")


G = '<linearGradient id="g" {}>{}</linearGradient>'
stop = lambda o, c, more="": f'<stop offset="{o}" stop-color="{c}" {more}/>'
TABLE = {
    G.format("", STOPS): "0:ffff0000 1:ff0000ff", G.format("", stop(0.5, "red") + stop(0.2, "blue") + stop(2, "lime")): "0.5:ffff0000 0.5:ff0000ff 1:ff00ff00",
    G.format("", stop("-1", "red") + stop("30%", "blue", 'stop-opacity="0.5"')): "0:ffff0000 0.300003:ff0000ff*0.5", G.format("", ""): "ff00ff00", G.format("", stop(0.3, "red", 'stop-opacity=".25"')): "ffff0000*0.25",
    G.format('x1="1" x2="1"', STOPS): "ff0000ff", f'<radialGradient id="g" r="0">{STOPS}</radialGradient>': "ff0000ff", f'<radialGradient id="g" r="-1">{STOPS}</radialGradient>': "ff0000ff",
    G.format('href="#h"', "") + f'<linearGradient id="h">{STOPS}</linearGradient>': "0:ffff0000 1:ff0000ff", G.format('xlink:href="#h"', stop(0, "lime") + stop(1, "lime")) + f'<linearGradient id="h">{STOPS}</linearGradient>': "0:ff00ff00 1:ff00ff00",
    G.format('href="#h"', "") + f'<radialGradient id="h">{STOPS}</radialGradient>': "0:ffff0000 1:ff0000ff", G.format('href="#g"', STOPS): "0:ffff0000 1:ff0000ff",
    G.format('href="#h"', "") + '<linearGradient id="h" href="#g"/>': "ff00ff00", '<rect id="g"/>': "nothing", "": "ff00ff00", G.format('gradientTransform="scale(0)"', STOPS): "0:ffff0000 1:ff0000ff",
}
for text, want in TABLE.items():
    if text == '<rect id="g"/>':
        assert painted("", '<rect id="g" width="9" height="9" fill="url(#g)"/>') == "nothing"
    else:
        assert painted(text) == want, (text, painted(text), want)
assert painted(G.format("", STOPS), '<line x2="9" stroke="url(#g) lime"/>') == "ff00ff00" and painted(G.format("", STOPS), '<line x2="9" stroke="url(#g)"/>') == "nothing"    # a box without a height
light = one(svg(G.format('color-interpolation="linearRGB"', STOPS) + R.format('fill="url(#g)"')))
assert len(light.stops) == 17 and argb(light, light.stops[8][1]) & 0xFFFFFF == 0xBC00BC                      # half of the light is 188

# --- What is drawn alone, and what only shows in parts
CLIP = '<clipPath id="c">{}</clipPath>'
MASK = '<mask id="m" {}><rect width="50" height="50" fill="white"/></mask>'
two = R.format("") + '<rect x="20" width="40" height="40"/>'
TABLE = {
    R.format(""): "Path", R.format('stroke="red"'): "Path Path", R.format('stroke="red" fill="none"'): "Path", R.format('fill="none"'): "", R.format('visibility="hidden"'): "", R.format('fill="transparent"'): "",
    # One paint takes the opacity itself, more are drawn alone first
    R.format('opacity="0.5"'): "Path", R.format('opacity="0.5" stroke="red"'): "Layer Path Path PopLayer", f'<g opacity="0.5">{two}</g>': "Layer Path Path PopLayer", f'<g opacity="0">{two}</g>': "",
    f'<g opacity="1">{two}</g>': "Path Path", f'<g style="isolation:isolate">{two}</g>': "Layer Path Path PopLayer", R.format('style="mix-blend-mode:multiply"'): "Layer Path PopLayer",
    # Clips: a rectangle, one outline, and a mask for what can't be one
    CLIP.format('<rect width="9" height="9"/>') + R.format('clip-path="url(#c)"'): "ClipRect Path PopClip", CLIP.format('<rect width="9" height="9" rx="2"/>') + R.format('clip-path="url(#c)"'): "ClipPath Path PopClip",
    CLIP.format('<rect width="9" height="9" transform="rotate(90)"/>') + R.format('clip-path="url(#c)"'): "ClipRect Path PopClip", CLIP.format('<rect width="9" height="9" transform="rotate(9)"/>') + R.format('clip-path="url(#c)"'): "ClipPath Path PopClip",
    CLIP.format('<rect width="9" height="9"/><circle cx="50" r="5"/><circle cx="70" r="5"/>') + R.format('clip-path="url(#c)"'): "ClipPath Path PopClip",
    CLIP.format('<rect width="9" height="9"/><circle r="5"/>') + R.format('clip-path="url(#c)"'): "Layer Path Mask Path Path EndMask PopLayer",
    CLIP.format('<rect width="9" height="9"/><circle cx="50" r="5" clip-rule="evenodd"/>') + R.format('clip-path="url(#c)"'): "Layer Path Mask Path Path EndMask PopLayer",
    CLIP.format('<rect width="9" height="9" clip-path="url(#d)"/>') + '<clipPath id="d"><circle r="5"/></clipPath>' + R.format('clip-path="url(#c)"'): "Layer Path Mask ClipPath Path PopClip EndMask PopLayer",
    CLIP.format("") + R.format('clip-path="url(#c)"'): "", CLIP.format('<g><rect width="9" height="9"/></g>') + R.format('clip-path="url(#c)"'): "", R.format('clip-path="url(#none)"'): "Path",
    CLIP.format('<rect width="1" height="1"/>').replace("id=", 'clipPathUnits="objectBoundingBox" id=') + '<line x2="9" stroke="red" clip-path="url(#c)"/>': "",
    MASK.format("") + R.format('mask="url(#m)"'): "Layer Path Mask Path EndMask PopLayer", MASK.format('width="0"') + R.format('mask="url(#m)"'): "Layer Path Mask EndMask PopLayer", R.format('mask="url(#none)"'): "Path",
    MASK.format("") + R.format('mask="url(#m)" transform="rotate(9)"'): "Layer Path Mask ClipPath Path PopClip EndMask PopLayer", MASK.format("") + CLIP.format('<circle r="5"/>') + R.format('mask="url(#m)" clip-path="url(#c)" opacity=".5"'):
        "ClipPath Layer Path Mask Path EndMask PopLayer PopClip",
    # An element is cut and then put onto what is behind it. What is inside of a cut group sees nothing of that
    CLIP.format('<circle r="5"/>') + R.format('clip-path="url(#c)" style="mix-blend-mode:multiply"'): "ClipPath Layer Path PopLayer PopClip",
    CLIP.format('<circle r="5"/>') + '<g clip-path="url(#c)"><g>' + R.format('style="mix-blend-mode:multiply"') + "</g></g>": "ClipPath Layer Layer Path PopLayer PopLayer PopClip",
    CLIP.format('<circle r="5"/>') + f'<g clip-path="url(#c)">{two}</g>' + R.format('style="mix-blend-mode:multiply"'): "ClipPath Path Path PopClip Layer Path PopLayer",
    f'<svg x="5" width="9" height="9">{two}</svg>': "ClipRect Path Path PopClip", f'<svg x="5" width="9" height="9" overflow="visible">{two}</svg>': "Path Path",
}
for (text, want), a in zip(TABLE.items(), compiled([svg(t) for t in TABLE], both=True)):
    assert kinds(a) == want, (text, kinds(a), want)
half = one(svg(R.format('opacity="0.5" fill-opacity="0.5"')))
assert half.nodes[0][4] == 16384
layer = one(svg(f'<g opacity="0.25" style="mix-blend-mode:screen">{two}</g>'))
assert layer.nodes[0][4] == 16384 and layer.nodes[0][3] == 2 and layer.layers == 1
both_ways = compiled([svg(MASK.format(m) + R.format('mask="url(#m)"')) for m in ("", 'mask-type="alpha"', 'style="mask-type:alpha"', 'color-interpolation="linearRGB"')])
assert [a.nodes[2][0] & 0xA0 for a in both_ways] == [0x20, 0, 0, 0xA0]
unit = 2.0 ** both_ways[0].shift
assert near([v / unit for v in both_ways[0].nodes[2][5:9]], (-4, -4, 44, 44)) and near([v / unit for v in one(svg(MASK.format('maskUnits="userSpaceOnUse" x="1" y="2" width="30%" height="4"') + R.format('mask="url(#m)"'))).nodes[2][5:9]], (1, 2, 31, 6))
assert near([v / unit for v in one(svg(MASK.format('maskContentUnits="objectBoundingBox"').replace('width="50" height="50"', 'width=".5" height=".25"') + R.format('mask="url(#m)"'))).nodes[3][5:9]], (0, 0, 20, 10))
assert sum((13933, 46871, 4732)) == 65536

# --- Patterns: the outlines of all tiles are one
P = '<pattern id="p" width="10" height="10" patternUnits="userSpaceOnUse" {}>{}</pattern>'
dots = one(svg(P.format("", '<rect width="4" height="4" fill="red"/><rect x="5" width="2" height="2" fill="blue"/>') + R.format('fill="url(#p)"')))
assert kinds(dots) == "ClipPath Path Path PopClip" and [len(shapes(dots, i)) for i in (1, 2)] == [16, 16] and shapes(dots, 1)[5][0] == (10, 10)
cut = one(svg(P.format("", '<rect x="8" width="4" height="4"/>') + R.format('fill="url(#p)"')))
assert {max(x for x, _ in s) - min(x for x, _ in s) for s in shapes(cut, 1)} == {2.0}
rich = one(svg(P.format("", f'<g opacity=".5">{two}</g>') + R.format('fill="url(#p)"')))
assert kinds(rich) == "ClipPath " + "ClipRect Layer Path Path PopLayer PopClip " * 16 + "PopClip"
many = one(svg('<pattern id="p" width=".01" height=".01" patternUnits="userSpaceOnUse"><rect width="1" height="1"/></pattern>' + R.format('fill="url(#p) red"')))
assert many.features == FEATURES["pattern"] and kinds(many) == "Path" and argb(many, many.nodes[0][3]) == 0xFFFF0000
assert kinds(one(svg(P.format("", '<rect width="4" height="4" fill="url(#p)"/>') + R.format('fill="url(#p)"')))) in ("ClipPath PopClip", "ClipPath " + "ClipRect PopClip " * 16 + "PopClip")

# --- Markers: the corner of each is at its vertex, and its size and direction are what they should be
M = '<marker id="m" markerWidth="4" markerHeight="4" {}><path d="M0 0H2V1z"/></marker>'
L = '<path d="{}" fill="none" stroke-width="2" {}/>'
ALL = 'marker-start="url(#m)" marker-mid="url(#m)" marker-end="url(#m)"'


def placed(marker: str, path: str, which: str = ALL) -> list[tuple]:
    """The corner of each marker, and where its other two corners are from there"""
    a = one(svg(M.format(marker) + L.format(path, which)))
    out = []
    for i, k in enumerate(a.nodes[:, 0].tolist()):
        if KINDS[k & 15] == "Path":
            (p, q, r), = shapes(a, i)
            out.append(tuple(round(v, 4) for v in (*p, q[0] - p[0], q[1] - p[1], r[0] - p[0], r[1] - p[1])))
    return out


s = round(math.sqrt(0.5), 4)
plain = (4, 0, 4, 2)
assert placed("", "M10 10H30V50") == [(10, 10, *plain), (30, 10, *plain), (30, 50, *plain)]
assert placed("", "M10 10H30V50", 'marker-end="url(#m)"') == [(30, 50, *plain)] and placed("", "M10 10H30V50", 'marker-mid="url(#m)"') == [(30, 10, *plain)]
assert placed('markerUnits="userSpaceOnUse"', "M10 10H30", 'marker-end="url(#m)"') == [(30, 10, 2, 0, 2, 1)] and placed('orient="90"', "M10 10H30", 'marker-end="url(#m)"') == [(30, 10, 0, 4, -2, 4)]
assert placed('refX="1" refY="2"', "M10 10H30", 'marker-end="url(#m)"') == [(28, 6, *plain)]
assert near(sum(placed('orient="auto"', "M10 10H30V50"), ()), (10, 10, *plain, 30, 10, 4 * s, 4 * s, 2 * s, 6 * s, 30, 50, 0, 4, -2, 4), 2e-4)
assert placed('orient="auto-start-reverse"', "M10 10H30") == [(10, 10, -4, 0, -4, -2), (30, 10, *plain)]
closed = placed('orient="auto"', "M10 10H30V30H10z")
assert len(closed) == 5 and near(closed[0], closed[4]) and near(closed[0], (10, 10, 4 * s, -4 * s, 6 * s, -2 * s), 2e-4)
assert [p[:2] for p in placed("", "M10 10H30H30V50")] == [(10, 10), (30, 10), (30, 10), (30, 50)] and placed("", "M10 10", ALL) == [(10, 10, *plain), (10, 10, *plain)]
assert near(sum(placed('viewBox="0 0 8 8"', "M10 10H30", 'marker-end="url(#m)"'), ()), (30, 10, 2, 0, 2, 1), 2e-4)
assert len(placed("", "M10 10A5 5 0 0 1 30 10")) == 2                                                          # an arc is one command, whatever becomes of it
a = one(svg(M.format("") + L.format("M10 10H30", 'marker-end="url(#m)"')))
assert kinds(a) == "ClipRect Path PopClip" and kinds(one(svg(M.format('overflow="visible"') + L.format("M10 10H30", 'marker-end="url(#m)"')))) == "Path"
assert kinds(one(svg('<marker id="m"><path d="M0 0H1V1" marker-end="url(#m)"/></marker>' + L.format("M0 0H9", 'marker-end="url(#m)"')))) == "ClipRect Path PopClip"
assert compiled([svg(M.format("") + L.format("M0 0" + "h1" * 400000, ALL))]) == ["BudgetExceeded"]

# --- Lines whose width doesn't depend on the size stay lines
a = one(svg('<path d="M10 10H90" fill="none" stroke="red" stroke-width="3" vector-effect="non-scaling-stroke" stroke-dasharray="4 2" stroke-linecap="round" stroke-linejoin="bevel"/>'))
assert kinds(a) == "Stroke" and a.strokes.tolist() == [[3 << 16, 1 | 3 << 4, 4 << 16, 0, 0, 2]] and a.dashes.tolist() == [4 << 16, 2 << 16] and shapes(a, 0) == [[(10, 10), (90, 10)]]

# --- The document of a glyph stands in the em square, and is as large as that where it doesn't say otherwise
SIZES = {'viewBox="0 0 100 50"': ((0, 0, 100, 50), (100, 50), (1000, 1000)), "": ((0, 0, 300, 150), (300, 150), (1000, 1000)), 'viewBox="1 2 100 50" width="20"': ((1, 2, 100, 50), (20, 10), (20, 1000)),
         'width="50%" height="40"': ((0, 0, 300, 40), (300, 40), (1000, 40)), 'viewBox="0 0 8 8" width="3" height="4"': ((0, 0, 8, 8), (3, 4), (3, 4))}
for attributes, (view, alone, glyph) in SIZES.items():
    a, b = one(svg("<path d='M0 0H9V9z'/>", attributes)), one(svg("<path d='M0 0H9V9z'/>", attributes), glyph=True)
    assert (a.view, a.size, b.size) == (view, alone, glyph) and b.view == (view if "viewBox" in attributes else (0, 0, *glyph)), (attributes, a.view, a.size, b.view, b.size)
program.no_floats()
print(f"WP-14 PASS: {len(LINEAR) + len(RADIAL) + 1} gradients begin and end where they should, {len(TABLE)} ways to clip, mask and layer become the nodes that they should, and so do patterns and markers")
