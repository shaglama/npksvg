#!/usr/bin/env python3
"""WP-17, WP-23 (AT-SVG-20): packs. An asset comes back from a pack as it went in, whatever the order was; a damaged pack is noticed, and one that somebody made up is refused or can be read, emitted and
searched without harm. NIKOS proves that reading, checking and searching touch no other memory, whatever the words are. npksvgc writes the same packs from files, and the module that it writes compiles."""

from collections import Counter
import os
from pathlib import Path
import random
import shutil
import struct
import subprocess

from assets import asset as folder
from compiler import ERRORS, all_emitted, compiled, program, svg
from drawing import SECTIONS, SIZES, Asset
from suite import ROOT, SCRIPTS, Program, spread

rng = random.Random(17)
PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAoAAAAKCAIAAAACUFjqAAAAEklEQVR4nGP4z8CABzGMSjNgCRYAt8pjnQuW9k0AAAAASUVORK5CYII="
VARIED = [svg(f"""<linearGradient id="g"><stop stop-color="var(--a, red)"/><stop offset="0.5" stop-color="currentColor"/><stop offset="1" stop-color="var(--b{i}, var(--a, blue))"/></linearGradient>
<radialGradient id="h" fx="0.3" fr="0.1" spreadMethod="reflect"><stop/><stop offset="0.7" stop-color="lime" stop-opacity="0.4"/></radialGradient>
<clipPath id="c"><circle cx="50" cy="50" r="{20 + i}"/></clipPath><mask id="m"><rect width="70" height="70" fill="url(#h)"/></mask>
<rect id="r{i}" width="40" height="40" fill="url(#g)"/><g clip-path="url(#c)" opacity="0.5" style="mix-blend-mode:multiply"><path id="p" d="M10 10C90 0 90 90 {i} 60Q40 0 10 10Z" fill="url(#h)" fill-rule="evenodd"/><rect id="s" x="30" y="30" width="60"
height="60" fill="var(--c)"/></g><g mask="url(#m)"><path id="t" d="M0 80H100M5 5L60 80" stroke="var(--d{i % 3}, green)" stroke-width="3" vector-effect="non-scaling-stroke" stroke-dasharray="5 2" stroke-linejoin="round"/>
<image id="i" x="60" y="60" width="30" height="{20 + i}" transform="rotate({i})" xlink:href="{PNG}"/><circle id="ü" cx="{i}" cy="20" r="9"/></g><svg x="70" y="5" width="20" height="10"><circle r="{9 + i}"/></svg>""") for i in range(12)]


def packed(items: list[tuple[str, bytes]], both: bool = False) -> tuple[str, bytes]:
    data = b"".join(struct.pack("<2q", len(name.encode()), len(asset)) + name.encode() + asset for name, asset in items)
    [(code, words, _, _, out)] = program.batch([], [(3, data)], both=both)
    assert len(out) == 4 * words
    return ERRORS[code], out


def opened(packs: list[bytes], check: bool = True, find: str = "", both: bool = False) -> list:
    """(names and assets, names of variables, the place of `find`) of each pack, or None"""
    out = []
    for good, count, names, place, data in program.batch([], [(4, check, len(find.encode()), find.encode() + p) for p in packs], both=both):
        entries, variables, at = [], [], 0
        for i in range(count + names):
            [size] = struct.unpack_from("<q", data, at)
            name = data[at + 8:at + 8 + size]
            at += 8 + size
            if i < count:
                [words] = struct.unpack_from("<q", data, at)
                entries.append((name, data[at + 8:at + 8 + 4 * max(words, 0)] if words >= 0 else None))
                at += 8 + 4 * max(words, 0)
            else:
                variables.append(name.decode(errors="replace"))
        assert at == len(data)
        out.append((entries, variables, place) if good else None)
    return out


# --- There and back
icons = sorted((folder("lucide") / "package/icons").glob("*.svg"))[::11][:120]
names = [f"varied {i}" for i in range(len(VARIED))] + [f.stem for f in icons] + ["ä", "", "zz" * 100]
assets = compiled(VARIED + [f.read_bytes() for f in icons] + VARIED[:3], ids=True)
assert not any(isinstance(a, str) for a in assets) and all(len(getattr(assets[0], s.lower())) for s in SECTIONS)
items = [(n, a.data) for n, a in zip(names, assets)]
error, pack = packed(items, both=True)
assert error == "None"
for _ in range(5):
    rng.shuffle(items)
    assert packed(items) == ("None", pack)
[(entries, variables, place)] = opened([pack], find="varied 3", both=True)
assert [n for n, _ in entries] == sorted(n.encode() for n in names) and entries[place][0] == b"varied 3"
assert sorted(variables) == sorted({n for a in assets for n in a.names}) and len(variables) == 1 + 12 + 1 + 3
for name, place in (("varied 11", None), ("varied", -1), ("", 0), ("zz" * 100, None), ("zz" * 99, -1), ("ä", len(names) - 1), ("~", -1)):
    want = place if place is not None else sorted(n.encode() for n in names).index(name.encode())
    assert opened([pack], find=name)[0][2] == want, name


