#!/usr/bin/env python3
"""Writes src/xml/names.npk: numbers for the names of elements, attributes, properties and colours, and tables that find them. Each table is made so that no two
of its names share a place, so that a name is found with one look and one comparison. `--check` compares instead of writing."""

from pathlib import Path
import sys

OUT = Path(__file__).resolve().parents[1] / "src/xml/names.npk"

ELEMENTS = """svg g defs symbol use a switch style path rect circle ellipse line polyline polygon text tspan textPath tref image linearGradient radialGradient stop
clipPath mask marker pattern filter foreignObject title desc metadata script animate animateColor animateMotion animateTransform set font view""".split()

# Properties come first. Each is also an attribute, but for the last ones.
PROPERTIES = """color display visibility opacity fill fill-opacity fill-rule stroke stroke-width stroke-linecap stroke-linejoin stroke-miterlimit stroke-dasharray
stroke-dashoffset stroke-opacity paint-order vector-effect clip-path clip-rule mask mask-type marker-start marker-mid marker-end stop-color stop-opacity overflow
font-family font-size font-weight font-style font-stretch font-variant text-anchor letter-spacing word-spacing baseline-shift dominant-baseline alignment-baseline
text-decoration direction writing-mode filter color-interpolation image-rendering
marker font mix-blend-mode isolation transform-box white-space""".split()
SHORTHANDS = "marker"       # the first one that is no attribute

ATTRIBUTES = """id class type href space lang transform transform-origin x y width height rx ry cx cy r x1 y1 x2 y2 fx fy fr d points pathLength viewBox preserveAspectRatio
refX refY markerWidth markerHeight markerUnits orient gradientUnits gradientTransform spreadMethod offset clipPathUnits maskUnits maskContentUnits
patternUnits patternContentUnits patternTransform dx dy rotate textLength lengthAdjust startOffset systemLanguage requiredExtensions""".split()
STYLE = "style"             # an attribute whose name is an element's too

COLOURS = """aliceblue f0f8ff antiquewhite faebd7 aqua 00ffff aquamarine 7fffd4 azure f0ffff beige f5f5dc bisque ffe4c4 black 000000 blanchedalmond ffebcd blue 0000ff
blueviolet 8a2be2 brown a52a2a burlywood deb887 cadetblue 5f9ea0 chartreuse 7fff00 chocolate d2691e coral ff7f50 cornflowerblue 6495ed cornsilk fff8dc crimson dc143c
cyan 00ffff darkblue 00008b darkcyan 008b8b darkgoldenrod b8860b darkgray a9a9a9 darkgreen 006400 darkgrey a9a9a9 darkkhaki bdb76b darkmagenta 8b008b
darkolivegreen 556b2f darkorange ff8c00 darkorchid 9932cc darkred 8b0000 darksalmon e9967a darkseagreen 8fbc8f darkslateblue 483d8b darkslategray 2f4f4f
darkslategrey 2f4f4f darkturquoise 00ced1 darkviolet 9400d3 deeppink ff1493 deepskyblue 00bfff dimgray 696969 dimgrey 696969 dodgerblue 1e90ff firebrick b22222
floralwhite fffaf0 forestgreen 228b22 fuchsia ff00ff gainsboro dcdcdc ghostwhite f8f8ff gold ffd700 goldenrod daa520 gray 808080 grey 808080 green 008000
greenyellow adff2f honeydew f0fff0 hotpink ff69b4 indianred cd5c5c indigo 4b0082 ivory fffff0 khaki f0e68c lavender e6e6fa lavenderblush fff0f5 lawngreen 7cfc00
lemonchiffon fffacd lightblue add8e6 lightcoral f08080 lightcyan e0ffff lightgoldenrodyellow fafad2 lightgray d3d3d3 lightgreen 90ee90 lightgrey d3d3d3
lightpink ffb6c1 lightsalmon ffa07a lightseagreen 20b2aa lightskyblue 87cefa lightslategray 778899 lightslategrey 778899 lightsteelblue b0c4de lightyellow ffffe0
lime 00ff00 limegreen 32cd32 linen faf0e6 magenta ff00ff maroon 800000 mediumaquamarine 66cdaa mediumblue 0000cd mediumorchid ba55d3 mediumpurple 9370db
mediumseagreen 3cb371 mediumslateblue 7b68ee mediumspringgreen 00fa9a mediumturquoise 48d1cc mediumvioletred c71585 midnightblue 191970 mintcream f5fffa
mistyrose ffe4e1 moccasin ffe4b5 navajowhite ffdead navy 000080 oldlace fdf5e6 olive 808000 olivedrab 6b8e23 orange ffa500 orangered ff4500 orchid da70d6
palegoldenrod eee8aa palegreen 98fb98 paleturquoise afeeee palevioletred db7093 papayawhip ffefd5 peachpuff ffdab9 peru cd853f pink ffc0cb plum dda0dd
powderblue b0e0e6 purple 800080 rebeccapurple 663399 red ff0000 rosybrown bc8f8f royalblue 4169e1 saddlebrown 8b4513 salmon fa8072 sandybrown f4a460 seagreen 2e8b57
seashell fff5ee sienna a0522d silver c0c0c0 skyblue 87ceeb slateblue 6a5acd slategray 708090 slategrey 708090 snow fffafa springgreen 00ff7f steelblue 4682b4
tan d2b48c teal 008080 thistle d8bfd8 tomato ff6347 turquoise 40e0d0 violet ee82ee wheat f5deb3 white ffffff whitesmoke f5f5f5 yellow ffff00 yellowgreen 9acd32""".split()


