"""UK direction signs drawn from what the street photos show (data/direction_signs.json).

Every sign has a one-line description ("spec") written down by looking at its photo. A spec is a stack of plates,
top one first, separated by " && ":

  L g ...   flag with its pointed end on the left (R = right), F l / F r = arm of a traditional fingerpost
  P w ...   rectangular panel; rows are separated by "/ -- /", lane columns by "||"
  M g R ... map sign: R roundabout, J junction, S slip road; then "angle=label" per arm, separated by " ; "
            (0 = ahead, -90 = left, 90 = right; a trailing colour letter puts the label on a patch), #TITLE#, *distance

Colours: w white, g primary-route green, b blue, n tourist brown, k black (lorry routes), r red. "/" = new line,
{n:Tour :oast:} = coloured patch, :station: = symbol, ^ < > = arrow, 7 / 9 / 1 at the start of a row (or alone on a
line) = arrow up-left / up-right / down-left. Road numbers are yellow on green.
"""
import json
import math
import os
import re

import uk_signs as U

HERE = os.path.dirname(os.path.abspath(__file__))
MAT = {"w": "white", "g": "dgreen", "b": "blue", "n": "brown", "k": "black", "r": "red", "y": "yellow"}


def _bowl(x0=0.0, x1=3.4, y0=0.0, y1=5.0, c=1.0):
    return [(x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c),
            (x0, y0 + c), (x0 + c, y0)]


# lower case on the grid of uk_signs.FONT (cap height 7, x-height 5)
LOWER = {
    "a": [[(0.3, 4.4), (1, 5), (2.4, 5), (3.4, 4.1), (3.4, 0)],
          [(3.4, 2.9), (1.1, 2.9), (0, 2.1), (0, 0.9), (0.9, 0), (2.2, 0), (3.4, 1)]],
    "b": [[(0, 7), (0, 0)], [(0, 1), (1, 0), (2.4, 0), (3.4, 1), (3.4, 4), (2.4, 5), (1, 5), (0, 4)]],
    "c": [[(3.1, 4.3), (2.3, 5), (1, 5), (0, 4), (0, 1), (1, 0), (2.3, 0), (3.1, 0.7)]],
    "d": [[(3.4, 7), (3.4, 0)], [(3.4, 1), (2.4, 0), (1, 0), (0, 1), (0, 4), (1, 5), (2.4, 5), (3.4, 4)]],
    "e": [[(0, 2.6), (3.4, 2.6), (3.4, 4), (2.4, 5), (1, 5), (0, 4), (0, 1), (1, 0), (2.4, 0), (3.2, 0.7)]],
    "f": [[(2.2, 7), (1.5, 7), (0.8, 6.3), (0.8, 0)], [(0, 5), (2.1, 5)]],
    "g": [[(3.4, 5), (3.4, -1), (2.4, -2), (0.6, -2)],
          [(3.4, 1), (2.4, 0), (1, 0), (0, 1), (0, 4), (1, 5), (2.4, 5), (3.4, 4)]],
    "h": [[(0, 7), (0, 0)], [(0, 4), (1, 5), (2.4, 5), (3.4, 4), (3.4, 0)]],
    "i": [[(0, 5), (0, 0)], [(0, 6.3), (0, 7.2)]],
    "j": [[(0.8, 5), (0.8, -1.2), (0, -2)], [(0.8, 6.3), (0.8, 7.2)]],
    "k": [[(0, 7), (0, 0)], [(3, 5), (0, 2)], [(1.1, 3.1), (3.2, 0)]],
    "l": [[(0, 7), (0, 0.8), (0.7, 0), (1.1, 0)]],
    "m": [[(0, 5), (0, 0)], [(0, 4), (1, 5), (2, 5), (2.8, 4.2), (2.8, 0)], [(2.8, 4), (3.8, 5), (4.8, 5), (5.6, 4.2), (5.6, 0)]],
    "n": [[(0, 5), (0, 0)], [(0, 4), (1, 5), (2.4, 5), (3.4, 4), (3.4, 0)]],
    "o": [_bowl()],
    "p": [[(0, 5), (0, -2)], [(0, 1), (1, 0), (2.4, 0), (3.4, 1), (3.4, 4), (2.4, 5), (1, 5), (0, 4)]],
    "q": [[(3.4, 5), (3.4, -2)], [(3.4, 1), (2.4, 0), (1, 0), (0, 1), (0, 4), (1, 5), (2.4, 5), (3.4, 4)]],
    "r": [[(0, 5), (0, 0)], [(0, 3.8), (1.1, 5), (2, 5)]],
    "s": [[(2.9, 4.4), (2.2, 5), (0.8, 5), (0.1, 4.3), (0.1, 3.4), (0.8, 2.7), (2.2, 2.4), (3, 1.7), (3, 0.8), (2.2, 0),
           (0.8, 0), (0, 0.6)]],
    "t": [[(0.8, 6.6), (0.8, 0.8), (1.5, 0), (2.2, 0)], [(0, 5), (2.1, 5)]],
    "u": [[(3.4, 5), (3.4, 0)], [(3.4, 1), (2.4, 0), (1, 0), (0, 1), (0, 5)]],
    "v": [[(0, 5), (1.7, 0), (3.4, 5)]],
    "w": [[(0, 5), (1.3, 0), (2.6, 4.4), (3.9, 0), (5.2, 5)]],
    "x": [[(0, 5), (3.2, 0)], [(3.2, 5), (0, 0)]],
    "y": [[(0, 5), (1.8, 0)], [(3.5, 5), (1.2, -2), (0.3, -2)]],
    "z": [[(0, 5), (3.1, 5), (0, 0), (3.1, 0)]],
    "&": [[(4, 0), (0.7, 4.8), (0.7, 6), (1.5, 7), (2.3, 7), (3, 6), (3, 5), (0, 2.2), (0, 1), (1, 0), (2.4, 0), (4, 2.6)]],
    "(": [[(1.2, 8), (0, 5.5), (0, 1.5), (1.2, -1)]],
    ")": [[(0, 8), (1.2, 5.5), (1.2, 1.5), (0, -1)]],
    ",": [[(0.3, 0.3), (0, -1.3)]],
    ".": [[(0, 0), (0, 0.5)]],
    "'": [[(0, 7), (0, 5)]],
    '"': [[(0, 7), (0, 5)], [(1.4, 7), (1.4, 5)]],
    "-": [[(0, 2.6), (2.2, 2.6)]],
    "1": [[(0, 5.6), (1.4, 7), (1.4, 0)]],
    "I": [[(0, 0), (0, 7)]],
    "M": [[(0, 0), (0, 7), (2.4, 2), (4.8, 7), (4.8, 0)]],
    "W": [[(0, 7), (1.4, 0), (3, 6), (4.6, 0), (6, 7)]],
}
FRACTIONS = {"½": "12", "¼": "14", "⅓": "13", "¾": "34"}


