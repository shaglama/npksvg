#!/usr/bin/env python3
"""WP-14 (AT-SVG-15, 16): groups inside of each other. Random drawings of a few shapes, in groups that are cut, faint, masked, set apart or put onto the rest by one of 11 blend modes, up to four deep, and in
pictures that are drawings themselves, next to what resvg makes of them. Wherever a group has to see what is behind it, or must not see it, the colour of a whole area is another one when it does otherwise."""

import base64
import random

import suite         # says where these are
import numpy as np
import resvg_py

from compiler import compiled
from coverage import pixels_of, smaller
from drawing import BLENDS, Canvas

COUNT, SIZE, FINE = 1200, 60, 4
# In resvg, whose colours aren't limited as CSS says when one of the three gets below 0, these are others: magenta as the "color" of a dark blue is 45, 0, 45 of 255 by the formulas there, and 169, 0, 169 in resvg
OTHERS = {"hue", "saturation", "color", "luminosity"}
MODES = [m for m in BLENDS[1:16] if m not in OTHERS]
HEAD = f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{SIZE}" height="{SIZE}">'


def drawing(seed: int, inner: bool = False) -> str:
    rng = random.Random(seed)
    ids = iter(range(10**6))

    def color() -> str:
        return "#" + "".join(rng.choice("05af") * 2 for _ in range(3))

    def shape() -> str:
        x, y, w, h = rng.randrange(-5, 45), rng.randrange(-5, 45), rng.randrange(10, 50), rng.randrange(10, 50)
        return rng.choice((f'<rect x="{x}" y="{y}" width="{w}" height="{h}"', f'<circle cx="{x + w // 2}" cy="{y + h // 2}" r="{w // 2}"', f'<path d="M{x} {y}l{w} {h // 3}l{-w // 2} {h}z"'))

    def painted() -> str:
        more = f' fill-opacity="{rng.choice((0.5, 0.8))}"' if rng.random() < 0.3 else ""
        return f'{shape()} fill="{color()}"{more}{style(0.35)}/>'

    def style(share: float) -> str:
        """What makes a group of an element. The clips and masks that it names come before the drawing"""
        out = ""
        if rng.random() < share:
            what = rng.choice(("clip", "clip", "clip", "blend", "blend", "blend", "opacity", "mask", "isolate"))
            both = [what] + (["blend"] if rng.random() < 0.4 else [])
            for w in dict.fromkeys(both):
                if w == "clip":
                    n = next(ids)
                    defs.append(f'<clipPath id="c{n}">{shape()}/></clipPath>')
                    out += f' clip-path="url(#c{n})"'
                elif w == "mask":
                    n = next(ids)
                    defs.append(f'<mask id="m{n}" maskUnits="userSpaceOnUse" x="0" y="0" width="{SIZE}" height="{SIZE}">{shape()} fill="{rng.choice(("white", "#888", "#f80"))}"/></mask>')
                    out += f' mask="url(#m{n})"'
                elif w == "opacity":
                    out += f' opacity="{rng.choice((0.4, 0.7))}"'
                elif w == "blend":
                    out += f' style="mix-blend-mode:{rng.choice(MODES)}"'
                else:
                    out += ' style="isolation:isolate"' if "blend" not in both else ""
        return out

    def group(depth: int) -> str:
        parts = []
        for _ in range(rng.randrange(1, 4)):
            r = rng.random()
            if depth < 4 and r < 0.5:
                parts.append(f"<g{style(0.8)}>{group(depth + 1)}</g>")
            elif depth < 3 and r < 0.57:
                inner = drawing(rng.randrange(10**9), True)
                parts.append(f'<image x="{rng.randrange(20)}" y="{rng.randrange(20)}" width="40" height="40" xlink:href="data:image/svg+xml;base64,{base64.b64encode(inner.encode()).decode()}"{style(0.2)}/>' if len(inner) < 3000 else painted())
            else:
                parts.append(painted())
        return "".join(parts)

    defs: list[str] = []
    body = group(0)
    if inner:           # resvg shows also what is outside of a picture
        body = f'<svg width="{SIZE}" height="{SIZE}">{body}</svg>'
    return f'{HEAD}<defs>{"".join(defs)}</defs>{body}</svg>'


def beside(seeds: range) -> list:
    texts = [drawing(s) for s in seeds]
    out = []
    for s, text, a in zip(seeds, texts, compiled([t.encode() for t in texts])):
        assert not isinstance(a, str), (s, a)
        theirs = smaller(pixels_of(bytes(resvg_py.svg_to_bytes(svg_string=text, zoom=FINE, skip_system_fonts=True, dpi=96.0))), FINE)
        mine = smaller(Canvas(a, FINE * SIZE, FINE * SIZE, lines=4, view=(FINE * SIZE, FINE * SIZE)).draw(), FINE)
        d = np.abs(mine - theirs).max(axis=2) * 255
        out.append((s, int((d > 12).sum()), float(d.mean()), text.count("mix-blend-mode"), max(a.layers, 0)))
    return out


if __name__ == "__main__":
    rows = [r for part in suite.spread(beside, [range(i, min(i + 20, COUNT)) for i in range(0, COUNT, 20)]) for r in part]
    # Edges of what is blended or cut are mixed in another order: a thin line, but never an area
    bad = [r for r in rows if r[1] > 0.02 * SIZE * SIZE]
    assert not bad, (len(bad), sorted(bad, key=lambda r: -r[1])[:12])
    print(f"WP-14 PASS: {len(rows)} drawings with {sum(r[3] for r in rows)} blend modes in groups up to {max(r[4] for r in rows)} deep look as resvg makes them")