def with_names(asset: bytes, names: list[str]) -> tuple:
    """What there is to an asset, with variables by name"""
    a = Asset(asset)
    slots = [(k, c, names[n] if k == 2 else n, f) for k, c, n, f in a.slots.tolist()]
    return slots, [getattr(a, s.lower()).tolist() if s in SIZES else bytes(getattr(a, s.lower())) for s in SECTIONS if s not in ("Slots", "Names")]


found = {n.decode(): a for n, a in entries}
back = [Asset(found[n]) for n in names]
for n, a, b in zip(names, assets, back):
    b.data = found[n]
    assert with_names(a.data, a.names) == with_names(b.data, variables), n
    assert a.names or a.data == b.data, n
# The same records, but for the key and the colours of variables, which come from the table of the pack
bare = [i for i, a in enumerate(assets) if not a.names]
assert all_emitted([(assets[i], 48, 48) + (120, 0, 0, 0, 1000) for i in bare]) == all_emitted([(back[i], 48, 48) + (120, 0, 0, 0, 1000) for i in bare])
assert packed([]) [0] == "None" and opened([packed([])[1]]) == [([], [], -1)]
assert packed([("a", assets[0].data), ("a", assets[1].data)]) == ("None", b"")
many = compiled([svg("".join(f'<rect width="5" height="5" fill="var(--v{i})"/>' for i in range(n, n + 40))) for n in (0, 20, 40)])
assert packed([(str(i), a.data) for i, a in enumerate(many[:2])])[0] == "None" and packed([(str(i), a.data) for i, a in enumerate(many)])[0] == "BudgetExceeded"
assert packed([("a", assets[0].data[:-4])])[0] == "BadAsset" and packed([("a", b"")])[0] == "BadAsset"

# --- Damage
whole, names = len(names), names[:20]
error, pack = packed([(n, a.data) for n, a in zip(names, assets)])
bad = []
for _ in range(1200):
    at = rng.randrange(8 * len(pack)) if rng.random() < 0.9 else rng.randrange(8 * 64)
    broken = bytearray(pack)
    broken[at >> 3] ^= 1 << (at & 7)
    bad.append(bytes(broken))