def strokes(ch):
    """(polylines, advance width) on the 7-high grid."""
    if ch in FRACTIONS:
        a, b = FRACTIONS[ch]
        out = [[(x * 0.55, 3.4 + y * 0.52) for x, y in ln] for ln in strokes(a)[0]]
        out += [[(2.6 + x * 0.55, y * 0.52) for x, y in ln] for ln in strokes(b)[0]]
        return out, 4.9
    ls = LOWER.get(ch)
    if ls is None:
        ls = U.FONT.get(ch)
    if not ls:
        if ch != " ":
            raise ValueError(f"no glyph for {ch!r}")
        return [], 0.6
    x0 = min(p[0] for ln in ls for p in ln)
    return [[(x - x0, y) for x, y in ln] for ln in ls], max(p[0] for ln in ls for p in ln) - x0


def ribbon(pts, w):
    """Mitred stroke: two triangles per segment."""
    n = len(pts)
    closed = n > 3 and math.dist(pts[0], pts[-1]) < 1e-9
    nrm = []
    for a, b in zip(pts, pts[1:]):
        L = math.dist(a, b) or 1e-9
        nrm.append((-(b[1] - a[1]) / L, (b[0] - a[0]) / L))
    L_, R_ = [], []
    for i, p in enumerate(pts):
        a = nrm[i - 1] if i > 0 else (nrm[-1] if closed else nrm[0])
        b = nrm[i] if i < n - 1 else (nrm[0] if closed else nrm[-1])
        mx, my = a[0] + b[0], a[1] + b[1]
        m = math.hypot(mx, my)
        if m < 0.3:
            mx, my, k = b[0], b[1], 1.0
        else:
            mx, my = mx / m, my / m
            k = min(1.0 / max(mx * b[0] + my * b[1], 0.3), 1.8)
        h = w / 2 * k
        L_.append((p[0] + mx * h, p[1] + my * h))
        R_.append((p[0] - mx * h, p[1] - my * h))
    out = []
    for i in range(n - 1):
        out += U.quad_tris(R_[i], R_[i + 1], L_[i + 1], L_[i])
    return out


# ------------------------------------------------------------------------------------------------- blocks
class Block:
    """Something with a size: elements (material, layer, tris) in a frame with its lower-left corner at (0, 0)."""

    def __init__(self, w, h, els=(), tag=None):
        self.w, self.h, self.els, self.tag = w, h, list(els), tag

    def put(self, other, x, y, up=0):
        for m, l, t in other.els:
            self.els.append((m, l + up, [tuple((p[0] + x, p[1] + y) for p in tri) for tri in t]))


def rect(x0, y0, x1, y1):
    return U.quad_tris((x0, y0), (x1, y0), (x1, y1), (x0, y1))


def rounded(x0, y0, x1, y1, r):
    pts = []
    for cx, cy, a in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        pts += [(cx + r * math.cos(math.radians(a + k * 30)), cy + r * math.sin(math.radians(a + k * 30))) for k in range(4)]
    return U.poly_tris(pts)


def text(s, H, mat):
    u = H / 7.0
    st = 0.93 * u
    x = st / 2
    tris = []
    for ch in s:
        ls, w = strokes(ch)
        for ln in ls:
            tris += ribbon([(x + px * u, st / 2 + py * (H - st) / 7) for px, py in ln], st)
        x += (w + 2.05) * u
    return Block(max(x - 2.05 * u + st / 2, 0.01), H, [(mat, 0, tris)])


def fan(*pts):
    return U.poly_tris(list(pts))


def arrow(H, mat, ang):
    """Direction arrow; ang in degrees, 0 = up, 90 = right."""
    s = H * 1.5
    t = U._arrow_up(s, s * 0.62, s / 2, s / 2, -math.radians(ang))
    b = Block(s, s, [(mat, 0, t)])
    return b


def _oct(cx, cy, r, n=14):
    return U.disc_tris(cx, cy, r, n)


