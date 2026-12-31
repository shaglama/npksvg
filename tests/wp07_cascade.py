#!/usr/bin/env python3
"""WP-07 (AT-SVG-06, AT-SVG-08): which style an element has, and what a document draws. Computed values are compared with a table written by hand, and matching of random
selectors with a naive matcher that tries everything. References, conditions and views become the tree that they should, cycles draw nothing, and bombs end."""

from array import array
from pathlib import Path
import random
import sys
import time

from suite import ROOT, Program, enum

sys.path.insert(0, str(ROOT / "tools"))
import gen_names

program = Program(Path(__file__).with_suffix(".npk"))
rng = random.Random(7)
ONE, WIDE = 1 << 24, 1 << 36
ERRORS = enum("SvgError", "contracts/svg_types.npk")
SLOTS = enum("SvgSlotKind", "contracts/compiled_ir.npk")
PAINTS = enum("PaintKind", "style/cascade_defs.npk")
KINDS = enum("TreeKind", "style/cascade_defs.npk")
FEATURES = {"filter": 1, "pattern": 2, "foreign": 4, "animation": 8, "script": 16, "own": 256, "external": 2048}
FIELDS = """color visibility opacity fill.kind fill.slot fill.node fill-opacity fill-rule stroke.kind stroke.slot stroke.node stroke-opacity stroke-width cap join miter dashes
dash-offset non-scaling paint-order clip-path clip-rule mask mask-type marker-start marker-mid marker-end stop-color stop-opacity overflow family.from family.to font-size
font-weight font-style anchor space""".split()


def svg(inside: str, attributes: str = "") -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" {attributes}>{inside}</svg>'


def ask(kind: int, documents: list[tuple]) -> list[tuple]:
    """Of (text, id, nodes, ops): the error, its place, the features, the numbers, and the slots"""
    cases = []
    for text, *more in documents:
        name, nodes, ops = [*more, *("", 0, 0)[len(more):]]
        cases.append((kind, len(name.encode()), nodes, ops, (name + text).encode()))
    out = []
    for (code, features, count, slots, data) in program.batch([], cases, both=True):
        values = array("q", data).tolist()
        cut = len(values) - 4 * slots
        out.append((ERRORS[code], features, count, values[:cut], [tuple(values[cut + 4 * i:cut + 4 * i + 4]) for i in range(slots)]))
    return out


def colour(slots: list[tuple], i: int) -> str:
    if i < 0:
        return "none"
    kind, argb, name, fallback = slots[i]
    return {"Literal": f"#{argb:08x}", "CurrentColor": "current", "None": "nothing", "ThemeVar": f"var{name}({colour(slots, fallback)})"}[SLOTS[kind]]


def elements(text: str) -> list[int]:
    """The numbers of the elements, by their ids in the order in which they are"""
    return re.findall(r'<(\w+)[^>]*?(?: id="(\w+)")?[^>]*>', text)


import re


def styles(documents: list[str]) -> list[dict[str, dict]]:
    out = []
    for text, (error, _, _, values, slots) in zip(documents, ask(0, [(d,) for d in documents])):
        assert error == "None", (error, text)
        # The ids of all elements in order; texts are counted as nodes too, so only elements come out
        ids = [m[1] if (m := re.search(r'\bid="([^"]*)"', tag)) else "" for tag in re.findall(r"<([a-zA-Z][^>]*)>", re.sub(r"<style.*?</style>", "<style>", text, flags=re.S))]
        size = 2 + len(FIELDS)
        assert len(values) == size * len(ids), (text, len(values) / size, len(ids))
        found = {}
        for i, name in enumerate(ids):
            row = dict(zip(FIELDS, values[size * i + 2:size * (i + 1)]))
            row["display"] = values[size * i + 1]
            for key in "color", "stop-color":
                row[key] = colour(slots, row[key])
            for key in "fill", "stroke":
                kind = PAINTS[row[key + ".kind"]]
                row[key] = {"Slot": colour(slots, row[key + ".slot"]), "Url": f"url{row[key + '.node']}({colour(slots, row[key + '.slot'])})"}.get(kind, kind)
            found[name] = row
        out.append(found)
    return out


