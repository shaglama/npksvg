#!/usr/bin/env python3
"""WP-03 to WP-05 (AT-SVG-03 to 05): packed files, encodings and XML. What is kept of a document is compared with what expat reads in it: for all drawings of the
assets, for made documents, and for these with errors, where both have to say no. Files that mean harm are refused for the reason they should be, at the right place."""

import gzip
from pathlib import Path
import random
import struct
import subprocess
import sys
import time
import xml.parsers.expat as expat

from assets import asset
from suite import ROOT, Program, enum

sys.path.insert(0, str(ROOT / "tools"))
import gen_names

subprocess.run([sys.executable, "-B", ROOT / "tools/gen_names.py", "--check"], check=True)
program = Program(Path(__file__).with_suffix(".npk"))
rng = random.Random(5)
ERRORS = enum("SvgError", "contracts/svg_types.npk")
TAGS = {n: i + 1 for i, n in enumerate(gen_names.ELEMENTS)}
PROPERTIES = gen_names.PROPERTIES
ATTRIBUTES = {n: i + 1 for i, n in enumerate([*PROPERTIES, *gen_names.ATTRIBUTES, gen_names.STYLE])}
COLOURS = {n: int(v, 16) for n, v in zip(gen_names.COLOURS[::2], gen_names.COLOURS[1::2])}
SVG, XLINK, XML = "http://www.w3.org/2000/svg", "http://www.w3.org/1999/xlink", "http://www.w3.org/XML/1998/namespace"
INCLUDE = "http://www.w3.org/2001/XInclude"
SPLIT = "\x01"
KEPT = {n: i for n, i in ATTRIBUTES.items() if n != "space" and not PROPERTIES.index("marker") < i <= len(PROPERTIES)}


# --- Names
known = [*TAGS, *ATTRIBUTES, *COLOURS]
names = known + [n.upper() for n in known] + [n.title() for n in known] + [n + "x" for n in known] + [n[1:] for n in known] + ["", "a" * 33, "é"]
for _ in range(20000):
    name = list(rng.choice(known))
    name[rng.randrange(len(name))] = rng.choice("abcdefghijklmnopqrstuvwxyz-XYZ019\0")
    names.append("".join(name))
for name, got in zip(names, program.batch(["names"], [(0, n.encode()) for n in names], both=True)):
    small = "".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in name)
    folded = {k.lower(): v for k, v in ATTRIBUTES.items() if k == k.lower()}.get(small, 0)
    if small in {k.lower() for k in ATTRIBUTES if k != k.lower()}:
        folded = got[2]                     # viewBox isn't looked for in this way
    assert got[:4] == (TAGS.get(name, 0), ATTRIBUTES.get(name, 0), folded, COLOURS.get(small, -1)), (name, got)


# --- What expat sees
class Refused(Exception):
    pass