def symbol(name, H, bg):
    """Symbol block about 1.6 cap heights tall (drawn on a unit square, scaled)."""
    fg = "black" if bg == "w" else "white"
    inv = MAT[bg]
    S = H * 1.55
    els, w, h = [], 1.0, 1.0

    def add(mat, layer, tris):
        els.append((mat, layer, tris))

    def small(txt, cx, cy, hh, mat, layer=2):
        t = text(txt, hh, mat)
        for m, l, tr in t.els:
            add(m, layer, [tuple((p[0] + cx - t.w / 2, p[1] + cy - hh / 2) for p in q) for q in tr])
    if name == "P":
        add("blue", 0, rect(0, 0, 1, 1))
        if bg == "b":
            add("white", 0, rect(0, 0, 1, 1))
            add("blue", 1, rect(0.05, 0.05, 0.95, 0.95))
        small("P", 0.5, 0.5, 0.68, "white", 2)
    elif name == "station":
        w = 1.45
        add("red", 0, rect(0, 0, w, 1))
        cx = w / 2
        add("white", 1, rect(0.15, 0.56, w - 0.15, 0.67) + rect(0.15, 0.33, w - 0.15, 0.44) +
            ribbon([(cx - 0.3, 0.12), (cx + 0.12, 0.385)], 0.12) + ribbon([(cx + 0.12, 0.385), (cx - 0.22, 0.615)], 0.12) +
            ribbon([(cx - 0.22, 0.615), (cx + 0.25, 0.9)], 0.12))
    elif name in ("lorry",):
        w, h = 1.9, 0.95
        add(fg, 0, rect(0.62, 0.22, w, 0.95) + rect(0, 0.22, 0.56, 0.5) + fan((0, 0.5), (0.56, 0.5), (0.56, 0.82), (0.16, 0.82)))
        add(inv, 1, fan((0.12, 0.52), (0.38, 0.52), (0.38, 0.73), (0.2, 0.73)))
        for cx in (0.3, 1.25, 1.6):
            add(inv, 2, _oct(cx, 0.2, 0.2))
            add(fg, 3, _oct(cx, 0.17, 0.15))
    elif name == "castle":
        w = 1.05
        add(fg, 0, rect(0.05, 0, 0.95, 0.42) + rect(0.08, 0.42, 0.36, 0.8) + rect(0.5, 0.42, 0.88, 1.0) + rect(0.36, 0.42, 0.5, 0.55))
        add(inv, 1, rect(0.38, 0, 0.56, 0.24) + rect(0.18, 0.7, 0.26, 0.81) + rect(0.59, 0.89, 0.66, 1.01) + rect(0.73, 0.89, 0.8, 1.01))
    elif name == "info":
        add(fg, 0, rect(0, 0, 1, 1))
        add(inv, 1, rect(0.06, 0.06, 0.94, 0.94))
        add(fg, 2, _oct(0.56, 0.8, 0.08) + ribbon([(0.36, 0.6), (0.54, 0.6), (0.46, 0.18), (0.62, 0.2)], 0.12))
    elif name == "oast":
        add(fg, 0, rect(0.06, 0, 0.44, 0.45) + fan((0.02, 0.45), (0.48, 0.45), (0.28, 0.92), (0.2, 0.92)) +
            rect(0.52, 0, 0.94, 0.38) + fan((0.48, 0.38), (0.98, 0.38), (0.78, 0.82), (0.7, 0.82)))
    elif name == "train":
        w = 1.7
        add(fg, 0, rect(0.08, 0.3, 1.25, 0.62) + rect(1.15, 0.3, 1.6, 0.95) + rect(0.22, 0.62, 0.36, 0.95) + rect(0.65, 0.62, 0.8, 0.78) +
            fan((0, 0.16), (0.2, 0.16), (0.2, 0.34)))
        for cx in (0.3, 0.68, 1.06, 1.45):
            add(fg, 1, _oct(cx, 0.17, 0.16))
        add(inv, 1, rect(1.25, 0.62, 1.5, 0.85))
    elif name == "fountain":
        w = 0.8
        add(fg, 0, fan((0.1, 0.36), (0.7, 0.36), (0.56, 0.2), (0.24, 0.2)) + rect(0.36, 0, 0.44, 0.7) + rect(0.2, 0, 0.6, 0.07) +
            ribbon([(0.4, 0.7), (0.28, 0.95), (0.14, 0.8), (0.1, 0.5)], 0.05) + ribbon([(0.4, 0.7), (0.52, 0.95), (0.66, 0.8), (0.7, 0.5)], 0.05))
    elif name == "theatre":
        add(fg, 0, fan((0.1, 0.9), (0.1, 0.5), (0.28, 0.16), (0.5, 0.05), (0.74, 0.2), (0.9, 0.55), (0.88, 0.92), (0.5, 0.78)))
        add(inv, 1, ribbon([(0.24, 0.64), (0.42, 0.58)], 0.08) + ribbon([(0.58, 0.6), (0.76, 0.68)], 0.08) +
            fan((0.34, 0.36), (0.44, 0.22), (0.58, 0.22), (0.7, 0.4)))
    elif name == "museum":
        w = 1.15
        add(fg, 0, fan((0, 0.68), (1.15, 0.68), (0.575, 1.0)) + rect(0.04, 0, 1.11, 0.1) + rect(0.08, 0.1, 0.2, 0.68) + rect(0.95, 0.1, 1.07, 0.68))
        small("M", 0.575, 0.38, 0.44, fg, 1)
    elif name in ("walk",):
        w = 0.62
        add(fg, 0, _oct(0.34, 0.9, 0.09) + ribbon([(0.34, 0.76), (0.32, 0.42)], 0.16) + ribbon([(0.32, 0.44), (0.46, 0.24), (0.5, 0.0)], 0.09) +
            ribbon([(0.32, 0.44), (0.2, 0.22), (0.06, 0.04)], 0.09) + ribbon([(0.34, 0.72), (0.52, 0.5)], 0.06) + ribbon([(0.32, 0.72), (0.14, 0.5)], 0.06))
    elif name == "cycle":
        w = 1.6
        for cx in (0.34, 1.26):
            add(fg, 0, U.ring_tris(cx, 0.34, 0.27, 0.34, 18))
        add(fg, 1, ribbon([(0.34, 0.34), (0.56, 0.72), (1.1, 0.72), (0.78, 0.34), (0.34, 0.34)], 0.06) + ribbon([(0.78, 0.34), (0.52, 0.86)], 0.06) +
            ribbon([(1.26, 0.34), (1.06, 0.92), (1.26, 0.95)], 0.06) + rect(0.42, 0.84, 0.64, 0.9))
    elif name == "golf":
        w = 0.75
        add(fg, 0, rect(0.05, 0, 0.13, 1.0) + fan((0.13, 0.98), (0.13, 0.55), (0.72, 0.76)))
    elif name == "house":
        w = 1.1
        add(fg, 0, rect(0.04, 0, 1.06, 0.72) + fan((0, 0.72), (1.1, 0.72), (0.9, 0.98), (0.2, 0.98)))
        add(inv, 1, [t for k in range(4) for y in (0.1, 0.42) for t in rect(0.14 + k * 0.23, y, 0.26 + k * 0.23, y + 0.2)])
    elif name == "food":
        w = 0.8
        add(fg, 0, ribbon([(0.12, 0.02), (0.62, 0.95)], 0.1) + ribbon([(0.68, 0.02), (0.2, 0.9)], 0.1) + _oct(0.18, 0.86, 0.13, 10))
    elif name == "wc":
        w = 1.2
        small("WC", 0.6, 0.5, 0.62, fg, 0)
    elif name == "fuel":
        w = 0.85
        add(fg, 0, rect(0.08, 0, 0.6, 1.0) + ribbon([(0.6, 0.35), (0.76, 0.35), (0.76, 0.78), (0.64, 0.92)], 0.06))
        add(inv, 1, rect(0.18, 0.62, 0.5, 0.88))
    elif name in ("rose", "flower"):
        for k in range(5):
            a = math.radians(90 + 72 * k)
            add(fg, 0, _oct(0.5 + 0.26 * math.cos(a), 0.5 + 0.26 * math.sin(a), 0.2, 10))
        add(inv, 1, _oct(0.5, 0.5, 0.12, 10))
    elif name == "camera":
        w = 1.25
        add(fg, 0, rect(0.05, 0.12, 1.2, 0.76) + rect(0.42, 0.76, 0.82, 0.92))
        add(inv, 1, _oct(0.62, 0.44, 0.25))
        add(fg, 2, _oct(0.62, 0.44, 0.15))
    elif name in ("HAE", "Hb"):
        c = "red" if name == "HAE" else "blue"
        if bg == c[0]:
            add("white", 0, rect(-0.05, -0.05, 1.05, 1.05))
        add(c, 1, rect(0, 0, 1, 1))
        small("H", 0.5, 0.63, 0.56, "white")
        small("A&E" if name == "HAE" else "NO A&E", 0.5, 0.17, 0.2 if name == "HAE" else 0.14, "white")
    elif name == "noentry":
        add("red", 0, _oct(0.5, 0.5, 0.5, 28))
        add("white", 1, rect(0.12, 0.41, 0.88, 0.59))
    elif name in ("sq", "circ"):                    # diversion route symbols
        w = h = 0.62
        add("yellow", 0, rect(0, 0, w, h))
        if name == "sq":
            add("black", 1, rect(0.18, 0.18, 0.44, 0.44))
        else:
            add("black", 1, U.ring_tris(0.31, 0.31, 0.11, 0.18, 14))
    elif name == "low":
        w = 1.35
        tri = [(0, 0), (w, 0), (w / 2, 1.16)]
        c = (w / 2, 0.39)
        add("red", 0, [tuple(tri)])
        add("white", 1, [tuple((c[0] + (p[0] - c[0]) * 0.74, c[1] + (p[1] - c[1]) * 0.74) for p in tri)])
        small("14'6\"", w / 2, 0.27, 0.19, "black")
    elif name[0] in "hlw" and name[1:2].isdigit():
        add("red", 0, _oct(0.5, 0.5, 0.5, 28))
        add("white", 1, _oct(0.5, 0.5, 0.39, 28))
        if name[0] == "l":
            small(name[1:], 0.5, 0.42, 0.2, "black")
        else:
            small(name[1:] + ("m" if name[0] == "h" else ""), 0.5, 0.5, 0.24, "black")
        if name[0] == "h":
            add("black", 2, fan((0.41, 0.84), (0.59, 0.84), (0.5, 0.73)) + fan((0.41, 0.16), (0.5, 0.27), (0.59, 0.16)))
        S = H * 2.0
    elif name.startswith("cd"):                     # countdown markers: 1-3 diagonal bars
        n = int(name[2])
        w, h = 1.0, 2.0
        S = H * 2.2
        for k in range(n):
            y = 1.0 + (k - (n - 1) / 2) * 0.55
            add(fg, 0, fan((0.1, y - 0.42), (0.9, y + 0.12), (0.9, y + 0.36), (0.1, y - 0.18)))
    else:
        raise ValueError("unknown symbol " + name)
    return Block(w * S, h * S, [(m, l, [tuple((p[0] * S, p[1] * S) for p in t) for t in tr]) for m, l, tr in els])


