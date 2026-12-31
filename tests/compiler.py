"""What the drivers from wp14 on do with tests/wp16_compile.npk: compiling, emitting, packing and searching, and the records as Python objects."""

from array import array
from dataclasses import dataclass
from pathlib import Path
import struct

from drawing import ONE, Asset
from suite import Program, enum

program = Program(Path(__file__).with_name("wp16_compile.npk"))
ERRORS = enum("SvgError", "contracts/svg_types.npk")
RECORDS = enum("SvgRecordKind", "lower/scene_emitter.npk")
assert enum("SvgNodeKind", "contracts/compiled_ir.npk") == ["Path", "Stroke", "Image", "ClipRect", "ClipPath", "PopClip", "Layer", "PopLayer", "Mask", "EndMask"]
FEATURES = {"filter": 1, "pattern": 2, "foreign": 4, "animation": 8, "script": 16, "linear": 64, "own": 256, "text": 512, "text path": 1024, "external": 2048, "bad image": 4096}


def svg(inside: str, attributes: str = 'viewBox="0 0 100 100"') -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" {attributes}>{inside}</svg>'


def compiled(documents: list, ids: bool = False, text: bool = False, root: str = "", extent: int = 0, nodes: int = 0, commands: int = 0, folder: Path | None = None,
             both: bool = False, glyph: bool = False) -> list:
    """An Asset for each document, or the name of an error"""
    cases = [(0, ids + 2 * text + 8 * glyph, len(root), extent, nodes, commands, root.encode() + (d.encode() if isinstance(d, str) else d)) for d in documents]
    out = []
    for code, at, expanded, memory, data in program.batch([str(folder)] if folder else [], cases, both=both):
        if code:
            out.append(ERRORS[code])
            continue
        asset = Asset(data)
        asset.data, asset.expanded, asset.memory = data, expanded, memory
        out.append(asset)
    return out


@dataclass
class Record:
    kind: str
    even_odd: bool
    in_scratch: bool
    luminance: bool
    linear: bool
    gradient: int | None
    color: int
    colours: int
    alpha: int
    at: int
    count: int
    bounds: tuple
    path: int
    image: int
    blend: int
    scale: tuple
    shift: tuple


@dataclass
class Emitted:
    error: str
    degraded: bool
    records: list
    colours: list
    outlines: list


def emitted(asset: Asset, width: float, height: float, scale: int = 120, lacks: int = 0, less_records: int = 0, less_colours: int = 0, room: int = 0, both: bool = False) -> Emitted:
    """With room for that many numbers of strokes, or with rows that grow when it is -1"""
    return all_emitted([(asset, width, height, scale, lacks, less_records, less_colours, room)], both)[0]


def all_emitted(jobs: list[tuple], both: bool = False) -> list[Emitted]:
    cases = [(1, round(w * 64), round(h * 64), scale, lacks, -1 if room < 0 else less | less_colours << 8 | room << 32, asset.data) for asset, w, h, scale, lacks, less, less_colours, room in jobs]
    out = []
    for code, records, colours, outlines, data in program.batch([], cases, both=both):
        rows = []
        for i in range(records):
            kind, bits, color, gradient, at_colours, alpha, at, count, *rest = struct.unpack_from("<20q", data, 160 * i)
            rows.append(Record(RECORDS[kind], *(bool(bits >> k & 1) for k in range(4)), gradient if bits & 16 else None, color, at_colours, alpha, at, count, tuple(rest[:4]), rest[4], rest[5], rest[6],
                               tuple(rest[7:9]), tuple(rest[9:11])))
        words = array("I", data[160 * records:])
        out.append(Emitted(ERRORS[code & 255], code >= 256, rows, words[:colours].tolist(), array("i", words[colours:].tobytes()).tolist()))
        assert len(words) == colours + outlines
    return out


def hits(asset: Asset, points: list[tuple[float, float]], width: float = 100, height: float = 100, scale: int = 120) -> list[tuple[int, str]]:
    """The node and id at each point, which is in the units of the document"""
    unit = 2.0 ** asset.shift
    data = array("q", [round((v - asset.view[k]) * unit) for p in points for k, v in enumerate(p)]).tobytes()
    [(_, _, _, _, out)] = program.batch([], [(2, round(width * 64), round(height * 64), scale, len(data), data + asset.data)], both=True)
    found, at = [], 0
    for _ in points:
        node, size = struct.unpack_from("<2q", out, at)
        found.append((node, out[at + 16:at + 16 + size].decode()))
        at += 16 + size
    return found


def shapes(asset: Asset, i: int) -> list[list[tuple]]:
    """The corners of the outlines of a node in the units of the document, without the kinds of lines"""
    unit = 2.0 ** asset.shift
    return [[(x / unit + asset.view[0], y / unit + asset.view[1]) for _, _, _, x, y in rows] for rows in asset.outline(*asset.nodes[i][1:3].tolist())]
