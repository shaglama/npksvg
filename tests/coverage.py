"""How much of each pixel an outline covers, without the renderers of the stack, and what resvg draws for the same drawing. A pixel has LINES lines, whose covered parts are
exact, so that only the edges that are nearly level are off, and by less than 1 / 2 LINES."""

import io

import suite         # says where these are
import numpy as np
from PIL import Image
import resvg_py

LINES = 16


def flattened(contours: list[np.ndarray], scale: float, tolerance: float = 0.02) -> np.ndarray:
    """All edges of closed outlines as rows x0, y0, x1, y1. An outline is an array of rows (kind, hx, hy, x, y) with the kind 0 for its beginning, 1 for a line, 2 for a curve"""
    edges = []
    for rows in contours:
        p0 = np.vstack([rows[-1:, 3:5], rows[:-1, 3:5]])
        lines = rows[:, 0] == 1
        edges.append(np.hstack([p0[lines], rows[lines, 3:5]]))
        edges.append(np.concatenate([rows[-1, 3:5], rows[0, 3:5]])[None])       # what closes it
        curves = rows[:, 0] == 2
        a, h, b = p0[curves], rows[curves, 1:3], rows[curves, 3:5]
        if len(a):
            bend = np.abs(a - 2 * h + b).max(axis=1) * scale / 4
            n = np.clip(np.ceil(np.sqrt(bend / tolerance)), 1, 64).astype(int)
            of = np.repeat(np.arange(len(a)), n)
            i = np.arange(len(of)) - np.repeat(np.cumsum(n) - n, n)
            at = lambda t: ((1 - t) ** 2)[:, None] * a[of] + (2 * t * (1 - t))[:, None] * h[of] + (t * t)[:, None] * b[of]
            edges.append(np.hstack([at(i / n[of]), at((i + 1) / n[of])]))
    return np.concatenate(edges) * scale if edges else np.zeros((0, 4))


def coverage(edges: np.ndarray, width: int, height: int, even_odd: bool = False, lines: int = LINES) -> np.ndarray:
    """The covered part of each pixel, from 0 to 1"""
    x0, y0, x1, y1 = edges.T
    down = y1 > y0
    winding = np.where(down, 1, -1)
    x0, y0, x1, y1 = np.where(down, x0, x1), np.where(down, y0, y1), np.where(down, x1, x0), np.where(down, y1, y0)
    # The lines whose middle an edge crosses
    first = np.clip(np.ceil(y0 * lines - 0.5), 0, height * lines).astype(int)
    last = np.clip(np.ceil(y1 * lines - 0.5), 0, height * lines).astype(int)
    n = np.maximum(last - first, 0)
    if not n.sum():
        return np.zeros((height, width))
    of = np.repeat(np.arange(len(n)), n)
    line = first[of] + np.arange(len(of)) - np.repeat(np.cumsum(n) - n, n)
    slope = (x1 - x0) / np.where(y1 > y0, y1 - y0, 1)
    x = np.clip(x0[of] + ((line + 0.5) / lines - y0[of]) * slope[of], 0, width)
    order = np.lexsort((x, line))
    line, x, w = line[order], x[order], winding[of][order]
    total = np.cumsum(w)
    begins = np.r_[True, line[1:] != line[:-1]]
    before = np.maximum.accumulate(np.where(begins, np.arange(len(line)), 0))
    total = total - np.where(before > 0, total[before - 1], 0)
    inside = (total & 1).astype(bool) if even_odd else total != 0
    was = np.r_[False, inside[:-1]] & ~begins
    sign = inside.astype(int) - was
    # From x on everything is covered, or no longer
    cell = np.minimum(x.astype(int), width)
    part = x - cell
    rows = line // lines * (width + 2)
    change = np.bincount(rows + cell, sign * (1 - part), height * (width + 2)) + np.bincount(rows + cell + 1, sign * part, height * (width + 2))
    return np.cumsum(change.reshape(height, width + 2), axis=1)[:, :width] / lines


def resvg(drawing: str, width: int, height: int, finer: int = 4, **more) -> np.ndarray:
    """What resvg makes of it, as red, green, blue (multiplied by alpha) and alpha from 0 to 1. It is drawn `finer` times as large and made smaller again"""
    data = resvg_py.svg_to_bytes(svg_string=drawing, width=width * finer, height=height * finer, skip_system_fonts=True, dpi=96.0, **more)
    return smaller(pixels_of(bytes(data)), finer)


def pixels_of(file: bytes) -> np.ndarray:
    image = np.array(Image.open(io.BytesIO(file)).convert("RGBA"), dtype=np.float64) / 255
    image[..., :3] *= image[..., 3:]
    return image


def smaller(image: np.ndarray, times: int) -> np.ndarray:
    """The mean of each square of times x times pixels"""
    h, w = image.shape[0] // times, image.shape[1] // times
    return image[:h * times, :w * times].reshape(h, times, w, times, -1).mean(axis=(1, 3))