RED, GREEN, BLUE, BLACK = "#ffff0000", "#ff008000", "#ff0000ff", "#ff000000"
css = lambda sheet, inside: svg(f"<style>{sheet}</style>{inside}")
R = '<rect id="r" class="a b"/>'
TABLE = [
    # The order of sources
    (svg('<rect id="r"/>'), "fill", BLACK), (svg('<rect id="r"/>'), "stroke", "None"), (svg('<rect id="r" fill="red"/>'), "fill", RED),
    (css("rect{fill:blue}", '<rect id="r" fill="red"/>'), "fill", BLUE), (css("rect{fill:blue}", '<rect id="r" fill="red" style="fill:green"/>'), "fill", GREEN),
    (css("rect{fill:blue !important}", '<rect id="r" style="fill:green"/>'), "fill", BLUE), (css("rect{fill:blue ! important}", '<rect id="r" style="fill:green!important"/>'), "fill", GREEN),
    (css("*{fill:blue}", '<rect id="r" fill="red"/>'), "fill", BLUE),
    # Weight before order, order after weight
    (css("#r{fill:red}.a{fill:blue}rect{fill:green}", R), "fill", RED), (css("rect{fill:green}.a{fill:blue}#r{fill:red}", R), "fill", RED), (css(".a{fill:blue}rect{fill:green}", R), "fill", BLUE),
    (css(".a{fill:blue}.b{fill:green}", R), "fill", GREEN), (css(".b{fill:green}.a{fill:blue}", R), "fill", BLUE), (css(".a.b{fill:red}.b{fill:green}", R), "fill", RED),
    (css("rect.a{fill:red}.b{fill:green}", R), "fill", RED), (css("svg rect{fill:red}rect{fill:green}", R), "fill", RED), (css(".a{fill:red;fill:blue}", R), "fill", BLUE),
    (css(".a{fill:red!important;fill:blue}", R), "fill", RED), (css("#r{fill:red}#r.a{fill:blue}#r{fill:green}", R), "fill", BLUE),
    # Selectors
    (css("g rect{fill:red}", f'<g><g>{R}</g></g>'), "fill", RED), (css("g > rect{fill:red}", f'<g><a>{R}</a></g>'), "fill", BLACK), (css("g>rect{fill:red}", f'<a><g>{R}</g></a>'), "fill", RED),
    (css("a > g rect{fill:red}", f'<a><g><g>{R}</g></g></a>'), "fill", RED), (css("a > g > rect{fill:red}", f'<a><g><g>{R}</g></g></a>'), "fill", BLACK),
    (css("#x .y rect{fill:red}", f'<g id="x"><g class="z y"><a>{R}</a></g></g>'), "fill", RED), (css("a, .a , b{fill:red}", R), "fill", RED), (css("rect:hover, .a{fill:red}", R), "fill", RED),
    (css("rect:hover{fill:red}", R), "fill", BLACK), (css("g + rect{fill:red}", f"<g/>{R}"), "fill", BLACK), (css("g ~ rect{fill:red}", f"<g/>{R}"), "fill", BLACK),
    (css("rect[id]{fill:red}", R), "fill", RED),
    (css("[class~=b][id=r]{fill:red}rect.a.b{fill:lime}", R), "fill", "#ff00ff00"), (css("[class~=b][id=r]{fill:red}rect.b{fill:lime}", R), "fill", RED), (css("rect[data-x]{fill:red}", R), "fill", BLACK),
    (css('rect[id="r" x]{fill:red}', R), "fill", BLACK), (css("rect[id=]{fill:red}", R), "fill", BLACK), (css("rect[id{fill:red}", R), "fill", BLACK), (css("rect[*|id]{fill:red}", R), "fill", BLACK),
    (css("rect[data-x]{fill:red}", '<rect id="r" data-xy="1"/>'), "fill", BLACK), (css("rect[data-x='1,}{']{fill:red}", '<rect id="r" data-x = "1,}{"/>'), "fill", RED),
    (css(r"rect[data-x='\31']{fill:red}", '<rect id="r" data-x="1"/>'), "fill", BLACK), (css("g[data-x] rect{fill:red}", f'<g data-x="">{R}</g>'), "fill", RED),
    (css("rect[x]{fill:red}", '<rect id="r" xmlns:q="urn:q" q:x="1"/>'), "fill", BLACK), (css("rect::before{fill:red}", R), "fill", BLACK), (css("rect:first-child{fill:red}", R), "fill", BLACK), (css("*.a{fill:red}", R), "fill", RED),
    (css("Rect{fill:red}", R), "fill", BLACK), (css(".A{fill:red}", R), "fill", BLACK), (css("g#x > * > rect{fill:red}", f'<g id="x"><a>{R}</a></g>'), "fill", RED), (css("#q#r{fill:red}", R), "fill", BLACK),
    (css("#r#r{fill:red}#r{fill:blue}", R), "fill", RED), (css("g > {fill:red}", R), "fill", BLACK), (css(".a .a{fill:red}", R), "fill", BLACK),
    # What stands around rules
    (css("@import url(x.css);rect{fill:red}", R), "fill", RED), (css("@media print{rect{fill:blue}}rect{fill:red}", R), "fill", RED), (css("@font-face{font-family:x;src:url(a;b)}rect{fill:red}", R), "fill", RED),
    (css("/* rect{fill:blue} */rect{/* a */fill/**/:/*b*/red/* c */}", R), "fill", RED), (css("<![CDATA[rect{fill:red}]]>", R), "fill", RED), (css("<![CDATA[<!-- rect{fill:red} -->]]>", R), "fill", RED),
    (css("rect{fill:red", R), "fill", RED), (css("rect{fill:red;}}.a{fill:blue}", R), "fill", RED), (css("rect{foo:bar;;fill:red;stroke}", R), "fill", RED), (css("rect{fill:reddish}", '<rect id="r" fill="blue"/>'), "fill", BLUE),
    (css("rect{fill:red;fill:reddish}", R), "fill", RED), (css("rect{FILL:RED}", R), "fill", RED), (svg(f'<style type="text/foo">rect{{fill:red}}</style>{R}'), "fill", BLACK),
    (svg(f'<style type="text/css">rect{{fill:red}}</style>{R}'), "fill", RED), (svg(f'<style type="">rect{{fill:red}}</style>{R}'), "fill", RED), (svg(f"{R}<style>rect{{fill:red}}</style>"), "fill", RED),
    # Inheritance
    (svg(f'<g fill="red">{R}</g>'), "fill", RED), (svg(f'<g opacity="0.5">{R}</g>'), "opacity", 65536), (svg('<g opacity="0.5"><rect id="r" opacity="inherit"/></g>'), "opacity", 32768),
    (svg('<g fill="red"><rect id="r" fill="initial"/></g>'), "fill", BLACK), (svg('<g fill="red"><rect id="r" fill="unset"/></g>'), "fill", RED), (svg('<g opacity=".5"><rect id="r" style="opacity:unset"/></g>'), "opacity", 65536),
    (css("g{fill:red}rect{fill:inherit}", '<g><rect id="r" fill="blue"/></g>'), "fill", RED),
    # Colours of the text around
    (svg('<g color="red"><rect id="r" fill="currentColor"/></g>'), "color", RED), (svg('<g color="red" fill="currentColor"><rect id="r" color="blue"/></g>'), "fill", "current"),
    (svg('<g color="red" fill="currentColor"><rect id="r" color="blue"/></g>'), "color", BLUE), (svg('<g color="red"><rect id="r" color="currentColor"/></g>'), "color", RED),
    (svg('<rect id="r"/>'), "color", "current"), (svg('<rect id="r" fill="var(--x)"/>'), "fill", f"var0({BLACK})"), (svg('<g fill="red"><rect id="r" fill="var(--x)"/></g>'), "fill", f"var0({RED})"),
    (svg('<rect id="r" stroke="var(--x)"/>'), "stroke", "var0(nothing)"), (svg('<rect id="r" fill="var(--x, blue)"/>'), "fill", f"var0({BLUE})"), (css(".a{fill:var(--x, currentColor)}", R), "fill", "var0(current)"),
    # Values
    (svg('<rect id="r" fill="none"/>'), "fill", "None"), (svg('<rect id="r" stroke="url(#no)"/>'), "stroke", "url-2(none)"), (svg('<rect id="r" stroke="url(#no) red"/>'), "stroke", f"url-2({RED})"),
    (svg('<linearGradient id="g"/><rect id="r" stroke="url(#g)"/>'), "stroke", "url1(none)"), (svg("""<linearGradient id="g"/><rect id="r" stroke="url( '#g' ) none"/>"""), "stroke", "url1(nothing)"),
    (svg('<rect id="g"/><rect id="r" stroke="url(#g) blue"/>'), "stroke", f"url-2({BLUE})"), (svg('<rect id="r" fill="context-fill"/>'), "fill", "ContextFill"), (svg('<rect id="r" fill="context-stroke"/>'), "fill", "ContextStroke"),
    (svg('<rect id="r" fill-opacity="50%"/>'), "fill-opacity", 32768), (svg('<rect id="r" stroke-width="2mm"/>'), "stroke-width", round(2 * 96 / 25.4 * ONE)), (svg('<rect id="r" stroke-width="-1"/>'), "stroke-width", ONE),
    (svg('<rect id="r" stroke-width="2em" font-size="10"/>'), "stroke-width", 20 * ONE), (svg('<g font-size="10" stroke-width="2em"><rect id="r" font-size="50"/></g>'), "stroke-width", 20 * ONE),
    (svg('<g font-size="10"><g font-size="2em"><rect id="r" font-size="150%"/></g></g>'), "font-size", 30 * ONE), (svg('<g font-size="10"><rect id="r" font-size="1ex"/></g>'), "font-size", 5 * ONE),
    (svg('<rect id="r"/>'), "font-size", 16 * ONE), (svg('<rect id="r" style="font:italic bold 20px/2 Foo, Bar"/>'), "font-size", 20 * ONE), (svg('<rect id="r" style="font:italic bold 20px/2 Foo, Bar"/>'), "font-weight", 700),
    (svg('<g font-weight="bold"><rect id="r" font-weight="bolder"/></g>'), "font-weight", 900), (svg('<rect id="r" font-weight="lighter"/>'), "font-weight", 100), (svg('<rect id="r" font-weight="350"/>'), "font-weight", 350),
    (svg('<rect id="r" stroke-dasharray="1 2,3"/>'), "dashes", 3), (svg('<rect id="r" stroke-dasharray="1 -2"/>'), "dashes", 0), (svg('<g stroke-dasharray="1 2"><rect id="r"/></g>'), "dashes", 2),
    (svg('<g stroke-dasharray="1 2"><rect id="r" stroke-dasharray="none"/></g>'), "dashes", 0), (svg('<rect id="r" stroke-miterlimit="0.5"/>'), "miter", 4 << 16), (svg('<rect id="r" stroke-miterlimit="10"/>'), "miter", 10 << 16),
    (svg('<rect id="r" stroke-linecap="round" stroke-linejoin="bevel"/>'), "cap", 1), (svg('<rect id="r" stroke-linejoin="arcs"/>'), "join", 0), (svg('<rect id="r" stroke-linejoin="bevel"/>'), "join", 3),
    (svg('<rect id="r" paint-order="stroke"/>'), "paint-order", 213), (svg('<rect id="r" paint-order="markers stroke"/>'), "paint-order", 321), (svg('<rect id="r" paint-order="fill fill"/>'), "paint-order", 123),
    (svg('<rect id="r" vector-effect="non-scaling-stroke"/>'), "non-scaling", 1), (svg('<g vector-effect="non-scaling-stroke"><rect id="r"/></g>'), "non-scaling", 0),
    (svg('<clipPath id="c"/><rect id="r" clip-path="url(#c)"/>'), "clip-path", 1), (svg('<clipPath id="c"/><rect id="r" clip-path="url(#d)"/>'), "clip-path", -2), (svg('<mask id="c"/><rect id="r" clip-path="url(#c)"/>'), "clip-path", -2),
    (svg('<clipPath id="c"/><g clip-path="url(#c)"><rect id="r"/></g>'), "clip-path", -1), (svg('<mask id="c"/><rect id="r" mask="url(#c)"/>'), "mask", 1), (css(".a{marker:url(#m)}", f'<marker id="m"/>{R}'), "marker-mid", 3),
    (svg('<marker id="m"/><rect id="r" marker="url(#m)"/>'), "marker-mid", -1), (svg('<marker id="m"/><g marker-end="url(#m)"><rect id="r"/></g>'), "marker-end", 1), (svg('<rect id="r" visibility="hidden"/>'), "visibility", 1),
    (svg('<g visibility="hidden"><rect id="r" visibility="visible"/></g>'), "visibility", 0), (svg('<rect id="r" display="none"/>'), "display", 0), (svg('<g display="none"><rect id="r"/></g>'), "display", 1),
    (svg('<stop id="r" stop-color="red"/>'), "stop-color", RED), (svg('<g stop-color="red"><stop id="r"/></g>'), "stop-color", BLACK), (svg('<rect id="r" overflow="visible"/>'), "overflow", 2),
    (svg('<rect id="r" overflow="scroll"/>'), "overflow", 1), (svg('<rect id="r" xml:space="preserve"/>'), "space", 1), (svg('<rect id="r" fill-rule="evenodd" clip-rule="evenodd"/>'), "fill-rule", 1),
    (css("rect{fill:url(#g)}", f'<linearGradient id="g"/>{R}'), "fill", "url3(none)"), (svg('<linearGradient id="g"/><linearGradient id="g"/><rect id="r" fill="url(#g)"/>'), "fill", "url1(none)"),
]
for (text, key, want), found in zip(TABLE, styles([t for t, _, _ in TABLE])):
    assert found["r"][key] == want, (text, key, found["r"][key], want)

