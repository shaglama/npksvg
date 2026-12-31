#!/usr/bin/env python3
"""WP-27 (AT-SVG-23): whole drawings next to those of resvg, pixel by pixel, in colour. The tests of resvg itself, icons of four sets, and the diagrams of tests/corpus. What differs on purpose is listed
with the reason, and has to differ. Text is left out: where it goes is checked by wp15_text.py, and its shapes come from the caller."""

from collections import Counter
from pathlib import Path
import re

import suite         # says where these are
import numpy as np
import resvg_py

from assets import asset as folder
from compiler import FEATURES, compiled
from coverage import pixels_of, smaller
from drawing import Canvas, drawn
from suite import ROOT, spread

FONTS = dict(font_family="Noto Sans", serif_family="Noto Serif", sans_serif_family="Noto Sans", cursive_family="Yellowtail", fantasy_family="Sedgwick Ave Display", monospace_family="Noto Mono")
NOT_COMPARED = FEATURES["filter"] | FEATURES["text"] | FEATURES["text path"]


def off(mine: np.ndarray, theirs: np.ndarray) -> tuple[float, float, int]:
    """The largest difference, the mean one, and how many pixels are off by more than 40 of 255"""
    d = np.abs(mine - theirs).max(axis=2) * 255
    return float(d.max()), float(d.mean()), int((d > 40).sum())


# --- The tests of resvg, but for filters and text
PAGE, INVALID, FOREVER = "what is around the drawing belongs to the page", "an invalid value is as if it weren't there, and resvg draws nothing", "SVG doesn't say what a reference to itself shows"
UNLIKE = {
    "structure/symbol/with-transform": "a symbol may have a transform since SVG 2",
    "structure/svg/no-size": "without a size and a view box, a drawing is 300 x 150 as in browsers", "structure/svg/background-color": PAGE, "structure/svg/background-color-with-viewbox": PAGE,
    "painting/fill/rgba-0-127-0-50percent": "CSS Color 4 allows it", "painting/stroke-width/negative": INVALID, "painting/display/none-on-tref": "a tref is no text since SVG 2",
    "painting/marker/on-ArcTo": "an arc is one segment, so that it has no markers inside", "painting/marker/target-with-subpaths-2": "the markers of a path are drawn in their order",
    "painting/marker/orient=auto-on-M-L-L-Z-Z-Z": "the direction at the second Z", "painting/marker/recursive-5": FOREVER, "painting/marker/recursive-via-mask": FOREVER, "painting/marker/recursive-via-pattern": FOREVER,
    "masking/mask/recursive-on-self": FOREVER, "masking/mask/recursive-on-child": FOREVER, "masking/mask/recursive-on-inherited-marker": FOREVER,
}
REFUSED = re.compile(r"ENTITY")         # entities are refused, whatever is in them
OWN = folder("resvg") / "tests"
files = [f for part in ("shapes", "structure", "painting", "masking", "paint-servers") for f in sorted((OWN / part).rglob("*.svg"))]


def beside(path: Path) -> tuple:
    name = str(path.relative_to(OWN))[:-4]
    [a] = compiled([path.read_bytes()], folder=path.parent)
    try:
        data = resvg_py.svg_to_bytes(svg_path=str(path), zoom=4, skip_system_fonts=True, dpi=96.0, languages=["en"], resources_dir=str(path.parent), font_dirs=[str(OWN.parent / "fonts")], shape_rendering="geometric_precision", **FONTS)
    except Exception as error:
        return name, f"resvg can't: {error}", ()
    if isinstance(a, str):
        return name, a, ()
    if a.features & NOT_COMPARED:
        return name, "not compared", ()
    theirs = smaller(pixels_of(bytes(data)), 4)
    return name, "drawn", off(drawn(a, theirs.shape[1], theirs.shape[0]), theirs)


rows = spread(beside, files)
wrong = {name: r for name, how, r in rows if how == "drawn" and r[2] + 10 * r[1] > 30}
print(*(f"{name}: {r}" for name, r in wrong.items() if name not in UNLIKE), sep="\n")
assert set(wrong) == set(UNLIKE), sorted(set(wrong) ^ set(UNLIKE))
refused = {name: how for name, how, _ in rows if how not in ("drawn", "not compared") and not how.startswith("resvg can't")}
assert all(REFUSED.search(name) and how == "ForbiddenXml" for name, how in refused.items()), refused
said = Counter(how.split(":")[0] for _, how, _ in rows)
print(f"resvg's own tests: {said['drawn'] - len(wrong)} of {said['drawn']} drawings are the same, {len(refused)} with entities are refused, {said['not compared']} have text or filters")

