#!/usr/bin/env python3
"""WP-15 (AT-SVG-17): where text goes, and pictures in the document. The hook of the test program draws a box for each character, half as wide as the font is high, so that every place can be
worked out by hand. Pictures of each kind are stored as they are, with their size, and what is wrong with one is no error of the document."""

import base64
import gzip
import io
from pathlib import Path
import tempfile

import suite         # says where these are
from PIL import Image

from compiler import FEATURES, compiled, program, shapes, svg
from drawing import KINDS


def one(document: str, **more):
    [asset] = compiled([document], both=True, **more)
    assert not isinstance(asset, str), (document[:200], asset)
    return asset


def boxes(text: str) -> list[tuple]:
    """The lower left corner and the height of each character that is drawn"""
    a = one(svg(text), text=True)
    out = []
    for i, k in enumerate(a.nodes[:, 0].tolist()):
        if KINDS[k & 15] == "Path":
            for corners in shapes(a, i):
                x, y = [p[0] for p in corners], [p[1] for p in corners]
                out.append((round(min(x), 3), round(max(y), 3), round(2 * (max(y) - min(y)), 3)))
    return out


at = lambda x, y, *more, size=10: [(x + k, y, size) for k in more]
F = 'font-size="10"'
TABLE = {
    f'<text x="5" y="20" {F}>abc</text>': at(5, 20, 0, 5, 10), f'<text x="5" y="20" {F}>a b</text>': at(5, 20, 0, 10), f'<text y="20" {F}>é€😀b</text>': at(0, 20, 0, 5, 10, 15),
    # White space
    f'<text {F}>\n   a \t\n b  \n</text>': at(0, 0, 0, 10), f'<text {F} xml:space="preserve"> a  b </text>': at(0, 0, 5, 20), f'<text {F}>a <tspan> b</tspan></text>': at(0, 0, 0, 10),
    f'<text {F}>a<tspan> b</tspan></text>': at(0, 0, 0, 10), f'<text {F}>a<!-- x -->b<![CDATA[c]]></text>': at(0, 0, 0, 5, 10), f'<text {F}>  </text>': [], f'<text {F}/>': [],
    # Places
    f'<text x="5" y="20" dx="1" dy="2" {F}>ab</text>': at(6, 22, 0, 5), f'<text x="5 50 80" y="20" {F}>abcd</text>': [(5, 20, 10), (50, 20, 10), (80, 20, 10), (85, 20, 10)],
    f'<text x="5" y="20 30" {F}>ab</text>': [(5, 20, 10), (10, 30, 10)], f'<text dx="0 3 0 4" {F}>abcd</text>': at(0, 0, 0, 8, 13, 22), f'<text x="10%" y="20%" {F}>a</text>': at(10, 20, 0),
    f'<text x="1em" y="1ex" {F}>a</text>': at(10, 5, 0), f'<text x="5" y="20" {F}>a<tspan x="50">b</tspan>c</text>': [(5, 20, 10), (50, 20, 10), (55, 20, 10)],
    f'<text x="5" y="20" {F}>a<tspan dy="3">b</tspan>c</text>': [(5, 20, 10), (10, 23, 10), (15, 23, 10)], f'<text x="1 2 3 4" {F}>a<tspan x="50">bc</tspan>d</text>': [(1, 0, 10), (50, 0, 10), (3, 0, 10), (4, 0, 10)],
    # Anchors move everything from one place that is given to the next
    f'<text x="50" y="20" {F} text-anchor="middle">abcd</text>': at(40, 20, 0, 5, 10, 15), f'<text x="50" y="20" {F} text-anchor="end">abcd</text>': at(30, 20, 0, 5, 10, 15),
    f'<text x="50" {F} text-anchor="end">ab<tspan x="80">c</tspan></text>': [(40, 0, 10), (45, 0, 10), (75, 0, 10)], f'<text x="50" {F} text-anchor="end">ab<tspan {F}>cd</tspan></text>': at(30, 0, 0, 5, 10, 15),
    f'<text x="50" {F} direction="rtl">ab</text>': at(40, 0, 0, 5),
    # Styles inside of a line
    f'<text {F}>a<tspan font-size="20">b</tspan>c</text>': [(0, 0, 10), (5, 0, 20), (15, 0, 10)], f'<text {F} letter-spacing="2">abc</text>': at(0, 0, 0, 7, 14), f'<text {F} word-spacing="3">a b</text>': at(0, 0, 0, 13),
    f'<text y="20" {F}>a<tspan baseline-shift="super">b</tspan><tspan baseline-shift="sub">c</tspan></text>': [(0, 20, 10), (5, 16, 10), (10, 22, 10)],
    f'<text {F}>a<tspan display="none">b</tspan>c</text>': at(0, 0, 0, 5), f'<text {F}>a<tspan visibility="hidden">b</tspan>c</text>': at(0, 0, 0, 10), f'<text {F}><a>ab</a></text>': at(0, 0, 0, 5),
    f'<text {F}>a<title>x</title><foo>y</foo>b</text>': at(0, 0, 0, 5), '<text font-size="0">a</text>': [], f'<text x="5" transform="scale(2)" {F}>a</text>': [(10, 0, 20)],
}
for text, want in TABLE.items():
    assert boxes(text) == want, (text, boxes(text), want)