# ------------------------------------------------------------------------------------------------- parsing
def split_top(s, sep):
    """Split on sep outside { }."""
    out, d, cur, i = [], 0, "", 0
    while i < len(s):
        if s[i] == "{":
            d += 1
        elif s[i] == "}":
            d -= 1
        if d == 0 and s.startswith(sep, i):
            out.append(cur)
            cur = ""
            i += len(sep)
            continue
        cur += s[i]
        i += 1
    return out + [cur]


def tokens(line):
    out, i = [], 0
    line = line.strip()
    while i < len(line):
        c = line[i]
        if c == " ":
            i += 1
        elif c == "{":
            d, j = 1, i + 1
            while d:
                d += {"{": 1, "}": -1}.get(line[j], 0)
                j += 1
            out.append(("patch", line[i + 1], line[i + 3:j - 1]))
            i = j
        elif c == ":" and ":" in line[i + 1:]:
            j = line.index(":", i + 1)
            out.append(("sym", line[i + 1:j]))
            i = j + 1
        else:
            j = i
            while j < len(line) and line[j] not in " {":
                j += 1
            out.append(("word", line[i:j]))
            i = j
    return out


ARROWS = {"^": 0, "<": -90, ">": 90, "7": -45, "9": 45, "1": -135}
ROUTE = re.compile(r"^\(?[AM]\d+\)?$")