def digest(name: str) -> int:
    h = 0
    for c in name.encode():
        h = (h * 31 + c) & 0xFFFFFFFF
    return h


def places(names: list[str]) -> tuple[int, int, list[int]]:
    """A factor and a number of bits that give each name a place of its own, and the number of the name at each, from 1"""
    bits = len(names).bit_length() + 1
    factor = 1
    while True:
        factor = (factor * 1103515245 + 12345) & 0x3FFFFFFF      # the product has less than 63 bits
        spots = [((digest(n) * (factor | 1)) & 0xFFFFFFFF) >> (32 - bits) for n in names]
        if len(set(spots)) == len(names):
            table = [0] * (1 << bits)
            for i, spot in enumerate(spots):
                table[spot] = i + 1
            return factor | 1, bits, table
        if factor % 4096 == 1:
            bits += 1


def rows(kind: str, name: str, values: list[int]) -> str:
    suffix = {"uint8": "u8", "int16": "i16", "uint16": "u16", "uint32": "u32"}[kind]
    lines, line = [], ""
    for v in values:
        word = f"{v}{suffix}, "
        if len(line) + len(word) > 150:
            lines.append("    " + line.rstrip())
            line = ""
        line += word
    lines.append("    " + line.rstrip(", "))
    return f"fixed {kind}[{len(values)}]:{name} = [\n" + "\n".join(lines) + "];\n"


def table(prefix: str, names: list[str]) -> str:
    factor, bits, spots = places(names)
    text = "".join(names).encode()
    starts = [0]
    for name in names:
        starts.append(starts[-1] + len(name))
    return (f"fixed int64:{prefix}_FACTOR = {factor}i64;\nfixed int64:{prefix}_SHIFT = {32 - bits}i64;\n" + rows("uint8", f"{prefix}_PLACES", spots)
            + rows("uint16", f"{prefix}_STARTS", starts) + rows("uint8", f"{prefix}_TEXT", list(text)))


def constant(name: str) -> str:
    """fill-opacity is FILL_OPACITY, and viewBox is VIEW_BOX"""
    out = ""
    for i, c in enumerate(name):
        out += "_" if c == "-" else ("_" + c if c.isupper() and i and not name[i - 1].isupper() else c.upper())
    return out