# --- Random selectors, next to a matcher that tries all ways


def asks(name: str, how: str, value: str, fold: bool, attributes: dict[str, str]) -> bool:
    """One [attribute] of a selector"""
    has = attributes.get(name)
    if has is None or not how:
        return has is not None
    if fold:
        has, value = has.lower(), value.lower()
    some = value != ""
    return {"": True, "=": has == value, "~=": some and " " not in value and value in has.split(), "|=": has == value or has.startswith(value + "-"), "^=": some and has.startswith(value),
            "$=": some and has.endswith(value), "*=": some and value in has}[how]


def fits(compound: tuple, node: dict) -> bool:
    tag, name, classes, tests = compound
    return tag in ("*", node["tag"]) and name in (None, node["id"]) and set(classes) <= set(node["class"]) and all(asks(*t, node["more"]) for t in tests)


def matches(selector: list, node: dict) -> bool:
    *rest, (_, compound) = selector
    if not fits(compound, node):
        return False
    if not rest:
        return True
    if selector[-1][0] == ">":
        return node["parent"] is not None and matches(rest, node["parent"])
    p = node["parent"]
    while p is not None:
        if matches(rest, p):
            return True
        p = p["parent"]
    return False


VALUES = ["a", "b", "a-b", "a b", "ba", "A", "", "abab b"]