def line_block(toks, H, bg, arrows=True):
    fg = "black" if bg == "w" else "white"
    parts = []
    for t in toks:
        if t[0] == "patch":
            parts.append(patch(t[1], t[2], H))
        elif t[0] == "sym":
            parts.append(symbol(t[1], H, bg))
        elif t[1] in "^<>" and arrows:
            parts.append(arrow(H, fg, ARROWS[t[1]]))
        else:
            parts.append(text(t[1], H, "yellow" if bg == "g" and ROUTE.match(t[1]) else fg))
    h = max(p.h for p in parts)
    gap = H * 0.62
    b = Block(sum(p.w for p in parts) + gap * (len(parts) - 1), h)
    x = 0
    for p in parts:
        b.put(p, x, (h - p.h) / 2)
        x += p.w + gap
    return b


def lines_block(body, H, bg, align="l"):
    """Body text ("/" = new line)."""
    rows = [tokens(r) for r in split_top(body, " / ") if r.strip()]
    fg = "black" if bg == "w" else "white"
    dist = (len(rows) > 2 and len(rows[0]) == 1 and rows[0][0][0] == "word" and ROUTE.match(rows[0][0][1]) and
            all(r[-1][0] == "word" and re.match(r"^[\d½¼]+\)?$", r[-1][1]) for r in rows[1:] if len(r) > 1))
    bl, nums = [], []
    for r in rows:
        if len(r) == 1 and r[0][0] == "word" and r[0][1] in ARROWS:
            a = arrow(H * 1.35, fg, ARROWS[r[0][1]])
            a.tag = "c"
            bl.append(a)
            nums.append(None)
        elif dist and len(r) > 1:
            bl.append(line_block(r[:-1], H, bg))
            nums.append(line_block(r[-1:], H, bg))
        else:
            bl.append(line_block(r, H, bg))
            if dist and len(bl) == 1:
                bl[-1].tag = "c"
            nums.append(None)
    W = max(b.w + (n.w + H * 1.6 if n else 0) for b, n in zip(bl, nums))
    gap = H * 0.62
    out = Block(W, sum(b.h for b in bl) + gap * (len(bl) - 1))
    y = out.h
    for b, n in zip(bl, nums):
        y -= b.h
        a = b.tag or align
        out.put(b, {"l": 0, "c": (W - b.w) / 2, "r": W - b.w}[a], y)
        if n:
            out.put(n, W - n.w, y)
        y -= gap
    return out


def patch(col, body, H):
    inner = lines_block(body, H, col)
    p = H * 0.42
    b = Block(inner.w + 2 * p, inner.h + 2 * p)
    b.els.append((MAT["w" if col != "w" else "k"], 0, rounded(0, 0, b.w, b.h, H * 0.2)))
    e = H * 0.09
    b.els.append((MAT[col], 1, rounded(e, e, b.w - e, b.h - e, H * 0.15)))
    b.put(inner, p, p, up=2)
    return b


def plate(content, H, bg, shape="P"):
    """Put content on a plate: border, background, and the pointed end + chevron of a flag."""
    pad = H * 0.75
    e = H * 0.13
    edge = MAT["k" if bg == "w" else "w"]
    h = content.h + 2 * pad
    if shape == "P":
        b = Block(content.w + 2 * pad, h)
        b.els = [(edge, 0, rounded(0, 0, b.w, h, H * 0.35)), (MAT[bg], 1, rounded(e, e, b.w - e, h - e, H * 0.3))]
        b.put(content, pad, pad, up=2)
        return b
    finger = shape[0] == "F"
    right = shape[-1] in "Rr"
    tip = h * 0.5 if finger else h * 0.36
    chev = 0.0 if finger else H * 0.55 + tip * 0.35
    w = content.w + 2 * pad + chev + tip * 0.75
    b = Block(w, h)

    def pent(i):
        k = i * 0.6
        return [(tip + k * 0.3, i), (w - i, i), (w - i, h - i), (tip + k * 0.3, h - i), (i * 1.4, h / 2)]
    els = [(edge, 0, U.poly_tris(pent(0))), (MAT[bg], 1, U.poly_tris(pent(e)))]
    if not finger:
        c = H * 0.62
        x = e * 1.4 + c * 0.75
        els.append((edge, 2, ribbon([(x + tip, h - e * 2.4), (x + tip * 0.06, h / 2), (x + tip, e * 2.4)], c)))
    if right:
        els = [(m, l, [tuple((w - p[0], p[1]) for p in reversed(t)) for t in tr]) for m, l, tr in els]
    b.els = els
    b.put(content, pad if right else w - pad - content.w, pad, up=3)
    return b