# --- Icons
icons = []
for name, inside in ("lucide", "package/icons"), ("tabler", "package/icons"), ("codicons", "package/src/icons"), ("mdi", "package/svg"):
    every = sorted((folder(name) / inside).rglob("*.svg"))
    icons += every[::max(1, len(every) // 250)][:250]


def compared(a, text: str, size: int) -> tuple[tuple, int]:
    """Both drawings, with their longer side `size` pixels long, and how many pixels there are"""
    zoom = 4 * size / max(a.size)
    theirs = pixels_of(bytes(resvg_py.svg_to_bytes(svg_string=text, zoom=zoom, skip_system_fonts=True, dpi=96.0)))
    mine = Canvas(a, theirs.shape[1], theirs.shape[0], lines=4, view=(a.size[0] * zoom, a.size[1] * zoom)).draw()
    return off(smaller(mine, 4), smaller(theirs, 4)), theirs.shape[0] * theirs.shape[1] // 16


def icon(job: tuple[int, Path]) -> tuple:
    i, path = job
    [a] = compiled([path.read_bytes()])
    assert not isinstance(a, str), (path, a)
    return compared(a, path.read_text(), 256 if i % 10 == 0 else 64)[0]


found = spread(icon, list(enumerate(icons)))
HOLES = {"calendar-day-first"}         # a dot whose line is wider than it: resvg leaves a hole in it
bad = {p.stem: r for p, r in zip(icons, found) if r[0] > 32 or r[1] > 2}
assert len(icons) == 1000 and set(bad) == HOLES, bad

# --- Diagrams
corpus = sorted((ROOT / "tests/corpus").glob("*.svg"))
without_text = lambda t: re.sub(r"<text\b[^>]*/>|<text\b.*?</text>|background-color: white;", "", t, flags=re.S)
ARGUMENT = r"((?:[^(),]|\([^()]*\))*)"
# What resvg would take for black: colours for a light and a dark page, and variables
plain = lambda t: re.sub(rf"light-dark\({ARGUMENT},{ARGUMENT}\)|var\(--[\w-]+,\s*{ARGUMENT}\)", lambda m: m[1] or m[3], t)


def diagram(path: Path) -> tuple:
    text = without_text(path.read_text())
    [a], [whole] = compiled([text], both=True), compiled([path.read_text()], text=True, both=True)
    assert not isinstance(a, str) and not isinstance(whole, str), (path, a, whole)
    result, pixels = compared(a, plain(text), 480)
    return path.stem, result, a.features, len(whole.nodes) - len(a.nodes), len(whole.words), pixels


# A filter that isn't there is none in browsers, and in resvg the element is gone. All of Mermaid's boxes have shadows, which are filters
GONE = {"mermaid-sequence"}
diagrams = spread(diagram, corpus)
for name, (most, mean, far), features, texts, words, pixels in diagrams:
    print(f"{name}: {mean:.2f} on average, {far} of {pixels} pixels off by more than 40; {texts} texts, {words} words")
    assert (mean <= 1.5 and far <= pixels / 1000) == (name not in GONE), (name, most, mean, far)
    assert not features & ~(FEATURES["filter"] | FEATURES["own"] | FEATURES["foreign"]), (name, features)
    # Labels that are HTML have no text in SVG
    assert (texts > 0) == ("<text" in (ROOT / f"tests/corpus/{name}.svg").read_text()), (name, texts)
assert len(diagrams) >= 25
print(f"WP-27 PASS: {said['drawn'] - len(wrong)} of {said['drawn']} tests of resvg look as there, and for the others there is a reason; so do {len(icons) - len(HOLES)} of {len(icons)} icons "
      f"(off by up to {max(r[0] for p, r in zip(icons, found) if p.stem not in HOLES):.0f} of 255 and {max(r[1] for r in found):.2f} on average) and {len(corpus) - len(GONE)} of {len(corpus)} diagrams")