def written(name: str, how: str, value: str, fold: bool) -> str:
    pad = lambda: rng.choice(["", "", " "])
    if not how:
        return f"[{pad()}{name}{pad()}]"
    quote = rng.choice(["'", '"', "" if re.fullmatch(r"[a-zA-Z-]+", value) else "'"])
    return f"[{pad()}{name}{pad()}{how}{pad()}{quote}{value}{quote}{rng.choice(' ' if not quote else ['', ' ']) + rng.choice('iI') if fold else pad()}{pad()}]"


def some_selector() -> tuple[str, list]:
    parts, text = [], ""
    for i in range(rng.choice((1, 1, 2, 2, 3, 4))):
        tag = rng.choice(["*", "", "g", "a", "rect", "svg"])
        name = rng.choice([None] * 5 + ["p", "q", "r"])
        classes = rng.sample("xyz", rng.choice((0, 0, 1, 1, 2)))
        tests = [(rng.choice(["data-k", "k", "width"]), rng.choice(["", "=", "~=", "|=", "^=", "$=", "*="]), rng.choice(VALUES[:-1]), rng.random() < 0.2) for _ in range(rng.choice((0, 0, 0, 1, 2)))]
        if not tag and name is None and not classes and not tests:
            tag = "*"
        joint = rng.choice([">", " "]) if i else ""
        text += {"": "", ">": rng.choice([">", " > ", "> "]), " ": rng.choice([" ", "\n "])}[joint] + tag + "".join(rng.sample([f"#{name}"] * (name is not None) + [f".{c}" for c in classes] + [written(*t) for t in tests], (name is not None) + len(classes) + len(tests)))
        parts.append((joint, (tag or "*", name, classes, tests)))
    return text, parts