def panel(body, H, bg):
    fg = "black" if bg == "w" else "white"
    title = None
    m = re.match(r"\s*#(.+?)#\s*", body)
    if m:
        title, body = m.group(1), body[m.end():]
    cols = split_top(body, "||")
    if len(cols) > 1:
        bs = [lines_block(c, H, bg, "c") for c in cols]
        h = max(b.h for b in bs)
        g = H * 1.6
        out = Block(sum(b.w for b in bs) + g * (len(bs) - 1), h)
        x = 0
        for i, b in enumerate(bs):
            out.put(b, x, h - b.h if i == 0 else h - b.h)
            x += b.w
            if i < len(bs) - 1:
                out.els.append((fg, 0, [t for k in range(max(1, int(h / (H * 0.9))))
                                        for t in rect(x + g / 2 - H * 0.06, k * H * 0.9, x + g / 2 + H * 0.06, k * H * 0.9 + H * 0.5)]))
            x += g
    else:
        rows = []
        for r in split_top(body, " / -- / "):
            r = r.strip()
            a, rest = (ARROWS.get(r[0]) if len(r) > 1 and r[1] == " " else None), r
            if a is not None and split_top(r, " / ")[0].strip() != r[0]:
                rest = r[2:]
            else:
                a = None
            b = lines_block(rest, H, bg)
            if a is not None:
                ar = arrow(H * 1.2, fg, a)
                q = Block(b.w + ar.w + H * 0.8, max(b.h, ar.h))
                lft = a not in (90, 45)
                q.put(ar, 0 if lft else q.w - ar.w, (q.h - ar.h) / 2)
                q.put(b, q.w - b.w if lft else 0, (q.h - b.h) / 2)
                b = q
            rows.append(b)
        g = H * 1.2
        out = Block(max(b.w for b in rows), sum(b.h for b in rows) + g * (len(rows) - 1))
        y = out.h
        for i, b in enumerate(rows):
            y -= b.h
            out.put(b, 0, y)
            if i < len(rows) - 1:
                out.els.append((fg, 0, rect(-H * 0.6, y - g / 2 - H * 0.05, out.w + H * 0.6, y - g / 2 + H * 0.05)))
            y -= g
    return add_title(out, title, H, fg)


def add_title(b, title, H, fg):
    if not title:
        return b
    t = text(title, H * 0.95, fg)
    w = max(b.w, t.w)
    out = Block(w, b.h + t.h + H * 1.5)
    out.put(b, (w - b.w) / 2, 0)
    out.put(t, (w - t.w) / 2, out.h - t.h)
    out.els.append((fg, 0, rect(-H * 0.6, b.h + H * 0.7, w + H * 0.6, b.h + H * 0.8)))
    return out


