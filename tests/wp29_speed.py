#!/usr/bin/env python3
"""WP-29 (AT-SVG-18, 25): how long things take, at -O2 on one core. The time is that of the processor for many repetitions, without that for the program's start and for reading the files, and the least of
three runs. The limits are far above what a machine from 2020 needs, so that they find what became slower by its kind and not by its machine. --all measures every diagram."""

from pathlib import Path
import resource
import statistics
import struct
import sys

from assets import asset as folder
from compiler import compiled, program as other
from suite import ROOT, Program

program = Program(Path(__file__).with_suffix(".npk"))


def seconds(what: int, times: int, data: bytes) -> tuple[float, int]:
    """For one of `times` repetitions, and what the program counted"""
    path = program.folder / "work"
    path.write_bytes(data)

    def used(n: int) -> tuple[float, int]:
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        out = program.run(what, n, path)
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        return after.ru_utime - before.ru_utime + after.ru_stime - before.ru_stime, struct.unpack_from("<q", out, 8)[0]

    empty = min(used(0)[0] for _ in range(3))
    runs = [used(times) for _ in range(3)]
    return (min(t for t, _ in runs) - empty) / times, runs[0][1] // times


case = lambda data: struct.pack("<7q", len(data), *[0] * 6) + data


def pack_of(files: list[Path]) -> bytes:
    items = [(p.stem + str(i), a.data) for i, (p, a) in enumerate(zip(files, compiled([p.read_bytes() for p in files])))]
    data = b"".join(struct.pack("<2q", len(n.encode()), len(a)) + n.encode() + a for n, a in items)
    return other.batch([], [(3, data)])[0][-1]


icons = {name: sorted((folder(name) / inside).rglob("*.svg")) for name, inside in (("lucide", "package/icons"), ("tabler", "package/icons"), ("codicons", "package/src/icons"), ("mdi", "package/svg"))}
some = [p for files in icons.values() for p in files[::len(files) // 250][:250]]
kept, limits = {}, {}


def report(name: str, value: float, unit: str, scale: float, limit: float) -> None:
    print(f"{name}: {value * scale:.2f} {unit}")
    kept[name], limits[name] = value, limit


took, nodes = seconds(0, 20, b"".join(case(p.read_bytes()) for p in some))
assert nodes > len(some)
report("compiling an icon", took / len(some), "us", 1e6, 500e-6)
corpus = sorted((ROOT / "tests/corpus").glob("*.svg"))
times = {p.stem: seconds(0, 5, case(p.read_bytes()))[0] for p in corpus}
slowest = max(times, key=times.get)
if "--all" in sys.argv:
    for name, t in sorted(times.items(), key=lambda r: -r[1]):
        print(f"    {name}: {t * 1000:.2f} ms")
report(f"compiling {slowest}, the slowest diagram", times[slowest], "ms", 1000, 0.1)
report("compiling a diagram", statistics.median(times.values()), "ms", 1000, 0.05)
memory = max((a.memory, p.stem) for p, a in zip(corpus, compiled([p.read_bytes() for p in corpus])))
print(f"most memory in lists: {memory[0] / 1e6:.2f} MB for {memory[1]}")
assert memory[0] < 8 << 20, memory

pack = pack_of(some)
report(f"opening a pack of {len(some)} icons and {len(pack) >> 10} KiB", seconds(1, 2000, pack)[0], "us", 1e6, 1e-4)
report("the same with its checksum", seconds(2, 200, pack)[0], "us", 1e6, 1e-2)
took, records = seconds(3, 200, pack)
assert records > 2 * len(some)
report("emitting an icon", took / len(some), "us", 1e6, 1e-6)
report("fetching and emitting an icon", seconds(4, 200, pack)[0] / len(some), "us", 1e6, 5e-6)
for name, value in kept.items():
    assert value < limits[name], (name, value, limits[name])
print(f"WP-29 PASS: {len(some) / seconds(0, 20, b''.join(case(p.read_bytes()) for p in some))[0]:.0f} icons are compiled in a second")