colours = one(svg(f'<text {F} fill="red">a<tspan fill="blue">b</tspan><tspan stroke="lime">c</tspan></text>'), text=True)
assert [int(colours.slots[row[3]][1]) & 0xFFFFFF for row in colours.nodes.tolist()] == [0xFF0000, 0xFF, 0xFF0000, 0xFF00]
clip = one(svg(f'<clipPath id="c"><text {F}>ab</text></clipPath><rect width="9" height="9" y="-9" clip-path="url(#c)"/>'), text=True)
assert [KINDS[k & 15] for k in clip.nodes[:, 0].tolist()] == ["ClipPath", "Path", "PopClip"]
gradient = one(svg(f'<linearGradient id="g"><stop/><stop offset="1" stop-color="red"/></linearGradient><text {F} y="20" fill="url(#g)">abcd</text>'), text=True)
unit = 2.0 ** gradient.shift
assert gradient.gradients[0][1] == 0 and abs(gradient.gradients[0][3] / unit - 18.75) < 1e-4                       # the box of the four boxes
without = one(svg(f"<text {F}>abc</text><rect width='9' height='9'/>"))
assert without.features == FEATURES["text"] and len(without.nodes) == 1
assert one(svg(f'<text {F}><textPath href="#a">abc</textPath></text>'), text=True).features == FEATURES["text path"]
assert compiled([svg(f"<text>{'a' * 1100000}</text>")], text=True) == ["BudgetExceeded"]

# --- Pictures
image = Image.new("RGB", (30, 20), "red")
files = {}
for kind in "PNG", "JPEG", "WEBP", "GIF":
    out = io.BytesIO()
    image.save(out, kind)
    files[kind] = out.getvalue()
uri = lambda data, kind="image/png": f"data:{kind};base64,{base64.b64encode(data).decode()}"
E = '<image href="{}" {}/>'
for i, (kind, data) in enumerate(files.items()):
    a = one(svg(E.format(uri(data, "image/" + kind.lower()), 'x="10" y="20" width="60" height="40"')))
    [(head, w, h, start, size, x, y, ax, ay, bx, by, _)] = a.images.tolist()
    unit = 2.0 ** a.shift
    assert head == i | 16 and (w, h, size) == (30, 20, len(data)) and a.bytes[start:start + size] == data and not a.features
    assert [round(v / unit, 4) for v in (x, y, ax, ay, bx, by)] == [10, 20, 60, 0, 0, 40]
sizes = {'': (0, 0, 30, 20), 'width="60"': (0, 0, 60, 40), 'height="10"': (0, 0, 15, 10), 'width="60" height="60"': (0, 10, 60, 40), 'width="60" height="60" preserveAspectRatio="xMinYMax"': (0, 20, 60, 40),
         'width="60" height="60" preserveAspectRatio="none"': (0, 0, 60, 60), 'width="0" height="9"': None, 'x="5" width="60" height="60" preserveAspectRatio="xMidYMid slice"': (-10, 0, 90, 60)}