def map_sign(kind, body, H, bg):
    fg = "black" if bg == "w" else "white"
    title = dist = None
    m = re.match(r"\s*#(.+?)#\s*", body)
    if m:
        title, body = m.group(1), body[m.end():]
    if "*" in body:
        body, dist = body.rsplit("*", 1)
    arms = []
    for part in split_top(body, " ; "):
        m = re.match(r"\s*(-?\d+)([gwbnk]?)=(.*)$", part.strip())
        lab = m.group(3).strip()
        blk = None if not lab else (patch(m.group(2), lab, H) if m.group(2) else lines_block(lab, H, bg))
        arms.append((int(m.group(1)), blk))
    lab = {a: b for a, b in arms}
    T = H * 0.95                                       # width of the route arms
    g = H * 0.7
    els = []

    def arm(a, r0, r1, w=T, point=True):
        d = (math.sin(math.radians(a)), math.cos(math.radians(a)))
        n = (-d[1], d[0])
        q = [(d[0] * r0 + n[0] * s, d[1] * r0 + n[1] * s) for s in (-w / 2, w / 2)]
        e = [(d[0] * r1 + n[0] * s, d[1] * r1 + n[1] * s) for s in (w / 2, -w / 2)]
        t = U.poly_tris([q[0], q[1], e[0], e[1]])
        if point:
            t += [(e[1], e[0], (d[0] * (r1 + w * 0.6), d[1] * (r1 + w * 0.6)))]
        return t
    pos = []                                           # (block, x, y) lower-left corners, map centre = (0, 0)
    if kind == "S":
        ex = next(a for a in lab if a)
        side = 1 if ex > 0 else -1
        up, lo = lab.get(0), lab[ex]
        L = H * 3.6
        top = max(up.h if up else 0, L * 1.15)
        low = lo.h + g + H * 0.4
        els.append((fg, 0, U.quad_tris((-T * 0.6, -low), (T * 0.6, -low), (T * 0.6, top - T * 0.7), (-T * 0.6, top - T * 0.7)) +
                    [((-T * 0.6, top - T * 0.7), (T * 0.6, top - T * 0.7), (0, top))]))
        a = side * 50
        d = (math.sin(math.radians(a)), math.cos(math.radians(a)))
        y0 = -H * 0.8
        tris = arm(a, 0, L * 0.75, T * 0.9)
        els.append((fg, 0, [tuple((p[0], p[1] + y0) for p in t) for t in tris]))
        off = T * 0.6 + g
        xl = max(d[0] * side * L * 0.75 + T * 1.2, off)
        if up:
            pos.append((up, xl if side > 0 else -xl - up.w, top - up.h))
        pos.append((lo, off if side > 0 else -off - lo.w, -low))
    else:
        R = H * 1.45 if kind == "R" else 0.0
        reach = R + H * 1.9
        r0 = R * 0.9
        if kind == "R":                                # ring open at the lower left, as on real signs
            pts = [(R * math.cos(math.radians(k)), R * math.sin(math.radians(k))) for k in range(-90, 226, 21)]
            els.append((fg, 0, ribbon(pts, H * 0.62)))
        wide = max([b.w for a, b in arms if b and abs(a) >= 60] + [0])
        down = max([b.h for a, b in arms if b and abs(a) >= 60] + [H]) + H * 1.6
        els.append((fg, 0, arm(180, r0, max(down, reach), T, False)))
        top0 = lab.get(0)
        for a, b in arms:
            r1 = reach
            if abs(a) == 90:
                r1 = max(reach, min(wide + g, H * 9))
            els.append((fg, 0, arm(a, r0, r1)))
            if b is None:
                continue
            tx, ty = math.sin(math.radians(a)) * r1, math.cos(math.radians(a)) * r1
            s = 1 if a > 0 else -1
            if a == 0:
                y = reach + T + g * 0.6
                if any(0 < abs(k) < 60 for k in lab):
                    y += H * 0.6
                pos.append((b, -b.w / 2, y))
            elif abs(a) < 60:                          # beside the ahead label, over its own arm
                x = max(top0.w / 2 + H * 1.5 if top0 else H * 0.5, H * 0.5)
                y = ty + T + g * 0.6
                if top0 or kind == "J":
                    x = max(abs(tx) + T, x) if not top0 else x
                    y = ty + T if top0 else ty - b.h / 2
                pos.append((b, x if s > 0 else -x - b.w, y))
            elif abs(a) > 90:
                x, y = abs(tx) + T, ty - b.h
                pos.append((b, x if s > 0 else -x - b.w, y))
            elif b.h < H * 2.6 and b.w < H * 2.6 and abs(a) == 90 and len(b.els) == 2:      # lone no-entry sign on the arm end
                pos.append((b, tx + T if s > 0 else tx - T - b.w, ty - b.h / 2))
            else:
                y = (-T / 2 if abs(a) == 90 else ty * 0 - H * 0.2) - g
                x = T / 2 + g
                if y > -R - H * 0.4:
                    pass
                if kind == "R":                        # keep clear of the ring
                    x = max(x, R + H * 0.75) if b.h < R * 1.2 else x
                    y = min(y, -R * 0.35 - g) if x > R else -R - H * 0.6
                pos.append((b, x if s > 0 else -x - b.w, y - b.h))
    if dist:
        t = text(dist.strip().split()[0], H, fg)
        t2 = text(dist.strip().split()[1], H, fg)
        d = Block(t.w + t2.w + H * 0.4, H)
        d.put(t, 0, 0)
        d.put(t2, t.w + H * 0.4, 0)
        y = min([p[2] for p in pos] + [0])
        pos.append((d, -T - g - d.w, y - d.h - g))
        els.append((fg, 0, rect(-T * 0.6, y - d.h - g, T * 0.6, y + H)))
    out = Block(0, 0, els)
    for b, x, y in pos:
        out.put(b, x, y, up=1)
    x0, x1, y0, y1 = U.face_size(out.els)
    b = Block(x1 - x0, y1 - y0)
    b.put(out, -x0, -y0)
    return add_title(b, title, H, fg)


def one_plate(s, H):
    s = s.strip()
    shape, rest = s[0], s[1:]
    if shape == "F":
        side, body = rest[0], rest[1:]
        return plate(lines_block(body, H * 0.8, "w"), H * 0.8, "w", "F" + side), side
    bg = {"G": "g"}.get(rest[0], rest[0])
    body = rest[1:].strip()
    if shape in "LR":
        return plate(lines_block(body, H, bg), H, bg, shape), None
    if shape == "P":
        return plate(panel(body, H, bg), H, bg), None
    if shape == "M":
        return plate(map_sign(body[0], body[1:], H, bg), H, bg), None
    raise ValueError("bad spec " + s)


def face(spec, H=0.12):
    """Sign face (uk_signs shape list, origin at the plate centre) of a whole stack of plates."""
    bl = [one_plate(s, H) for s in split_top(spec, " && ")]
    W = max(b.w for b, _ in bl)
    out, y = Block(W, 0), 0.0
    for b, side in reversed(bl):
        x = -b.w / 2 if side is None else (-b.w if side == "l" else 0.0)
        out.put(b, x, y)
        y += b.h + 0.03
    els = []
    for m, l, tr in out.els:
        els.append((m, l, [t if (t[1][0] - t[0][0]) * (t[2][1] - t[0][1]) - (t[1][1] - t[0][1]) * (t[2][0] - t[0][0]) >= 0
                           else (t[0], t[2], t[1]) for t in tr]))
    return els


def load():
    p = os.path.join(HERE, "data", "direction_signs.json")
    return json.load(open(p, encoding="utf-8"))["signs"] if os.path.exists(p) else []


def letter_height(mph):
    """Capital height (m) for the traffic speed: Traffic Signs Manual ch. 7 x-heights (75 mm in 30 mph streets up to
    250 mm on 70 mph dual carriageways) times 1.4."""
    return 0.105 if mph <= 30 else 0.14 if mph <= 40 else 0.175 if mph <= 50 else 0.2 if mph <= 60 else 0.28