assert opened(bad) == [None] * len(bad)
short = [pack[:n] for n in sorted({0, 4, 60, 64, 68, 400, len(pack) - 4, *(4 * rng.randrange(len(pack) // 4) for _ in range(60))})]
assert opened(short, check=False) == opened(short) == [None] * len(short)

# --- Malice: words are changed one at a time and in rows, with numbers that mean something elsewhere
small = [a.data for a in assets[:12]] + [a.data for a in assets[12:40]]
LIKELY = [0, 1, 2, 3, 4, 5, 9, 10, 15, 16, 63, 64, 65, 255, 65535, 65536, 65537, 1 << 24, 1 << 26, 1 << 27, (1 << 27) + 1, 1 << 30, (1 << 30) + 1, (1 << 31) - 1, 1 << 31, (1 << 32) - 1, (1 << 32) - 2]


def spoiled(data: bytes) -> bytes:
    w = list(struct.unpack(f"<{len(data) // 4}I", data))
    a = Asset(data)
    parts = [(int(a.words[25 + 2 * i]), int(a.words[26 + 2 * i]) * SIZES.get(name, 1)) for i, name in enumerate(SECTIONS) if a.words[26 + 2 * i] and name != "Bytes"]
    for _ in range(rng.choice((1, 1, 1, 2, 3))):
        kind = rng.random()
        at, count = rng.choice(parts) if kind > 0.15 else (3, 42)
        i = at + rng.randrange(min(count, len(w) - at))
        if kind < 0.5:
            w[i] = rng.choice(LIKELY)
        elif kind < 0.7:
            w[i] = (w[i] + rng.choice((-3, -2, -1, 1, 2, 3, 12))) & 0xFFFFFFFF
        elif kind < 0.8:
            w[i] ^= 1 << rng.randrange(32)
        elif kind < 0.9:
            w[i] = w[rng.randrange(len(w))]
        else:                   # two rows change their places
            size = rng.choice((1, 2, 3, 4, 6, 12, 13))
            j = at + rng.randrange(min(count, len(w) - at))
            if max(i, j) + size <= len(w) and abs(i - j) >= size:
                w[i:i + size], w[j:j + size] = w[j:j + size], w[i:i + size]
    return struct.pack(f"<{len(w)}I", *w)


blobs = [spoiled(rng.choice(small)) for _ in range(12000)]
answers = spread(lambda part: program.batch([], [(5, b) for b in part], both=True), [blobs[i:i + 500] for i in range(0, len(blobs), 500)])
said = Counter((good, ERRORS[code] if code >= 0 else "") for part in answers for good, code, *_ in part)
assert said[1, "None"] > 1500 and said[0, ""] > 1500 and all(name in ("", "None", "ScratchFull") for _, name in said), said
assert all(good for good, *_ in program.batch([], [(5, a.data) for a in assets], both=True))
# Packs with a head and a directory that lie
wrong = []
for _ in range(1500):
    w = bytearray(pack)
    for _ in range(rng.choice((1, 1, 2))):
        struct.pack_into("<I", w, 4 * rng.choice((*range(16), *(16 + rng.randrange(4 * len(names) + 40) for _ in range(20)))), rng.choice([*LIKELY, len(pack) // 4, len(pack) // 4 - 1, rng.randrange(len(pack) // 4)]))
    wrong.append(bytes(w))
answers = opened(wrong, check=False, find="varied 7")
lied = Counter("refused" if a is None else "partly" if any(e is None for _, e in a[0]) else "read" for a in answers)
assert min(lied.values()) > 50 and len(lied) == 3, lied

# --- The program for the command line
tool = Program(ROOT / "tools/npksvgc_cli.npk")
work = tool.folder / "files"
work.mkdir()
for i, text in enumerate(VARIED):
    (work / f"varied {i}.svg").write_text(text)
for f in icons:
    shutil.copy(f, work)
paths = sorted(work.glob("*.svg"))


def made(name: str, files: list[Path], *more: str, level: str = "O2", status: int = 0) -> bytes:
    out = tool.folder / name
    out.unlink(missing_ok=True)
    tool.run(*files, "-o", out, *more, level=level, status=status)
    return out.read_bytes() if status == 0 else b""


first = made("a.npksvgb", paths)
assert first == made("b.npksvgb", paths[::-1]) == made("c.npksvgb", rng.sample(paths, len(paths)), level="O0")
want = dict(zip([p.stem for p in paths], compiled([p.read_bytes() for p in paths])))
assert first == packed([(n, a.data) for n, a in want.items()])[1]
kept = made("d.npksvgb", paths, "--keep-ids", "--max-render-extent", "8192")
assert kept == packed([(p.stem, a.data) for p, a in zip(paths, compiled([p.read_bytes() for p in paths], ids=True, extent=8192))])[1] != first
tool.run(paths[0], "-o", tool.folder / "a.npksvgb", status=1)         # nothing is overwritten
assert (tool.folder / "a.npksvgb").read_bytes() == first
(work / "broken.svg").write_text("<svg")
(tool.folder / "again").mkdir()
shutil.copy(paths[0], tool.folder / "again")
for files, status in (([work / "broken.svg", paths[0]], 1), ([work / "missing.svg"], 1), ([paths[0], tool.folder / "again" / paths[0].name], 1), ([], 2)):
    made("e.npksvgb", files, status=status)
    assert not (tool.folder / "e.npksvgb").exists()
for wrong in ["-x"], ["--max-render-extent", "0"], ["--max-render-extent", "x"], ["-o"]:
    tool.run(*paths[:1], *wrong, status=2)

module = tool.folder / "icons.npk"
tool.run(*paths, "--emit-npk", module, "--mod", "icons")
(tool.folder / "uses_icons.npk").write_text(f"""mod:uses_icons;
use "{os.path.relpath(ROOT, tool.folder)}/src/api/npksvg_api.npk".*;
use "./icons.npk".*;
func:main = int32(cstring[]:argv) {{
    SvgPack:p = raw open_svg_pack(SVG_PACK[0i64...{len(first) // 4}i64], true);
    int64:i = 0i64;
    int64:good = 0i64;
    while (i < p.count) decreases (p.count - i) {{
        PackPart:a = raw pack_get(SVG_PACK[0i64...{len(first) // 4}i64], p, i);
        if (a.ok) {{ good = good + 1i64; }}
        i = i + 1i64;
    }}
    if (p.ok && (good == {len(paths)}i64)) {{ exit 7i32; }}
    exit 0i32;
}};
{(ROOT / "tools/npksvgc_cli.npk").read_text()[(ROOT / "tools/npksvgc_cli.npk").read_text().index("func:failsafe"):]}""")
subprocess.run([SCRIPTS / "build.sh", "-o", tool.folder / "module", tool.folder / "uses_icons.npk"], check=True, stdout=subprocess.DEVNULL)
for level in "O0", "O2":
    assert subprocess.run([tool.folder / f"module/uses_icons.{level}"]).returncode == 7
tool.no_floats()
proofs = Program(ROOT / "tests/wp17_pack.npk")
for level in "O0", "O2":
    proofs.run(level=level)
proofs.prove("proof_assets", "proof_packs", "proof_hits", domains="interval")
print(f"WP-17 PASS: {whole} assets come back from a pack; {sum(n for (g, _), n in said.items() if g)} of {len(blobs)} spoiled ones can be used and the rest are refused, "
      f"as are {lied['refused']} of {sum(lied.values())} spoiled packs; npksvgc writes the same, and its module compiles")