for more, want in sizes.items():
    a = one(svg(E.format(uri(files["PNG"]), more)))
    got = [round(v / 2.0 ** a.shift, 4) for v in a.images[0][[5, 6, 7, 10]].tolist()] if len(a.images) else None
    assert got == (list(want) if want else None), (more, got, want)
assert [KINDS[k & 15] for k in one(svg(E.format(uri(files["PNG"]), 'width="9" height="9" preserveAspectRatio="none slice"'))).nodes[:, 0].tolist()] == ["Image"]
assert len(one(svg(E.format(uri(files["PNG"]).replace("base64,", "base64,\n  "), ""))).images) == 1 and one(svg(E.format(uri(files["PNG"]), 'image-rendering="pixelated"'))).images[0][0] == 0
wrong = {uri(files["PNG"])[:-7] + "!": "bad image", uri(files["PNG"][:12]): "bad image", uri(b"nothing"): "bad image", "data:image/png;base64,": "bad image", "a.png": "external", "file:///etc/passwd": "external",
         "http://example.org/a.png": "external", ".?../../etc/passwd": "external", "%2e%2e/a": "external", "data:image/svg+xml,<svg": "bad image", uri(b"<svg/>", "image/svg+xml"): "bad image"}
for href, why in wrong.items():
    a = one(svg(E.format(href.replace("<", "&lt;"), "") + '<rect width="9" height="9"/>'))
    assert a.features == FEATURES[why] and [KINDS[k & 15] for k in a.nodes[:, 0].tolist()] == ["Path"], (href, a.features)
# Too many pixels are too many, whatever is decoded of them: this one says that it has 5000 x 4000
large = io.BytesIO()
Image.new("1", (5000, 4000)).save(large, "PNG")
assert compiled([svg(E.format(uri(large.getvalue()), ""))]) == ["BudgetExceeded"]
# Drawings in drawings, packed or not
inner = svg('<rect width="10" height="10" fill="red"/>', 'width="20" height="10" viewBox="0 0 40 20"')
for href in uri(inner.encode(), "image/svg+xml"), uri(gzip.compress(inner.encode()), "image/svg+xml"), "data:image/svg+xml;utf8," + inner.replace("%", "%25").replace("<", "%3C").replace('"', "'"):
    a = one(svg(E.format(href, 'x="10" width="80" height="80"')))
    assert [KINDS[k & 15] for k in a.nodes[:, 0].tolist()] == ["ClipRect", "Path", "PopClip"] and shapes(a, 1) == [[(10, 20), (30, 20), (30, 40), (10, 40)]], shapes(a, 1)
# One that is broken somewhere leaves nothing behind that the next one could stumble over
for broken in inner[:60], inner[:-6], inner.replace('width="10"', "wid<th"), inner.replace("<rect", "<g><text>a</text><style>rect{fill:red}</style><rect a= "):
    for order in (broken, inner), (inner, broken, inner), (broken, broken, broken, inner):
        a = one(svg("".join(E.format(uri(d.encode(), "image/svg+xml"), 'x="10" width="80" height="80"') for d in order)))
        assert a.features == FEATURES["bad image"] and [KINDS[k & 15] for k in a.nodes[:, 0].tolist()] == ["ClipRect", "Path", "PopClip"] * order.count(inner), (broken, order)
# The caller's own files: a folder, and nothing for what is inside of a picture
with tempfile.TemporaryDirectory() as folder:
    (Path(folder) / "a.png").write_bytes(files["PNG"])
    (Path(folder) / "b.svg").write_text(svg(E.format("a.png", "") + '<rect width="9" height="9"/>'))
    (Path(folder) / "c.svg").write_text(svg(E.format("c.svg", "") + '<rect width="9" height="9"/>'))
    a, b, c, d = compiled([svg(E.format(f, 'width="50" height="50"')) for f in ("a.png", "b.svg", "c.svg", "none.png")], folder=Path(folder))
    assert len(a.images) == 1 and not a.features and not len(b.images) and b.features == FEATURES["external"] and len(c.nodes) == 3 and d.features == FEATURES["external"]
program.no_floats()
print(f"WP-15 PASS: {len(TABLE)} texts have their characters where they belong, and pictures of {len(files)} kinds and drawings are stored or drawn as they are; {len(wrong)} that can't be are left out")