documents, wants = [], []
for _ in range(1500):
    nodes = [{"tag": "svg", "id": None, "class": [], "parent": None, "more": {}}]
    rules = [some_selector() for _ in range(rng.randrange(1, 25))]
    sheet = "".join(f"{t}{{stroke-miterlimit:{i + 10};fill-opacity:{i / 1000}}}" for i, (t, _) in enumerate(rules))

    def make(parent: dict, depth: int) -> str:
        out = ""
        for _ in range(rng.randrange(1, 4) if depth < 6 else 0):
            n = {"tag": rng.choice(["g", "a", "rect"]), "id": rng.choice(["p", "q", "r", None, None]), "class": rng.choices("xyz", k=rng.choice((0, 1, 1, 2))), "parent": parent,
                 "more": {k: rng.choice(VALUES) for k in ("data-k", "k", "width") if rng.random() < 0.4}}
            nodes.append(n)
            inside = make(n, depth + 1) if len(nodes) < 60 else ""
            out += f"<{n['tag']}" + (f' id="{n["id"]}"' if n["id"] else "") + (f' class=" {rng.choice([" ", "  "]).join(n["class"])} "' if n["class"] else "") + "".join(f' {k}="{v}"' for k, v in n["more"].items()) + f">{inside}</{n['tag']}>"
        return out

    documents.append(css(sheet, make(nodes[0], 0)))
    wants.append((nodes, rules))