EMBEDDED = (("noentry", ("noentry", "regulatory--no-entry")), ("P", ("information--parking",)),
            ("low", ("warning--height", "regulatory--height-limit")), ("h", ("regulatory--height-limit",)),
            ("l", ("regulatory--length-limit",)), ("w", ("regulatory--weight-limit", "regulatory--maximum-weight")))


def drop_embedded(queue, stats):
    """A no-entry, height limit or P symbol printed on a direction sign is also detected as a sign of its own: take
    photographed signs out of the queue that match a symbol of a direction sign at the same spot, facing the same way."""
    out = set()
    for e in load():
        kinds = tuple(k for n in re.findall(r":([^: ]+):", e["spec"]) for key, ks in EMBEDDED
                      if n == key or (key in "hlw" and n[0] == key and n[1:2].isdigit()) for k in ks)
        if not kinds:
            continue
        a = math.radians(e["dir"])
        for i, s in enumerate(queue):
            if s.get("kind") and s["kind"].startswith(kinds) and s["nx"] * math.sin(a) + s["ny"] * math.cos(a) > 0.7 and \
                    min(math.dist((s["x"], s["y"]), q) for q in ((e["x"], e["y"]), e.get("raw", (e["x"], e["y"])))) < 8 and \
                    not s.get("rank") == 5:             # rank 5: placed by rule, not from a detection
                out.add(i)
    stats["signs_were_symbols_on_direction_signs"] += len(out)
    queue[:] = [s for i, s in enumerate(queue) if i not in out]


_SIGHT = {}                    # 10 m cell -> [(x, y, nx, ny, half width)] of the placed signs


def _see(x, y, nx, ny, hw):
    for k in range(0, 31, 5):
        for s in (-1, 0, 1):
            cell = (int((x + nx * k - ny * s * (hw + 2)) // 10), int((y + ny * k + nx * s * (hw + 2)) // 10))
            if (x, y, nx, ny, hw) not in _SIGHT.setdefault(cell, []):
                _SIGHT[cell].append((x, y, nx, ny, hw))


def in_sight(x, y, pad=0.4, reach=14.0):
    """True if something at (x, y) would stand right in front of a direction sign."""
    for sx, sy, nx, ny, hw in _SIGHT.get((int(x // 10), int(y // 10)), ()):
        dx, dy = x - sx, y - sy
        if -0.6 < dx * nx + dy * ny < reach and abs(dy * nx - dx * ny) < hw + pad:
            return True
    return False


def place(ctx, idx, sign):
    """Put every sign where it was photographed. A plate must clear the carriageways over its whole width and must not
    hang through another sign, so the position (good to a few metres) is nudged sideways first, then along the road.
    sign = uk_road.sign; called after flush_signs, when all other signs have their final positions."""
    st = ctx.stats
    posts = [(a, b) for a, b, _, _ in ctx.sign_log]
    for e in load():
        x, y = e["x"], e["y"]
        if not ctx.inb(x, y):
            continue
        if ctx.overrides_erased(x, y):
            st["override_erased_signs"] += 1
            continue
        a = math.radians(e["dir"])
        nx, ny = math.sin(a), math.cos(a)
        # the road the sign speaks to: nearest carriageway it faces along
        hit = idx.nearest(x, y, maxd=25.0)
        p = hit[1] if hit else None
        mph = p.mph if p is not None else 30
        H = letter_height(mph)
        if e["spec"][0] == "F" or (mph <= 60 and e["spec"][:2] in ("LG", "RG")):
            H = min(H, 0.12)
        f = face(e["spec"], H)
        x0, x1, y0, y1 = U.face_size(f)
        W = x1 - x0
        if W > 4.6:                                    # nothing wider than the largest plates on the A21
            f = face(e["spec"], H * 4.6 / W)
            x0, x1, y0, y1 = U.face_size(f)
            W = x1 - x0
        rx, ry = -ny, nx                               # viewer's right

        def bad(px, py):
            n = max(2, int(W / 0.6) + 1)
            for k in range(n + 1):
                t = x0 + W * k / n
                if ctx.carriage.inside(px + rx * t, py + ry * t, 0.3):
                    return True
            if ctx.mask_at(ctx.bld, px, py):
                return True
            for a_, b_ in posts:
                dx, dy = a_ - px, b_ - py
                if abs(dx * nx + dy * ny) < 0.9 and x0 - 0.45 < dx * rx + dy * ry < x1 + 0.45:
                    return True
            return False
        best = None
        for along in (0, 1.5, -1.5, 3, -3, 5, -5, 7.5, -7.5, 10, -10):
            for k in range(0, 25):
                for s_ in ((1, -1) if k else (1,)):
                    d = 0.4 * k * s_
                    c = abs(d) + abs(along) * 1.2 + (0.3 if d > 0 else 0.0)      # left of the traffic if equal
                    if best is not None and c >= best[0]:
                        continue
                    px, py = x + rx * d + nx * along, y + ry * d + ny * along
                    if not bad(px, py):
                        best = (c, px, py)
        if best is None:
            st["direction_signs_no_room"] += 1
            continue
        px, py = best[1], best[2]
        two = W * 0.3 if W > 1.5 and e["spec"][0] != "F" else 0.0
        if sign(ctx, f, px, py, ctx.hs(px, py), nx, ny, bottom=2.1 if ctx.urban(px, py) else 1.5, keep=True,
                kind="direction", posts=two, origin="direction_signs.py place") is not None:
            posts.append((px, py))
            _see(px, py, nx, ny, W / 2)
            st["direction_signs"] += 1
            if best[0] > 6:
                st["direction_signs_moved_over_6m"] += 1
