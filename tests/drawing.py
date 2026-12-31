"""Reads the words of an asset, and draws it with coverage.py: paints, gradients, clips, layers, masks and pictures, as a renderer has to understand them. It is slow and plain,
so that drawings can be compared with those of resvg."""

import io

import suite         # says where these are
import numpy as np
from PIL import Image

from coverage import coverage, flattened, smaller

SECTIONS = ["Nodes", "Outlines", "Strokes", "Dashes", "Slots", "Gradients", "Stops", "Images", "Names", "Bytes"]
SIZES = {"Nodes": 12, "Strokes": 6, "Slots": 4, "Gradients": 13, "Stops": 3, "Images": 12, "Names": 2}
KINDS = ["Path", "Stroke", "Image", "ClipRect", "ClipPath", "PopClip", "Layer", "PopLayer", "Mask", "EndMask"]
ONE = 1 << 24


class Asset:
    def __init__(self, data: bytes):
        self.words = np.frombuffer(data, dtype=np.uint32)
        w, s = self.words, self.words.astype(np.int32)
        assert w[0] == 1096175694 and w[1] == 1 and w[2] == len(w)
        self.shift, self.tolerance = int(s[6]), int(w[7])
        long = lambda at: int(w[at]) | int(s[at + 1]) << 32
        self.view = tuple(long(8 + 2 * i) / ONE for i in range(4))
        self.size = long(16) / ONE, long(18) / ONE
        self.aspect, self.features, self.layers = int(w[20]), int(w[21]), int(w[22])
        self.extent = int(w[23]), int(w[24])
        for i, name in enumerate(SECTIONS):
            at, count = int(w[25 + 2 * i]), int(w[26 + 2 * i])
            if name in SIZES:
                setattr(self, name.lower(), s[at:at + SIZES[name] * count].reshape(count, SIZES[name]))
            else:
                setattr(self, name.lower(), w[at:at + (count + 3) // 4].tobytes()[:count] if name == "Bytes" else s[at:at + count])
        self.names = [self.bytes[a:a + n].decode() for a, n in self.names]
        self.texts = self.nodes.view()

    def outline(self, at: int, count: int) -> list[np.ndarray]:
        """Rows (kind, hx, hy, x, y) for each shape, see coverage.flattened"""
        v, out, i = self.outlines[at:at + count].tolist(), [], 0
        while i < len(v):
            if v[i] == 0:
                out.append([(0, 0, 0, v[i + 1], v[i + 2])])
            elif v[i] == 1:
                out[-1].append((1, 0, 0, v[i + 1], v[i + 2]))
            elif v[i] == 2:
                out[-1].append((2, *v[i + 1:i + 5]))
            i += (3, 3, 5, 1)[v[i]]
        return [np.array(rows, dtype=float) for rows in out]


def fitted(asset: Asset, width: float, height: float) -> tuple[float, float, float, float]:
    """From asset space to pixels: x * a + e, y * d + f"""
    w, h = asset.extent
    sx, sy = width / w, height / h
    fit, i, j = asset.aspect & 15, asset.aspect >> 4 & 15, asset.aspect >> 8 & 15
    if fit:
        sx = sy = min(sx, sy) if fit == 1 else max(sx, sy)
    return sx, sy, (width - w * sx) * i / 2, (height - h * sy) * j / 2


def colour(argb: int) -> np.ndarray:
    return np.array([argb >> 16 & 255, argb >> 8 & 255, argb & 255, argb >> 24 & 255]) / 255


BLENDS = ("normal multiply screen overlay darken lighten color-dodge color-burn hard-light soft-light difference exclusion hue saturation color luminosity plus-lighter").split()


def blended(mode: str, source: np.ndarray, back: np.ndarray) -> np.ndarray:
    """CSS Compositing 1, for colours that are multiplied by alpha"""
    a, b = source[..., 3:], back[..., 3:]
    if mode == "plus-lighter":
        return np.minimum(source + back, 1)
    s, d = source[..., :3] / np.maximum(a, 1e-9), back[..., :3] / np.maximum(b, 1e-9)
    screen = lambda x, y: x + y - x * y
    hard = lambda x, y: np.where(x <= 0.5, 2 * x * y, screen(2 * x - 1, y))
    light = lambda c: (c @ np.array([0.3, 0.59, 0.11]))[..., None]

    def clipped(c):
        l, low, high = light(c), c.min(axis=-1, keepdims=True), c.max(axis=-1, keepdims=True)
        c = np.where(low < 0, l + (c - l) * l / np.where(low < 0, np.maximum(l - low, 1e-12), 1), c)
        return np.where(high > 1, l + (c - l) * (1 - l) / np.where(high > 1, np.maximum(high - l, 1e-12), 1), c)

    with_light = lambda c, l: clipped(c + l - light(c))
    spread = lambda c: c.max(axis=-1, keepdims=True) - c.min(axis=-1, keepdims=True)
    with_spread = lambda c, k: np.where(spread(c) > 0, (c - c.min(axis=-1, keepdims=True)) * k / np.maximum(spread(c), 1e-9), 0)
    if mode == "soft-light":
        g = np.where(d <= 0.25, ((16 * d - 12) * d + 4) * d, np.sqrt(np.maximum(d, 0)))
        mixed = np.where(s <= 0.5, d - (1 - 2 * s) * d * (1 - d), d + (2 * s - 1) * (g - d))
    else:
        mixed = {"multiply": lambda: s * d, "screen": lambda: screen(s, d), "overlay": lambda: hard(d, s), "darken": lambda: np.minimum(s, d), "lighten": lambda: np.maximum(s, d),
                 "color-dodge": lambda: np.where(d <= 0, 0, np.where(s >= 1, 1, np.minimum(1, d / np.maximum(1 - s, 1e-9)))),
                 "color-burn": lambda: np.where(d >= 1, 1, np.where(s <= 0, 0, 1 - np.minimum(1, (1 - d) / np.maximum(s, 1e-9)))), "hard-light": lambda: hard(s, d),
                 "difference": lambda: np.abs(s - d), "exclusion": lambda: s + d - 2 * s * d, "hue": lambda: with_light(with_spread(s, spread(d)), light(d)),
                 "saturation": lambda: with_light(with_spread(d, spread(s)), light(d)), "color": lambda: with_light(s, light(d)), "luminosity": lambda: with_light(d, light(s))}[mode]()
    colours = source[..., :3] * (1 - b) + back[..., :3] * (1 - a) + a * b * mixed
    return np.concatenate([colours, a + b - a * b], axis=-1)


class Canvas:
    def __init__(self, asset: Asset, width: int, height: int, current: int = 0xFF000000, variables: dict[str, int] = {}, lines: int = 16,
                 view: tuple[float, float] | None = None):
        self.asset, self.width, self.height, self.lines = asset, width, height, lines
        self.current, self.variables = current, variables
        self.a, self.d, self.e, self.f = fitted(asset, *(view or (width, height)))
        self.layers = [np.zeros((height, width, 4))]
        self.clips: list[np.ndarray] = []
        self.opened: list = []

    def slot(self, i: int) -> np.ndarray | None:
        kind, argb, name, fallback = self.asset.slots[i].tolist()
        if kind == 0:
            return colour(argb & 0xFFFFFFFF)
        if kind == 1:
            return colour(self.current)
        if kind == 2:
            value = self.variables.get(self.asset.names[name])
            return colour(value) if value is not None else self.slot(fallback) if fallback >= 0 else None
        return None

    def covered(self, contours: list[np.ndarray], even_odd: bool) -> np.ndarray:
        edges = flattened([np.column_stack([c[:, 0], c[:, 1] * self.a + self.e, c[:, 2] * self.d + self.f, c[:, 3] * self.a + self.e, c[:, 4] * self.d + self.f]) for c in contours], 1)
        return coverage(edges, self.width, self.height, even_odd, self.lines) if len(edges) else np.zeros((self.height, self.width))

    def box(self, x0: int, y0: int, x1: int, y1: int) -> np.ndarray:
        return self.covered([np.array([(0, 0, 0, x0, y0), (1, 0, 0, x1, y0), (1, 0, 0, x1, y1), (1, 0, 0, x0, y1)], float)], False)

    def gradient(self, i: int) -> np.ndarray:
        """The colour at the middle of each pixel, not multiplied by alpha"""
        g = self.asset.gradients[i].tolist()
        radial, spread, scale = g[0] & 1, g[0] >> 4, 2.0 ** g[11]
        x0, y0, x1, y1, x2, y2 = (v * scale for v in g[1:7])
        x, y = np.meshgrid((np.arange(self.width) + 0.5 - self.e) / self.a - x0, (np.arange(self.height) + 0.5 - self.f) / self.d - y0)
        if radial:
            det = x1 * y2 - x2 * y1
            u, v = (x * y2 - y * x2) / det, (y * x1 - x * y1) / det
            fx, fy, fr = g[7] / 65536, g[8] / 65536, g[12] / 65536
            # The largest t for which (u, v) is on the circle with the middle (1 - t) f and the radius fr + t (1 - fr), unless that is negative
            du, dv = u - fx, v - fy
            a, b, c = fx * fx + fy * fy - (1 - fr) ** 2, fr * (1 - fr) - (du * fx + dv * fy), du * du + dv * dv - fr * fr
            inside = b * b - a * c
            root = np.sqrt(np.maximum(inside, 0))
            if abs(a) < 1e-12:
                p = q = np.where(np.abs(b) > 1e-12, c / np.where(np.abs(b) > 1e-12, 2 * b, 1), -np.inf)
            else:
                p, q = np.maximum((b + root) / a, (b - root) / a), np.minimum((b + root) / a, (b - root) / a)
            good = lambda t: fr + t * (1 - fr) >= 0
            t = np.where(good(p), p, q)
            none = (inside < 0) | ~good(t)
            t = np.where(none, 0, t)
        else:
            dx, dy = x1 - x0, y1 - y0
            t = (x * dx + y * dy) / (dx * dx + dy * dy)
            none = None
        t = t if spread == 0 else 1 - np.abs(t % 2 - 1) if spread == 1 else t % 1
        stops = self.asset.stops[g[9]:g[9] + g[10]].tolist()
        out = np.zeros((*t.shape, 4))
        colours = []
        for offset, slot, alpha in stops:
            c = self.slot(slot)
            c = np.zeros(4) if c is None else c.copy()
            c[3] *= alpha / 65536
            colours.append((offset / 65536, c))
        out[:] = colours[0][1]
        for (o0, c0), (o1, c1) in zip(colours, colours[1:]):
            part = ((t - o0) / (o1 - o0))[..., None] if o1 > o0 else np.ones((*t.shape, 1))
            out = np.where((t >= o0)[..., None], c0 + (c1 - c0) * np.clip(part, 0, 1), out)
        if none is not None:
            out[none] = 0
        return out

    def put(self, colours: np.ndarray, part: np.ndarray) -> None:
        """Colours that are multiplied by alpha, over what the present layer has"""
        for clip in self.clips:
            part = part * clip
        source = colours * part[..., None]
        self.layers[-1] = source + self.layers[-1] * (1 - source[..., 3:])

    def picture(self, i: int, alpha: float) -> None:
        kind, w, h, at, size, x, y, ax, ay, bx, by, _ = self.asset.images[i].tolist()
        image = np.asarray(Image.open(io.BytesIO(self.asset.bytes[at:at + size])).convert("RGBA"), dtype=float) / 255
        image = image * np.concatenate([np.repeat(image[..., 3:], 3, axis=2), np.ones_like(image[..., 3:])], axis=2)
        px, py = np.meshgrid((np.arange(self.width) + 0.5 - self.e) / self.a - x, (np.arange(self.height) + 0.5 - self.f) / self.d - y)
        det = ax * by - bx * ay
        u, v = (px * by - py * bx) / det * w, (py * ax - px * ay) / det * h
        if kind & 16:
            # Between the middles of the four nearest pixels
            iu, iv = np.floor(u - 0.5).astype(int), np.floor(v - 0.5).astype(int)
            fu, fv = (u - 0.5 - iu)[..., None], (v - 0.5 - iv)[..., None]
            at_ = lambda a, b: image[np.clip(b, 0, h - 1), np.clip(a, 0, w - 1)]
            colours = (at_(iu, iv) * (1 - fu) + at_(iu + 1, iv) * fu) * (1 - fv) + (at_(iu, iv + 1) * (1 - fu) + at_(iu + 1, iv + 1) * fu) * fv
        else:
            colours = image[np.clip(np.floor(v).astype(int), 0, h - 1), np.clip(np.floor(u).astype(int), 0, w - 1)]
        corners = [(0, 0, 0, x, y), (1, 0, 0, x + ax, y + ay), (1, 0, 0, x + ax + bx, y + ay + by), (1, 0, 0, x + bx, y + by)]
        self.put(colours, self.covered([np.array(corners, float)], False) * alpha)

    def draw(self) -> np.ndarray:
        """Red, green, blue (multiplied by alpha) and alpha"""
        for row in self.asset.nodes.tolist():
            head, at, count, paint, alpha = row[:5]
            kind, even_odd, alpha = KINDS[head & 15], bool(head & 16), alpha / 65536
            if kind == "Path":
                part = self.covered(self.asset.outline(at, count), even_odd) * alpha
                if head & 64:
                    c = self.gradient(paint)
                    c[..., :3] *= c[..., 3:]
                    self.put(c, part)
                elif (c := self.slot(paint)) is not None:
                    self.put(np.array([*(c[:3] * c[3]), c[3]]), part)
            elif kind == "Image":
                self.picture(row[9], alpha)
            elif kind == "ClipRect":
                self.clips.append(self.box(*row[5:9]))
            elif kind == "ClipPath":
                self.clips.append(self.covered(self.asset.outline(at, count), even_odd))
            elif kind == "PopClip":
                self.clips.pop()
            elif kind == "Layer":
                self.opened.append(("Layer", (alpha, paint), self.clips))
                self.layers.append(np.zeros((self.height, self.width, 4)))
                self.clips = []
            elif kind == "PopLayer":
                what, (alpha, mode), self.clips = self.opened.pop()
                assert what == "Layer"
                layer = self.layers.pop()
                if mode:
                    for clip in self.clips:
                        layer = layer * clip[..., None]
                    self.layers[-1] = blended(BLENDS[mode], layer * alpha, self.layers[-1])
                else:
                    self.put(layer, np.full((self.height, self.width), alpha))
            elif kind == "Mask":
                self.opened.append(("Mask", (bool(head & 32), bool(head & 128), row[5:9]), self.clips))
                self.layers.append(np.zeros((self.height, self.width, 4)))
                self.clips = []
            elif kind == "EndMask":
                what, (luminance, linear, box), self.clips = self.opened.pop()
                assert what == "Mask"
                m = self.layers.pop()
                if linear:
                    c = m[..., :3] / np.maximum(m[..., 3:], 1e-9)
                    m[..., :3] = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4) * m[..., 3:]
                m = m[..., :3] @ np.array([13933, 46871, 4732]) / 65536 if luminance else m[..., 3]
                self.layers[-1] *= (m * self.box(*box))[..., None]
            elif kind == "Stroke":
                raise NotImplementedError
        assert not self.clips and not self.opened and len(self.layers) == 1
        return self.layers[0]


def drawn(asset: Asset, width: int, height: int, finer: int = 4, **more) -> np.ndarray:
    """The drawing in this size. It is drawn larger and made smaller again, like that of coverage.resvg, so that edges that lie on each other don't shine through"""
    return smaller(Canvas(asset, width * finer, height * finer, lines=max(16 // finer, 1), **more).draw(), finer)