def main() -> None:
    attributes = [*PROPERTIES, *ATTRIBUTES, STYLE]
    colours, values = COLOURS[::2], [int(v, 16) for v in COLOURS[1::2]]
    assert len(colours) == 148 and max(map(len, colours)) < 32 and len(attributes) < 256
    text = "mod:names;\n\n// Made by tools/gen_names.py. The names that mean something in SVG: a number for each, and 0 for all others.\n\n"
    for prefix, names in ("TAG", ELEMENTS), ("ATTR", attributes):
        text += "".join(f"pub fixed int64:{prefix}_{constant(n)} = {i + 1}i64;\n" for i, n in enumerate(names)) + "\n"
    text += (f"// Attributes up to here are properties too, and properties up to the next number\npub fixed int64:LAST_PRESENTATION = {PROPERTIES.index(SHORTHANDS)}i64;\n"
             f"pub fixed int64:LAST_PROPERTY = {len(PROPERTIES)}i64;\n\n")
    text += table("TAGS", ELEMENTS) + "\n" + table("ATTRS", attributes) + "\n" + table("COLOURS", colours) + "\n" + rows("uint32", "COLOUR_VALUES", values)
    text += """
func:lower = uint8(uint8:c) pure never fails { pass (is ((c >= 65u8) && (c <= 90u8)) : c + 32u8 : c); };

// The hash of b[from...to], with small letters for large ones when `fold` is true.
func:digest = int64(fixed uint8[]:b, int64:from, int64:to, bool:fold) never fails {
    int64:h = 0i64;
    int64:i = from;
    while (i < to) decreases (to - i) {
        h = ((h * 31i64) + ((is (fold) : raw lower(b[i]) : b[i]) => int64)) & 4294967295i64;
        i = i + 1i64;
    }
    pass h;
};

func:spells = bool(fixed uint8[]:b, int64:from, int64:to, bool:fold, fixed uint8[]:text, int64:start) never fails {
    if ((start < 0i64) || (to - from > text.len - start)) { pass false; }
    int64:i = from;
    while (i < to) decreases (to - i) {
        if ((is (fold) : raw lower(b[i]) : b[i]) != text[start + (i - from)]) { pass false; }
        i = i + 1i64;
    }
    pass true;
};

func:in_reach = bool(fixed uint8[]:b, int64:from, int64:to) pure never fails { pass ((from >= 0i64) && (from < to) && (to <= b.len) && (to - from <= 32i64)); };

"""
    for name, prefix, what in (("tag_named", "TAGS", "TAG_*, the element"), ("attribute_named", "ATTRS", "ATTR_*, the attribute or property"), ("colour_index", "COLOURS", "")):
        head = f"// {what} whose name is b[from...to].\npub func" if what else "func"
        fold, more = ("fold", ", bool:fold") if prefix == "ATTRS" else (("true", "") if prefix == "COLOURS" else ("false", ""))
        text += f"""{head}:{name} = int64(fixed uint8[]:b, int64:from, int64:to{more}) never fails {{
    if (!(raw in_reach(b, from, to))) {{ pass 0i64; }}
    int64:n = {prefix}_PLACES[(((raw digest(b, from, to, {fold})) * {prefix}_FACTOR) & 4294967295i64) >> {prefix}_SHIFT] => int64;
    if ((n == 0i64) || (n >= {prefix}_STARTS.len)) {{ pass 0i64; }}
    int64:start = {prefix}_STARTS[n - 1i64] => int64;
    if ((({prefix}_STARTS[n] => int64) - start) != to - from) {{ pass 0i64; }}
    pass (is (raw spells(b, from, to, {fold}, {prefix}_TEXT[0i64...{prefix}_TEXT.len], start)) : n : 0i64);
}};

"""
    text += """// 0xRRGGBB of a colour's name, in letters of any size, or -1.
pub func:colour_named = int64(fixed uint8[]:b, int64:from, int64:to) never fails {
    int64:n = raw colour_index(b, from, to);
    pass (is (n == 0i64) : -1i64 : COLOUR_VALUES[n - 1i64] => int64);
};
"""
    text = text.replace("ATTR_*, the attribute or property whose name is b[from...to].", "ATTR_*, the attribute or property whose name is b[from...to], in letters of any size when `fold` is true.")
    if sys.argv[1:] == ["--check"]:
        assert OUT.read_text() == text, f"{OUT.name} is not what tools/gen_names.py writes"
    else:
        OUT.write_text(text)
        print(f"{len(ELEMENTS)} elements, {len(attributes)} attributes and properties, {len(colours)} colours")


if __name__ == "__main__":
    main()