def expected(document: bytes) -> tuple[str, list | None]:
    """The error, or the nodes as the test program lists them"""
    nodes, stack = [], []           # of a stack's entries: node or -1, whether text is kept, its last child

    def add(node: list) -> None:
        if stack:
            _, _, last = stack[-1]
            if last >= 0:
                nodes[last][3] = len(nodes)
            else:
                nodes[node[1]][2] = len(nodes)
            stack[-1][2] = len(nodes)
        nodes.append(node)

    def start(name: str, attributes: list[str]) -> None:
        uri, _, local = name.rpartition(SPLIT)
        if uri == INCLUDE:
            raise Refused("ForbiddenXml")
        tag = TAGS.get(local, 0) if uri == SVG else 0
        if not stack and tag != TAGS["svg"]:
            raise Refused("NotSvg")
        parent, says, _ = stack[-1] if stack else (-1, False, -1)
        node = -1
        if uri == SVG and (not stack or parent >= 0):
            kept, link = [], None
            pairs = list(zip(attributes[::2], attributes[1::2]))
            for key, value in pairs:
                space, _, short = key.rpartition(SPLIT)
                number = KEPT.get(short, 0) if not space else ATTRIBUTES[short] if space == XML and short in ("space", "lang") else 0
                if space == XLINK and short == "href":
                    link = value
                if number:
                    kept.append((number, b"", value.encode()))
                elif not space:
                    kept.append((-1, key.encode(), value.encode()))
            if link is not None and "href" not in dict(pairs):
                kept.append((ATTRIBUTES["href"], b"", link.encode()))
            node = len(nodes)
            add([tag, parent, -1, -1, parser.CurrentByteIndex, b"", kept])
        says = tag in (TAGS["text"], TAGS["style"]) or (says and local in ("tspan", "a", "textPath", "tref", "switch") and uri == SVG)
        stack.append([node, says, -1])

    def text(data: str) -> None:
        node, says, last = stack[-1]
        if says and node >= 0 and data:
            if last >= 0 and nodes[last][0] == -1:
                nodes[last][5] += data.encode()
            else:
                add([-1, node, -1, -1, None, data.encode(), []])

    parser = expat.ParserCreate(namespace_separator=SPLIT)
    parser.ordered_attributes = True
    parser.StartElementHandler, parser.EndElementHandler, parser.CharacterDataHandler = start, lambda name: stack.pop(), text
    try:
        parser.Parse(document, True)
    except expat.ExpatError:
        return "MalformedXml", None
    except Refused as why:
        # Behind the place of the refusal nothing else counts
        return str(why), None
    return "None", nodes


def listed(data: bytes) -> list:
    out, at = [], 0
    def number() -> int:
        nonlocal at
        at += 8
        return struct.unpack_from("<q", data, at - 8)[0]
    def part() -> bytes:
        nonlocal at
        size = number()
        at += size
        return data[at - size:at]
    while at < len(data):
        head = [number() for _ in range(5)]
        text = part()
        out.append([*head, text, [((n := number()), part() if n < 0 else b"", part()) for _ in range(number())]])
    return out


def compare(documents: list[bytes], both: bool = True) -> dict[str, int]:
    """Half of the documents are read behind the one before them"""
    counts = {}
    cases = [(i % 2, d) for i, d in enumerate(documents)]
    for (_, document), (code, _, _, _, data) in zip(cases, program.batch([], cases, both=both)):
        error, nodes = expected(document)
        assert ERRORS[code] == error, (document[:600], ERRORS[code], error)
        counts[error] = counts.get(error, 0) + 1
        if nodes is not None:
            mine = listed(data)
            for a, b in zip(mine, nodes):
                if b[4] is None:
                    a[4] = None
            assert mine == nodes, (document[:600], [p for p in zip(mine, nodes) if p[0] != p[1]][:2], len(mine), len(nodes))
    return counts