weight = lambda s: (sum(c[1] is not None for _, c in s), sum(len(c[2]) + len(c[3]) for _, c in s), sum(c[0] != "*" for _, c in s))
size, checked = 2 + len(FIELDS), 0
for text, (nodes, rules), (error, _, _, values, _) in zip(documents, wants, ask(0, [(d,) for d in documents])):
    assert error == "None"
    rows = [values[size * i:size * (i + 1)] for i in range(len(values) // size)]
    del rows[1]                                 # the style element
    assert len(rows) == len(nodes)
    opacity = 65536
    for node, row in zip(nodes, rows):
        won = max(((weight(s), i) for i, (_, s) in enumerate(rules) if matches(s, node)), default=None)
        node["miter"] = min(won[1] + 10, 64) << 16 if won else (node["parent"]["miter"] if node["parent"] else 4 << 16)
        assert row[2 + FIELDS.index("miter")] == node["miter"], (text, node["tag"], row[2 + FIELDS.index("miter")] >> 16, won)
        checked += 1


# --- What is drawn
class Node:
    def __init__(self, values: list[int]):
        self.kind, self.element, self.last = KINDS[values[0]], values[1], values[2]
        self.map = tuple(v / (WIDE if i < 4 else ONE) for i, v in enumerate(values[3:9]))
        self.view = values[9] / ONE, values[10] / ONE
        self.clip = tuple(v / ONE for v in values[12:16]) if values[11] else None
        self.context, self.plain = values[16], values[17]


def trees(documents: list[tuple]) -> list[tuple[str, int, list[Node]]]:
    out = []
    for error, features, count, values, _ in ask(1, documents):
        nodes = [Node(values[18 * i:18 * i + 18]) for i in range(len(values) // 18)]
        for i, n in enumerate(nodes):
            assert i < n.last <= len(nodes) and (error != "None" or n.kind == "Group" or n.last == i + 1)
        out.append((error, features, nodes))
    return out


def drawn(document: str, name: str = "") -> list[tuple]:
    """For each shape its element, and the map from its units to those of the view box"""
    [(error, _, nodes)] = trees([(document, name)])
    assert error == "None", error
    out, stack = [], []
    for i, n in enumerate(nodes):
        while stack and stack[-1][0] <= i:
            stack.pop()
        a, b, c, d, e, f = stack[-1][1] if stack else (1, 0, 0, 1, 0, 0)
        p, q, r, s, t, u = n.map
        m = a * p + c * q, b * p + d * q, a * r + c * s, b * r + d * s, a * t + c * u + e, b * t + d * u + f
        stack.append((n.last, m))
        if n.kind != "Group":
            out.append((n.element, tuple(round(v, 6) for v in m)))
    return out


at = lambda x, y, s=1.0: (s, 0, 0, s, x, y)
assert drawn(svg("<rect/><g><rect/></g>")) == [(1, at(0, 0)), (3, at(0, 0))]
assert drawn(svg('<rect id="a"/><use href="#a" x="5" y="6" transform="scale(2)"/>')) == [(1, at(0, 0)), (1, at(10, 12, 2))]
assert drawn(svg('<defs><rect id="a"/></defs><use xlink:href="#a"/>')) == [(2, at(0, 0))]
assert drawn(svg('<defs><rect id="a"/></defs><use xlink:href="#b"/><use/><use href=""/><use href="a"/><use href="x.svg#a"/>')) == []
assert drawn(svg('<use href="#a"/><symbol id="a" viewBox="0 0 10 10"><rect/></symbol>', 'width="100" height="100"')) == [(3, at(0, 0, 10))]
assert drawn(svg('<use href="#a" width="20" height="20" x="3"/><symbol id="a" viewBox="0 0 10 10"><rect/></symbol>')) == [(3, at(3, 0, 2))]
assert drawn(svg('<use href="#a" width="20" height="20" x="3"/><symbol id="a"><rect/></symbol><symbol><rect/></symbol>')) == [(3, at(3, 0))]
assert drawn(svg('<svg id="a" x="1" y="2" width="20" height="20" viewBox="0 0 10 10"><rect/></svg><use href="#a" x="100" width="40" height="40"/>')) == [(2, at(1, 2, 2)), (2, at(101, 2, 4))]
assert drawn(svg('<svg x="10%" y="50%" width="50%" height="50%"><rect/></svg>', 'viewBox="0 0 200 100"')) == [(2, at(20, 50))]
assert drawn(svg('<svg width="0" height="10"><rect/></svg><g transform="scale(0)"><rect/></g><svg viewBox="0 0 0 5"><rect/></svg>')) == []
assert drawn(svg('<g transform="translate(5) foo"><rect/></g><g style="transform:rotate(90deg);transform-origin:10px 0"><rect/></g>')) == [(2, at(0, 0)), (4, (0, 1, -1, 0, 10, -10))]
assert drawn(svg('<g transform="scale(2)" transform-origin="center"><rect/></g>', 'viewBox="0 0 100 50"')) == [(2, at(-50, -25, 2))]
assert drawn(svg('<g display="none"><rect/></g><rect display="none"/><rect visibility="hidden"/><rect id="a" display="none"/><use href="#a"/>')) == [(4, at(0, 0))]
assert drawn(svg('<switch><foreignObject/><rect requiredExtensions="x"/><rect systemLanguage="de"/><rect systemLanguage="fr, en-US"/><rect/></switch>')) == [(5, at(0, 0))]
assert drawn(svg('<switch><rect systemLanguage="ENG"/><g systemLanguage="EN"><rect/><rect/></g><rect/></switch><rect systemLanguage="de"/>')) == [(4, at(0, 0)), (5, at(0, 0))]
assert drawn(svg('<switch><title/><rect systemLanguage=""/></switch><title>a</title><desc/><metadata/><foo><rect/></foo><clipPath><rect/></clipPath><mask><rect/></mask><marker><rect/></marker>')) == []
# One element and what is in it, where it is
glyphs = svg('<rect/><g transform="translate(5)" fill="red"><rect/><defs><g id="g1" transform="scale(2)"><rect/><use href="#x"/></g></defs><g id="g2"><rect/></g></g><rect id="x"/>')
assert drawn(glyphs, "g1") == [(6, at(5, 0, 2)), (10, at(5, 0, 2))] and drawn(glyphs, "g2") == [(9, at(5, 0))] and drawn(glyphs, "x") == [(10, at(0, 0))]
[(error, features, nodes)] = trees([(glyphs, "g3")])
assert features == -1 and not nodes
# Views clip unless they are told not to
[(_, _, a), (_, _, b), (_, _, c)] = trees([(svg(f'<svg x="1" y="2" width="3" height="4" {more}><rect/></svg>'),) for more in ("", 'overflow="visible"', 'overflow="hidden" viewBox="0 0 1 1"')])
assert a[1].clip == c[1].clip == (1, 2, 4, 6) and b[1].clip is None and a[1].view == (300, 150) and a[2].view == (3, 4) and c[2].view == (1, 1)
[(_, _, a)] = trees([(svg('<rect id="r"/><g><use href="#r"/></g>'),)])
assert [n.context for n in a] == [-1, -1, -1, -1, 3, 3]
flags = {'<g filter="url(#f)"/>': "filter", "<foreignObject/>": "foreign", "<script/>": "script", "<rect><animate/></rect>": None, "<g><set/></g>": "animation", '<g style="mix-blend-mode:multiply"/>': None,
         '<g style="mix-blend-mode:normal;filter:none"/>': None, '<g style="--a:red"/>': "own", '<use href="a.svg#b"/>': "external", '<rect fill="url(a.svg#b)"/>': "external"}
for (text, want), (_, features, _) in zip(flags.items(), trees([(svg(t),) for t in flags])):
    assert features == (FEATURES[want] if want else 0), (text, features)

# --- Cycles, and documents that grow
for text in ('<g id="a"><use href="#a"/><rect/></g>', '<g id="a"><g><use href="#b"/></g><rect/></g><defs><g id="b"><use href="#a"/></g></defs>', '<use id="a" href="#a"/><rect/>',
             '<use id="a" href="#b"/><use id="b" href="#a"/><rect/>', '<svg id="a"><use href="#a"/></svg><rect/>'):
    assert len(drawn(svg(text))) == 1, text
[(error, _, nodes)] = trees([(svg('<rect/>').replace("<svg", '<svg id="a"').replace("<rect/>", '<use href="#a"/><rect/>'),)])
assert error == "None" and sum(n.kind == "Shape" for n in nodes) == 1
twice = svg("<defs><rect id='u0'/>" + "".join(f"<g id='u{i}'><use href='#u{i - 1}'/><use href='#u{i - 1}'/></g>" for i in range(1, 31)) + "</defs><use href='#u{}'/>")
nothing = twice.replace("<rect id='u0'/>", "<g id='u0' display='none'/>")
chain = lambda n: svg("<defs><rect id='u0'/>" + "".join(f"<use id='u{i}' href='#u{i - 1}'/>" for i in range(1, n + 1)) + f"</defs><use href='#u{n}'/>")
wide = svg("<defs><g id='a'>" + "<g display='none'/>" * 200000 + "</g></defs>" + "<use href='#a'/>" * 60000)
long = svg("<defs><g id='a' style='" + "fill:red;" * 100000 + "'/></defs>" + "".join(f"<use href='#a' fill='#{i:06x}'/>" for i in range(20000)))
for name, text, want in (("30 levels of two", twice.replace("{}", "30"), "BudgetExceeded"), ("30 levels of nothing", nothing.replace("{}", "30"), "BudgetExceeded"), ("10 levels of two", twice.replace("{}", "10"), "None"),
                         ("a chain of 31", chain(31), "None"), ("a chain of 32", chain(32), "BudgetExceeded"), ("what isn't shown", wide, "BudgetExceeded"), ("long styles", long, "BudgetExceeded")):
    start = time.process_time()
    [(error, _, count, _, _)] = ask(2, [(text,)])
    assert error == want and count <= 65536, (name, error, count)
# 4096 rules for 60,000 elements: with classes of their own that is little work, and with the same one too much
rules = "".join(f".c{i}{{fill:red}}" for i in range(4096))
many = "".join(f'<g class="c{i % 5000}"/>' for i in range(60000))
assert ask(2, [(css(rules, many),)])[0][0] == "None"
assert ask(2, [(css(rules + ".x{fill:red}", many),)])[0][0] == "BudgetExceeded"            # one rule too many
assert ask(2, [(css("g>g>g g.c{fill:red}" * 4096, '<g class="c"/>' * 60000),)])[0][0] == "BudgetExceeded"
assert ask(2, [(css(" ".join(["g"] * 100) + " rect{fill:red}", "<g>" * 120 + "<rect/>" * 1000 + "</g>" * 120),)])[0][0] == "None"
assert ask(2, [(css(" ".join(["g"] * 100) + " rect{fill:red}", "<g>" * 120 + "<rect/>" * 20000 + "</g>" * 120),)])[0][0] == "BudgetExceeded"

for level in "O0", "O2":
    program.run(level=level)
program.no_floats()
program.prove("proof_declarations", domains="interval")
print(f"WP-07 PASS: {len(TABLE)} computed values are as written by hand, {checked} elements of {len(documents)} documents match the rules that they should; references, conditions and views "
      "become the right tree, and what would grow without end is refused")