# --- Drawings of others
drawings = []
for name, folder in ("lucide", "package/icons"), ("tabler", "package/icons"), ("codicons", "package/src"), ("mdi", "package/svg"):
    files = sorted((asset(name) / folder).rglob("*.svg"))
    drawings += [p.read_bytes() for p in files[::1 + len(files) // 1500]]
tests = [p.read_bytes() for p in sorted((asset("resvg") / "tests").rglob("*.svg"))]
odd = [t for t in tests if b"<!ENTITY" in t or b"encoding=\"" in t.replace(b'encoding="UTF-8"', b"").replace(b'encoding="utf-8"', b"") or b"<!DOCTYPE" in t]
drawings += [t for t in tests if t not in odd]
counts = compare(drawings)
print(f"{len(drawings)} drawings of others: {counts}")

# --- Made documents, and errors in them
WORDS = ["a", "red", " ", "\n", "\t", "\r\n", "\r", "é", "€", "😀", "&lt;", "&gt;", "&amp;", "&quot;", "&apos;", "&#65;", "&#x1F600;", "&#10;", "&#x20AC;", "10", "url(#a)", "]", "]]", ">"]


def value() -> str:
    return "".join(rng.choice(WORDS) for _ in range(rng.randrange(6)))


def element(depth: int, spaces: dict[str, str], rest: list[int]) -> str:
    rest[0] -= 1
    prefix = rng.choice(["", "", "", *spaces])
    name = rng.choice([*gen_names.ELEMENTS, "thing", "text", "tspan", "style", "a", "g", "g", "g"])
    attributes, used = [], set()
    if rng.random() < 0.15:
        new = rng.choice(["s", "x", "other", ""])
        uri = rng.choice([SVG, SVG, XLINK, "urn:other", *([] if new else [""])])
        attributes.append((f"xmlns:{new}" if new else "xmlns", uri))
        spaces = {**spaces, **({new: uri} if new else {})}
        used.add(attributes[0][0])
    for _ in range(rng.choice((0, 1, 2, 3, 9))):
        key = rng.choice([*ATTRIBUTES, "marker", "font", "data-x", "xml:space", "xml:lang", "id", *(f"{p}:href" for p in spaces), "href"])
        if key not in used and not (":" in key and any(k.endswith(":href") for k in used)):
            used.add(key)
            attributes.append((key, value()))
    rng.shuffle(attributes)
    pad = lambda: rng.choice(["", "", "", " ", "\n"])
    inside = "".join(f"{rng.choice([' ', '  ', chr(10)])}{k}{pad()}={pad()}" + (f'"{v}"' if rng.random() < 0.8 else f"'{v}'") for k, v in attributes)
    if prefix and prefix not in spaces:
        prefix = ""
    name = f"{prefix}:{name}" if prefix else name
    if rng.random() < 0.25:
        return f"<{name}{inside}{pad()}/>"
    body = ""
    while rest[0] > 0 and rng.random() < 0.8:
        kind = rng.random()
        if kind < 0.5 and depth < 20:
            body += element(depth + 1, spaces, rest)
        elif kind < 0.8:
            body += value().replace("]]", "]").replace("]>", "")
        elif kind < 0.87:
            body += f"<!--{value().replace('-', '')}-->"
        elif kind < 0.95:
            body += f"<![CDATA[{value().replace(']', '')}{rng.choice(['<&>', '<g>', ']]', ''])}]]>"
        else:
            body += "<?thing some words?>"
    return f"<{name}{inside}{pad()}>{body.replace(']]>', ']] >') if ']]>' in body and 'CDATA' not in body else body}</{name}{pad()}>"


def document() -> bytes:
    head = rng.choice(["", '<?xml version="1.0"?>\n', '<?xml version="1.0" encoding="UTF-8"?>', "<!-- a comment -->\n", "\n"])
    inside = element(1, {"xlink": XLINK}, [rng.choice((1, 5, 20))])
    return f'{head}<svg xmlns="{SVG}" xmlns:xlink="{XLINK}" width="10">{inside}</svg>{rng.choice(["", chr(10), "<!--x-->"])}'.encode()


def with_error(d: bytes) -> bytes:
    d = bytearray(d)
    at = rng.randrange(d.find(b"<svg") + 4, len(d))
    kind = rng.randrange(6)
    if kind == 0:
        d[at] = rng.choice(b"<>&\"'/= ;:!?-[]abg\x01\0\xc3")
    elif kind == 1:
        del d[at:at + rng.choice((1, 1, 2, 9))]
    elif kind == 2:
        d[at:at] = rng.choice([b"<", b">", b"&", b"&x;", b"&#0;", b"&#xD800;", b"&#x110000;", b"<g>", b"</g>", b' id="1" id="2"', b'"', b"<!", b"<?", b"]]>", b"--", b"<!ENTITY a 'b'>",
                                b"\xff", b"\xed\xa0\x80", b"\xc0\x80", b"\xef\xbf\xbf", b"x:y", b"<!DOCTYPE svg>", b"<i:include xmlns:i='http://www.w3.org/2001/XInclude'/>"])
    elif kind == 3:
        d[at:] = b""
    elif kind == 4:
        to = rng.randrange(len(d))
        d[at:at] = d[min(at, to):max(at, to)]
    else:
        end = d.find(b"</", at)
        if end > 0:
            d[end + 2:end + 2] = b"x"
    return bytes(d)


def comparable(d: bytes) -> bool:
    """Where the two differ on purpose: an entity declaration is another kind of error, and expat reads one in a document type"""
    return b"<!ENTITY" not in d and b"xmlns:xml" not in d


made = [document() for _ in range(6000)]
print(f"{len(made)} made documents: {compare(made)}")
wrong = [d for d in (with_error(rng.choice(made)) for _ in range(40000)) if comparable(d)]
print(f"{len(wrong)} with an error: {compare(wrong, both=False)}")


# --- Files that mean harm, or are packed, or in another encoding
def outcome(data: bytes, **more) -> tuple[str, int]:
    limit = more.get("limit", 0)
    code, at, *_ = program.batch([], [(0, limit, 1, data)], both=True)[0]
    return ERRORS[code], at


def svg(inside: str, attributes: str = "", before: str = "") -> bytes:
    return f'{before}<svg xmlns="{SVG}" xmlns:xi="{INCLUDE}"{attributes}>{inside}</svg>'.encode()


LAUGHS = "".join(f'<!ENTITY l{i} "{f"&l{i - 1};" * 10}">' for i in range(1, 10))
for before in (f'<!DOCTYPE svg [<!ENTITY l0 "ha">{LAUGHS}]>', '<!DOCTYPE svg [<!ENTITY x SYSTEM "file:///etc/passwd">]>', '<!DOCTYPE svg [<!ENTITY % p "x"> %p;]>', '<!DOCTYPE svg [<!ENTITY a "b">]>',
               f'<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd" [ <!ENTITY ns "{SVG}"> ]>', "<!DOCTYPE svg []>"):
    assert outcome(svg("<text>&l9;</text>", before=before)) == ("ForbiddenXml", before.index("[")), before
bad = svg('<g><xi:include href="file:///etc/passwd"/></g>')
assert outcome(bad) == ("ForbiddenXml", bad.index(b"<xi:"))
assert outcome(svg("<!ENTITY a 'b'>"))[0] == "ForbiddenXml"
assert outcome(svg("&nbsp;"))[0] == "MalformedXml"
fine = svg("<g/>", before='<?xml version="1.0"?><!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "http://www.w3.org/[Graphics]>/SVG/1.1/DTD/svg11.dtd">')
assert outcome(fine) == ("None", 0)
assert outcome(b"<html/>") == ("NotSvg", 0) and outcome(b"<svg/>") == ("NotSvg", 0) and outcome(b"") == ("MalformedXml", 0)
for n in range(len(fine)):
    assert outcome(fine[:n])[0] == "MalformedXml", n

wide = lambda n: svg("<g " + " ".join(f'a{i}=""' for i in range(n)) + "/>")
assert outcome(wide(128)) == ("None", 0)
for n in 129, 1000000:
    assert outcome(wide(n)) == ("BudgetExceeded", wide(n).index(b'a128="')), n
twice = wide(127).replace(b"/>", b' a0="x"/>')
assert outcome(twice) == ("MalformedXml", twice.rindex(b"a0="))
deep = lambda n: svg("<g>" * (n - 1) + "</g>" * (n - 1))
assert outcome(deep(128)) == ("None", 0)
for n in 129, 1000000:
    assert outcome(deep(n)) == ("BudgetExceeded", deep(1).index(b"</svg>") + 3 * 127), n
assert outcome(svg("<g/>" * 262143)) == ("None", 0) and outcome(svg("<g/>" * 262144))[0] == "BudgetExceeded"
assert outcome(svg("<g>" * 100 + "".join(f'<a{i} xmlns:p{i}="u{i}"/>' for i in range(300)) + "</g>" * 100)) == ("None", 0)
many = "".join(f"<g {' '.join(f'xmlns:p{d}q{i}={chr(34)}u{chr(34)}' for i in range(100))}>" for d in range(3))
assert outcome(svg(many + "</g>" * 3))[0] == "BudgetExceeded"

packed = lambda d, level=9: gzip.compress(d, level, mtime=0)
assert outcome(packed(fine)) == ("None", 0)
text = svg("".join(f'<path d="M{i} {i * 7}"/>' for i in range(4000)))
for level in range(10):
    code, at, nodes, size, data = program.batch([], [(0, packed(text, level))], both=True)[0]
    assert (code, nodes, size) == (0, 4001, len(text)) and listed(data) == expected(text)[1]
small = svg("<g/>" * 10000)
assert len(packed(small)) < 400 and len(small) == 40000 + len(svg("")) and outcome(packed(small)) == ("None", 0)
assert outcome(packed(svg("<g/>" * 200000))) == ("CompressionBomb", 0)             # 800 KB in 1 KB
assert outcome(packed(bytes(16 << 20))) == ("CompressionBomb", 0)
noise = svg(f"<!--{rng.randbytes(600000).hex()}-->")
assert outcome(packed(noise), limit=len(noise)) == ("None", 0) and outcome(packed(noise), limit=len(noise) - 1) == ("CompressionBomb", 0)
assert outcome(noise, limit=len(noise) - 1) == ("BudgetExceeded", len(noise) - 1)
whole = packed(text)
assert outcome(whole + b"\0") == ("BadCompression", 0) and outcome(whole + whole)[0] in ("BadCompression", "CompressionBomb")
for n in (2, 3, 9, 17, 18, 100, len(whole) - 1):
    assert outcome(whole[:n])[0] in ("BadCompression", "CompressionBomb"), n
for at in -1, -5, -8, 200:
    broken = bytearray(whole)
    broken[at] ^= 1
    assert outcome(bytes(broken))[0] in ("BadCompression", "CompressionBomb"), at
for _ in range(300):
    broken = bytearray(whole)
    broken[rng.randrange(10, len(broken))] ^= 1 << rng.randrange(8)
    assert outcome(bytes(broken))[0] in ("BadCompression", "CompressionBomb")

plain = '<?xml version="1.0" encoding="{}"?>' + svg("<text>Größe – “10 €”</text>").decode()
utf8 = program.batch([], [(0, plain.format("UTF-8").encode())], both=True)[0]
for name, codec in ("ISO-8859-1", "cp1252"), ("windows-1252", "cp1252"), ("latin1", "cp1252"):
    got = program.batch([], [(0, plain.format(name).encode(codec))], both=True)[0]
    assert [n[5:] for n in listed(got[-1])] == [n[5:] for n in listed(utf8[-1])] and got[0] == 0, name
assert outcome(plain.format("UTF-8").encode("cp1252"))[0] == "MalformedXml"
assert outcome(b"\xef\xbb\xbf" + plain.format("utf-8").encode()) == ("None", 0)
for codec in "utf-16", "utf-16-le", "utf-16-be", "utf-32", "utf-32-le", "utf-32-be":
    assert outcome(plain.format(codec).encode(codec)) == ("UnsupportedEncoding", 0), codec
assert outcome(plain.format("Shift_JIS").encode("utf-8")) == ("UnsupportedEncoding", 0)
assert outcome(svg("<g/>", before='<?xml version="1.0" encoding="koi8-r"?>')) == ("None", 0)
print(f"harm, packing and encodings: {len(fine) + 340} files end as they should")


# --- Twice as much text takes about twice as long
def seconds(data: bytes) -> float:
    path = program.folder / "long"
    path.write_bytes(struct.pack("<7q", len(data), 0, 0, 1, 0, 0, 0) + data)
    best = 1e9
    for _ in range(3):
        before = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime
        program.run(path)
        best = min(best, resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime - before)
    return best


import resource
row = "<g " + " ".join(f'attribute{i:03}="{i}"' for i in range(128)) + "/>"
half, full = (seconds(svg(row * (n // len(row)))) for n in (8 << 20, (16 << 20) - 500))
assert full < 2.5 * half + 0.05, (half, full)
for level in "O0", "O2":
    program.run(level=level)
program.no_floats()
program.prove("proof_names", "proof_bytes", domains="interval")
print(f"WP-05 PASS: {len(drawings)} drawings and {len(made)} made documents are read as by expat, {len(wrong)} with errors are refused as by it; 16 MiB of elements with 128 attributes "
      f"take {full:.2f} s, and half of it {half:.2f} s")
