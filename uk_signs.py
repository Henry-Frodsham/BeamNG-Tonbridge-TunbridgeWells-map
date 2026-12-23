"""UK traffic sign and road marking geometry (TSRGD 2016 shapes), as plain triangles.

Everything is built from flat-coloured polygons so only tinted vanilla materials are needed:
  * a stroke font (digits + capitals) for sign legends and carriageway text (SLOW, KEEP CLEAR, BUS STOP, 30 ...)
  * carriageway glyphs: lane arrows, give-way triangle, hump triangles, roundels
  * sign faces: speed limits, national speed limit, give way, stop, no entry, blue mandatory arrows, one way,
    no left/right turn, no stopping, warning triangles with common symbols, zone signs, parking, dead end ...

Shape element format: (material_key, layer, [((x, y), (x, y), (x, y)), ...]); x right, y up (sign faces) or
x across-to-the-right, y along the direction of travel (carriageway glyphs). Units: metres.
"""
import math

# --------------------------------------------------------------------------------------------- stroke font
# 4 x 7 grid, polylines
FONT = {
    "0": [[(1, 0), (3, 0), (4, 1), (4, 6), (3, 7), (1, 7), (0, 6), (0, 1), (1, 0)]],
    "1": [[(1.0, 5.6), (2.4, 7), (2.4, 0)]],
    "2": [[(0, 6), (1, 7), (3, 7), (4, 6), (4, 4.6), (0, 0), (4, 0)]],
    "3": [[(0, 6.2), (1, 7), (3, 7), (4, 6), (4, 4.6), (3, 3.7), (1.5, 3.7)],
          [(3, 3.7), (4, 2.8), (4, 1), (3, 0), (1, 0), (0, 0.8)]],
    "4": [[(3, 0), (3, 7), (0, 2), (4, 2)]],
    "5": [[(4, 7), (0.4, 7), (0, 3.8), (1, 4.4), (3, 4.4), (4, 3.4), (4, 1), (3, 0), (1, 0), (0, 0.8)]],
    "6": [[(3.6, 6.6), (2.6, 7), (1, 7), (0, 5.6), (0, 1), (1, 0), (3, 0), (4, 1), (4, 3), (3, 4), (1, 4), (0, 3)]],
    "7": [[(0, 7), (4, 7), (1.5, 0)]],
    "8": [[(1, 3.8), (0, 4.8), (0, 6), (1, 7), (3, 7), (4, 6), (4, 4.8), (3, 3.8), (1, 3.8), (0, 2.8), (0, 1), (1, 0),
           (3, 0), (4, 1), (4, 2.8), (3, 3.8)]],
    "9": [[(0.4, 0.4), (1.4, 0), (3, 0), (4, 1.4), (4, 6), (3, 7), (1, 7), (0, 6), (0, 4), (1, 3), (3, 3), (4, 4)]],
    "A": [[(0, 0), (2, 7), (4, 0)], [(0.8, 2.6), (3.2, 2.6)]],
    "B": [[(0, 0), (0, 7), (3, 7), (4, 6), (4, 4.6), (3, 3.7), (0, 3.7)], [(3, 3.7), (4, 2.8), (4, 1), (3, 0), (0, 0)]],
    "C": [[(4, 6), (3, 7), (1, 7), (0, 6), (0, 1), (1, 0), (3, 0), (4, 1)]],
    "D": [[(0, 0), (0, 7), (2.5, 7), (4, 5.5), (4, 1.5), (2.5, 0), (0, 0)]],
    "E": [[(4, 7), (0, 7), (0, 0), (4, 0)], [(0, 3.6), (3, 3.6)]],
    "F": [[(4, 7), (0, 7), (0, 0)], [(0, 3.6), (3, 3.6)]],
    "G": [[(4, 6), (3, 7), (1, 7), (0, 6), (0, 1), (1, 0), (3, 0), (4, 1), (4, 3), (2.2, 3)]],
    "H": [[(0, 0), (0, 7)], [(4, 0), (4, 7)], [(0, 3.6), (4, 3.6)]],
    "I": [[(2, 0), (2, 7)]],
    "K": [[(0, 0), (0, 7)], [(4, 7), (0, 2.6)], [(1.3, 3.8), (4, 0)]],
    "L": [[(0, 7), (0, 0), (4, 0)]],
    "M": [[(0, 0), (0, 7), (2, 3), (4, 7), (4, 0)]],
    "N": [[(0, 0), (0, 7), (4, 0), (4, 7)]],
    "O": [[(1, 0), (3, 0), (4, 1), (4, 6), (3, 7), (1, 7), (0, 6), (0, 1), (1, 0)]],
    "P": [[(0, 0), (0, 7), (3, 7), (4, 6), (4, 4.4), (3, 3.4), (0, 3.4)]],
    "R": [[(0, 0), (0, 7), (3, 7), (4, 6), (4, 4.4), (3, 3.4), (0, 3.4)], [(2, 3.4), (4, 0)]],
    "S": [[(4, 6), (3, 7), (1, 7), (0, 6), (0, 4.6), (1, 3.7), (3, 3.4), (4, 2.4), (4, 1), (3, 0), (1, 0), (0, 1)]],
    "T": [[(0, 7), (4, 7)], [(2, 7), (2, 0)]],
    "U": [[(0, 7), (0, 1), (1, 0), (3, 0), (4, 1), (4, 7)]],
    "V": [[(0, 7), (2, 0), (4, 7)]],
    "W": [[(0, 7), (1, 0), (2, 4), (3, 0), (4, 7)]],
    "X": [[(0, 0), (4, 7)], [(0, 7), (4, 0)]],
    "Y": [[(0, 7), (2, 3.5), (4, 7)], [(2, 3.5), (2, 0)]],
    "Z": [[(0, 7), (4, 7), (0, 0), (4, 0)]],
    " ": [],
    "'": [[(2, 7), (2, 5)]],
    '"': [[(1.2, 7), (1.2, 5)], [(2.8, 7), (2.8, 5)]],
    ".": [[(1.8, 0), (2.2, 0)]],
    "-": [[(0.6, 3.5), (3.4, 3.5)]],
}


def quad_tris(a, b, c, d):
    return [(a, b, c), (a, c, d)]


def thick(poly, w):
    """Triangles for a polyline of width w (flat ends, square joints filled)."""
    out = []
    h = w / 2
    for (ax, ay), (bx, by) in zip(poly, poly[1:]):
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy)
        if L < 1e-9:
            continue
        nx, ny = -dy / L * h, dx / L * h
        ex, ey = dx / L * h * 0.0, dy / L * h * 0.0
        out += quad_tris((ax - nx - ex, ay - ny - ey), (bx - nx + ex, by - ny + ey), (bx + nx + ex, by + ny + ey),
                         (ax + nx - ex, ay + ny - ey))
    for (x, y) in poly[1:-1]:                     # joints
        out += disc_tris(x, y, h, 8)
    return out


def disc_tris(cx, cy, r, n=32):
    pts = [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n)) for k in range(n)]
    return [((cx, cy), pts[k], pts[(k + 1) % n]) for k in range(n)]


def ring_tris(cx, cy, r0, r1, n=40):
    out = []
    for k in range(n):
        a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
        p = [(cx + r * math.cos(a), cy + r * math.sin(a)) for r, a in ((r0, a0), (r1, a0), (r1, a1), (r0, a1))]
        out += quad_tris(*p)
    return out


def poly_tris(pts):
    """Convex polygon fan."""
    return [(pts[0], pts[k], pts[k + 1]) for k in range(1, len(pts) - 1)]


def text_tris(text, char_h, char_w=None, stroke=None, gap=None, cx=0.0, cy=0.0):
    """Centred text: char_h tall, characters char_w wide (default 4/7 of the height)."""
    char_w = char_w if char_w is not None else char_h * 4 / 7
    stroke = stroke if stroke is not None else char_h * 0.13
    gap = gap if gap is not None else char_w * 0.35
    sx, sy = (char_w - stroke) / 4.0, (char_h - stroke) / 7.0
    total = len(text) * char_w + (len(text) - 1) * gap
    x0 = cx - total / 2 + stroke / 2
    y0 = cy - char_h / 2 + stroke / 2
    out = []
    for i, ch in enumerate(text):
        for line in FONT.get(ch, []):
            pts = [(x0 + i * (char_w + gap) + px * sx, y0 + py * sy) for px, py in line]
            out += thick(pts, stroke)
    return out


def subdivide(tris, maxlen):
    """Split triangles until no edge is longer than maxlen (so ground glyphs follow the terrain)."""
    out = []
    stack = list(tris)
    while stack:
        a, b, c = stack.pop()
        e = [(math.dist(a, b), 0), (math.dist(b, c), 1), (math.dist(c, a), 2)]
        L, k = max(e)
        if L <= maxlen:
            out.append((a, b, c))
            continue
        if k == 0:
            m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            stack += [(a, m, c), (m, b, c)]
        elif k == 1:
            m = ((b[0] + c[0]) / 2, (b[1] + c[1]) / 2)
            stack += [(a, b, m), (a, m, c)]
        else:
            m = ((c[0] + a[0]) / 2, (c[1] + a[1]) / 2)
            stack += [(a, b, m), (m, b, c)]
    return out


# --------------------------------------------------------------------------------------------- carriageway glyphs
# local frame: x across the lane (to the driver's right), y along the direction of travel (0 = nearest the driver)
def arrow_glyph(kind, length=4.5, w=0.6):
    """TSRGD 1038/1039-style elongated lane arrows. kind: straight, left, right, left_straight, right_straight."""
    sh = w * 0.25                    # shaft width
    head = length * 0.28
    out = []

    def ahead(x0=0.0, y_end=length):
        y_base = y_end - head
        r = quad_tris((x0 - sh / 2, 0), (x0 + sh / 2, 0), (x0 + sh / 2, y_base), (x0 - sh / 2, y_base))
        r += [((x0 - w / 2, y_base), (x0 + w / 2, y_base), (x0, y_end))]
        return r

    def turn(sgn):                   # sgn -1 left, +1 right
        y_k = length * 0.48
        r = quad_tris((-sh / 2, 0), (sh / 2, 0), (sh / 2, y_k), (-sh / 2, y_k))
        tip = (sgn * w * 1.25, length * 0.86)
        base = (sgn * w * 0.55, length * 0.66)
        dx, dy = base[0] - 0.0, base[1] - y_k
        L = math.hypot(dx, dy)
        nx, ny = -dy / L * sh / 2, dx / L * sh / 2
        r += quad_tris((-nx, y_k - ny), (nx, y_k + ny), (base[0] + nx, base[1] + ny), (base[0] - nx, base[1] - ny))
        r += disc_tris(0, y_k, sh / 2, 8)
        ux, uy = (tip[0] - base[0]), (tip[1] - base[1])
        L2 = math.hypot(ux, uy)
        px, py = -uy / L2 * w * 0.45, ux / L2 * w * 0.45
        hb = (base[0] - ux * 0.15, base[1] - uy * 0.15)
        r += [((hb[0] - px, hb[1] - py), (hb[0] + px, hb[1] + py), tip)]
        return r
    if kind == "straight":
        out += ahead()
    elif kind in ("left", "right"):
        out += turn(-1 if kind == "left" else 1)
    elif kind in ("left_straight", "right_straight"):
        out += ahead()
        t = turn(-1 if kind.startswith("left") else 1)
        out += t[6:]                 # the side branch only (shaft shared)
    return out


def giveway_triangle(length=2.8, width=0.9, line=0.15):
    """Diagram 1023: elongated outline triangle, apex towards the approaching driver (y=0)."""
    apex, bl, br = (0.0, 0.0), (-width / 2, length), (width / 2, length)
    return thick([apex, bl, br, apex], line) + disc_tris(0, 0, line / 2, 8)


def hump_triangles(width, n=None, size=0.9):
    """Diagram 1062: white triangles on the approach slope of a road hump, pointing in the direction of travel."""
    n = n or max(1, int(width // 1.6))
    out = []
    for k in range(n):
        cx = -width / 2 + (k + 0.5) * width / n
        out.append(((cx - size * 0.35, 0.0), (cx + size * 0.35, 0.0), (cx, size)))
    return out


def roundel_text(txt, h=1.6):
    """Carriageway speed roundel (1065): elongated ring with the number inside."""
    out = []
    n = 40
    rx, ry = h * 0.42, h * 0.75
    for k in range(n):
        a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
        p = [(r * rx * math.cos(a), h / 2 + r * ry * math.sin(a)) for r, a in ((0.88, a0), (1.0, a0), (1.0, a1), (0.88, a1))]
        out += quad_tris(*p)
    out += text_tris(txt, h * 0.55, char_w=h * 0.2, stroke=h * 0.06, cx=0, cy=h / 2)
    return out


def ground_text(txt, h=1.6, w=None):
    """Elongated carriageway legend read by the approaching driver (letters stand along y)."""
    w = w or h * 0.3
    return text_tris(txt, h, char_w=w, stroke=h * 0.08, gap=w * 0.3, cx=0.0, cy=h / 2)


def zigzag(length=16.0, n=8, amp=0.25):
    pts = []
    for k in range(n * 2 + 1):
        pts.append(((amp if k % 2 else -amp) * 0.5, length * k / (n * 2)))
    return pts


# --------------------------------------------------------------------------------------------- sign faces
# sign-face frame: x to the viewer's right, y up, origin at the plate centre
def _circle_pts(r, n=36, cx=0.0, cy=0.0):
    return [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n)) for k in range(n)]


def _arrow_up(length, w, cx=0.0, cy=0.0, ang=0.0):
    """Mandatory-sign arrow (shaft + head) pointing at angle ang (0 = up)."""
    sh = w * 0.32
    hl = length * 0.42
    base = [(-sh / 2, -length / 2), (sh / 2, -length / 2), (sh / 2, length / 2 - hl), (-sh / 2, length / 2 - hl)]
    head = [(-w / 2, length / 2 - hl), (w / 2, length / 2 - hl), (0, length / 2)]
    c, s = math.cos(ang), math.sin(ang)

    def tr(p):
        return (cx + p[0] * c - p[1] * s, cy + p[0] * s + p[1] * c)
    return poly_tris([tr(p) for p in base]) + [tuple(tr(p) for p in head)]


def sign_speed(n, d=0.6):
    r = d / 2
    return [("white", 0, poly_tris(_circle_pts(r))), ("red", 1, ring_tris(0, 0, r * 0.8, r)),
            ("black", 2, text_tris(str(n), d * 0.38, char_w=d * (0.2 if n >= 10 else 0.22), stroke=d * 0.055))]


def sign_nsl(d=0.6):
    r = d / 2
    bar = [(-r * 0.62, r * 0.32), (-r * 0.32, r * 0.62), (r * 0.62, -r * 0.32), (r * 0.32, -r * 0.62)]
    return [("white", 0, poly_tris(_circle_pts(r))), ("black", 1, ring_tris(0, 0, r * 0.94, r)),
            ("black", 2, poly_tris(bar))]


def sign_zone(n, w=0.6):
    h = w * 1.45
    rect = [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]
    out = [("white", 0, poly_tris(rect)), ("black", 1, ring_tris_rect(w, h, w * 0.03))]
    r = w * 0.36
    out += [("red", 2, ring_tris(0, h * 0.14, r * 0.8, r)),
            ("black", 2, text_tris(str(n), r * 0.75, char_w=r * 0.38, stroke=r * 0.11, cy=h * 0.14)),
            ("black", 2, text_tris("ZONE", w * 0.16, char_w=w * 0.13, stroke=w * 0.025, cy=-h * 0.3))]
    return out


def ring_tris_rect(w, h, t):
    out = []
    for (x0, y0, x1, y1) in ((-w / 2, h / 2 - t, w / 2, h / 2), (-w / 2, -h / 2, w / 2, -h / 2 + t),
                             (-w / 2, -h / 2, -w / 2 + t, h / 2), (w / 2 - t, -h / 2, w / 2, h / 2)):
        out += quad_tris((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    return out


def sign_giveway(s=0.75):
    """Diagram 602: inverted red-bordered triangle, GIVE WAY."""
    h = s * math.sqrt(3) / 2
    tri = [(-s / 2, h / 3), (s / 2, h / 3), (0, -2 * h / 3)]
    k = 0.72
    inner = [(p[0] * k, p[1] * k) for p in tri]
    out = [("red", 0, [tuple(tri)]), ("white", 1, [tuple(inner)])]
    out += [("black", 2, text_tris("GIVE", s * 0.105, char_w=s * 0.072, stroke=s * 0.02, gap=s * 0.018, cy=h * 0.13)),
            ("black", 2, text_tris("WAY", s * 0.105, char_w=s * 0.072, stroke=s * 0.02, gap=s * 0.018, cy=-h * 0.05))]
    return out


def sign_stop(s=0.75):
    r = s / 2 / math.cos(math.pi / 8)
    pts = [(r * math.cos(math.pi / 8 + k * math.pi / 4), r * math.sin(math.pi / 8 + k * math.pi / 4)) for k in range(8)]
    inner = [(p[0] * 0.92, p[1] * 0.92) for p in pts]
    return [("white", 0, poly_tris(pts)), ("red", 1, poly_tris(inner)),
            ("white", 2, text_tris("STOP", s * 0.26, char_w=s * 0.16, stroke=s * 0.045))]


def sign_no_entry(d=0.6):
    r = d / 2
    return [("red", 0, poly_tris(_circle_pts(r))),
            ("white", 1, quad_tris((-r * 0.72, -r * 0.16), (r * 0.72, -r * 0.16), (r * 0.72, r * 0.16), (-r * 0.72, r * 0.16)))]


def sign_blue_arrow(kind, d=0.6):
    """Mandatory: keep_left/keep_right (diagonal down), turn_left/turn_right/ahead, turn_left_ahead."""
    r = d / 2
    ang = {"keep_left": math.radians(135), "keep_right": math.radians(-135), "turn_left": math.radians(90),
           "turn_right": math.radians(-90), "ahead": 0.0}.get(kind, 0.0)
    return [("blue", 0, poly_tris(_circle_pts(r))), ("white", 1, ring_tris(0, 0, r * 0.95, r)),
            ("white", 2, _arrow_up(d * 0.62, d * 0.42, ang=ang))]


def sign_one_way(d=0.6, ang=0.0):
    w, h = d * 0.8, d * 0.8
    rect = [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]
    return [("blue", 0, poly_tris(rect)), ("white", 2, _arrow_up(h * 0.7, w * 0.45, ang=ang))]


def sign_no_turn(side, d=0.6):
    r = d / 2
    sgn = -1 if side == "left" else 1
    # bent arrow: up then sideways
    out = [("white", 0, poly_tris(_circle_pts(r))), ("red", 1, ring_tris(0, 0, r * 0.8, r))]
    sh = d * 0.07
    arr = quad_tris((-sh, -r * 0.55), (sh, -r * 0.55), (sh, r * 0.15), (-sh, r * 0.15))
    arr += quad_tris((-sh * sgn, r * 0.15 - sh), (sgn * r * 0.3, r * 0.15 - sh), (sgn * r * 0.3, r * 0.15 + sh), (-sh * sgn, r * 0.15 + sh))
    arr += [((sgn * r * 0.3, r * 0.15 + sh * 2.6), (sgn * r * 0.3, r * 0.15 - sh * 2.6), (sgn * r * 0.55, r * 0.15))]
    out.append(("black", 2, arr))
    bar = [(-r * 0.62, -r * 0.5), (-r * 0.5, -r * 0.62), (r * 0.62, r * 0.5), (r * 0.5, r * 0.62)]
    out.append(("red", 3, poly_tris(bar)))
    return out


def sign_no_stopping(d=0.6):
    r = d / 2
    out = [("blue", 0, poly_tris(_circle_pts(r))), ("red", 1, ring_tris(0, 0, r * 0.8, r))]
    for a in (45, -45):
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        L, t = r * 0.8, r * 0.13
        p = [(-L, -t), (L, -t), (L, t), (-L, t)]
        out.append(("red", 2, poly_tris([(x * c - y * s, x * s + y * c) for x, y in p])))
    return out


def sign_red_ring(d=0.6, symbol=None):
    """Generic prohibitory roundel (weight/height/width limits, no HGVs ...) with a simple black legend."""
    r = d / 2
    out = [("white", 0, poly_tris(_circle_pts(r))), ("red", 1, ring_tris(0, 0, r * 0.8, r))]
    if symbol:
        out.append(("black", 2, text_tris(symbol, d * 0.2, char_w=d * 0.1, stroke=d * 0.03)))
    return out


def sign_limit(what, txt=None, d=0.6):
    """Width (629), height (629.2A) or weight (626.2A) limit: legend between the arrow heads that show the dimension."""
    r = d / 2
    out = sign_red_ring(d)
    if txt:
        n = max(len(txt), 3)
        cw = min(d * 0.11, d * 0.5 / n)
        out.append(("black", 2, text_tris(txt, d * 0.2, char_w=cw, stroke=d * 0.03, gap=cw * 0.3)))
    a, b = r * 0.74, r * 0.52
    if what == "width":
        out.append(("black", 2, [((s * a, -s * r * 0.13), (s * a, s * r * 0.13), (s * (a - r * 0.17), 0)) for s in (-1, 1)]))
    elif what == "height":
        out.append(("black", 2, [((s * r * 0.16, s * a), (-s * r * 0.16, s * a), (0, s * b)) for s in (-1, 1)]))
    return out


def sign_blue_disc(d=0.6, legend=None):
    r = d / 2
    out = [("blue", 0, poly_tris(_circle_pts(r))), ("white", 1, ring_tris(0, 0, r * 0.95, r))]
    if legend:
        out.append(("white", 2, text_tris(legend, d * 0.18, char_w=d * 0.09, stroke=d * 0.028)))
    return out


def sign_roundabout(d=0.6, mini=False):
    r = d / 2
    out = [("blue", 0, poly_tris(_circle_pts(r))), ("white", 1, ring_tris(0, 0, r * 0.95, r))]
    for k in range(3):                       # three arrows chasing each other clockwise
        a = math.radians(90 + k * 120)
        cx, cy = r * 0.45 * math.cos(a), r * 0.45 * math.sin(a)
        out.append(("white", 2, _arrow_up(d * 0.42, d * 0.24, cx=cx, cy=cy, ang=a - math.pi)))
    if mini:
        out.append(("white", 2, ring_tris(0, 0, r * 0.12, r * 0.2)))
    return out


def sign_parking(w=0.5):
    rect = [(-w / 2, -w / 2), (w / 2, -w / 2), (w / 2, w / 2), (-w / 2, w / 2)]
    return [("blue", 0, poly_tris(rect)), ("white", 2, text_tris("P", w * 0.6, char_w=w * 0.35, stroke=w * 0.1))]


def sign_dead_end(w=0.5):
    rect = [(-w / 2, -w / 2), (w / 2, -w / 2), (w / 2, w / 2), (-w / 2, w / 2)]
    t = w * 0.12
    return [("blue", 0, poly_tris(rect)),
            ("white", 1, quad_tris((-t / 2, -w * 0.38), (t / 2, -w * 0.38), (t / 2, w * 0.2), (-t / 2, w * 0.2))),
            ("red", 1, quad_tris((-w * 0.3, w * 0.2), (w * 0.3, w * 0.2), (w * 0.3, w * 0.2 + t), (-w * 0.3, w * 0.2 + t)))]


def sign_priority_oncoming(w=0.6):
    rect = [(-w / 2, -w / 2), (w / 2, -w / 2), (w / 2, w / 2), (-w / 2, w / 2)]
    return [("blue", 0, poly_tris(rect)), ("white", 1, _arrow_up(w * 0.65, w * 0.28, cx=-w * 0.14)),
            ("red", 1, _arrow_up(w * 0.4, w * 0.2, cx=w * 0.18, ang=math.pi))]


def sign_giveway_oncoming(d=0.6):
    r = d / 2
    return [("white", 0, poly_tris(_circle_pts(r))), ("red", 1, ring_tris(0, 0, r * 0.8, r)),
            ("black", 2, _arrow_up(d * 0.5, d * 0.24, cx=r * 0.27, ang=math.pi)),
            ("red", 2, _arrow_up(d * 0.5, d * 0.2, cx=-r * 0.27))]


WARNING_SYMBOLS = ("side_left", "side_right", "crossroads", "t_junction", "bend_left", "bend_right", "double_bend",
                   "hump", "signals", "roundabout", "narrows", "narrows_left", "narrows_right", "two_way", "danger",
                   "children", "pedestrians", "uneven", "slippery", "merge_left", "merge_right", "staggered", "deer", "horse",
                   "zebra", "elderly", "cyclist", "queues")


def _person(cx, y0, h, step=0.16, stick=False):
    """Walking figure, height h, feet at y0."""
    hip, neck = y0 + h * 0.46, y0 + h * 0.8
    out = disc_tris(cx, y0 + h * 0.91, h * 0.1, 12)
    out += thick([(cx, hip), (cx, neck)], h * 0.17)
    out += thick([(cx - h * step, y0), (cx, hip), (cx + h * step, y0)], h * 0.09)
    out += thick([(cx - h * 0.17, y0 + h * 0.52), (cx, neck - h * 0.05), (cx + h * 0.17, y0 + h * 0.52)], h * 0.07)
    if stick:
        out += thick([(cx - h * 0.2, y0), (cx - h * 0.17, y0 + h * 0.52)], h * 0.035)
    return out


def _quadruped(cx, y0, h, leap):
    """Body, neck, head and legs of a deer (leaping) or horse."""
    b = y0 + h * 0.5
    tilt = h * 0.12 if leap else 0.0
    out = thick([(cx + h * 0.3, b - tilt), (cx - h * 0.25, b + tilt)], h * 0.22)
    out += thick([(cx - h * 0.25, b + tilt), (cx - h * 0.4, b + h * 0.32 + tilt)], h * 0.11)
    out += thick([(cx - h * 0.38, b + h * 0.32 + tilt), (cx - h * 0.56, b + h * 0.24 + tilt)], h * 0.1)
    k = h * 0.2 if leap else 0.0
    for x, d in ((0.3, 1), (0.2, 1), (-0.18, -1), (-0.27, -1)):
        yb = b - tilt if x > 0 else b + tilt
        out += thick([(cx + x * h, yb), (cx + x * h + d * k, yb - h * (0.42 if leap else 0.5))], h * 0.055)
    if leap:
        out += thick([(cx - h * 0.38, b + h * 0.4 + tilt), (cx - h * 0.28, b + h * 0.62 + tilt)], h * 0.04)
        out += thick([(cx - h * 0.42, b + h * 0.4 + tilt), (cx - h * 0.44, b + h * 0.64 + tilt)], h * 0.04)
    return out


def _car(cx, y0, w):
    """Rear view of a car."""
    b = [(cx - w / 2, y0 + w * 0.12), (cx + w / 2, y0 + w * 0.12), (cx + w / 2, y0 + w * 0.42), (cx - w / 2, y0 + w * 0.42)]
    out = poly_tris(b)
    out += quad_tris((cx - w * 0.42, y0 + w * 0.42), (cx + w * 0.42, y0 + w * 0.42), (cx + w * 0.3, y0 + w * 0.72), (cx - w * 0.3, y0 + w * 0.72))
    for q in (-1, 1):
        x = cx + q * w * 0.36
        out += quad_tris((x - w * 0.08, y0), (x + w * 0.08, y0), (x + w * 0.08, y0 + w * 0.14), (x - w * 0.08, y0 + w * 0.14))
    return out


def sign_warning(symbol="danger", s=0.75):
    """Diagram 500-series: red-bordered white triangle, point up, black symbol."""
    h = s * math.sqrt(3) / 2
    tri = [(-s / 2, -h / 3), (s / 2, -h / 3), (0, 2 * h / 3)]
    k = 0.74
    inner = [(p[0] * k, p[1] * k - h * 0.02) for p in tri]
    out = [("red", 0, [tuple(tri)]), ("white", 1, [tuple(inner)])]
    t = s * (0.06 if symbol in ("side_left", "side_right", "crossroads", "t_junction", "staggered") else 0.045)
    cy = -h * 0.06
    L = s * 0.36
    sym = []
    if symbol in ("side_left", "side_right", "t_junction", "crossroads"):
        sym += quad_tris((-t, cy - L / 2), (t, cy - L / 2), (t, cy + L / 2), (-t, cy + L / 2))
        if symbol == "t_junction":
            sym = quad_tris((-t, cy - L / 2), (t, cy - L / 2), (t, cy + L * 0.3), (-t, cy + L * 0.3))
            sym += quad_tris((-L / 2, cy + L * 0.3 - t), (L / 2, cy + L * 0.3 - t), (L / 2, cy + L * 0.3 + t), (-L / 2, cy + L * 0.3 + t))
        elif symbol == "crossroads":
            sym += quad_tris((-L / 2, cy - t), (L / 2, cy - t), (L / 2, cy + t), (-L / 2, cy + t))
        else:
            sgn = -1 if symbol == "side_left" else 1
            x0, x1 = min(0, sgn * L * 0.46), max(0, sgn * L * 0.46)
            sym += quad_tris((x0, cy - t), (x1, cy - t), (x1, cy + t), (x0, cy + t))
        sym += [((-t, cy + L / 2), (t, cy + L / 2), (0, cy + L / 2 + t))] if symbol != "t_junction" else []
    elif symbol in ("bend_left", "bend_right", "double_bend"):
        sgn = -1 if symbol == "bend_left" else 1
        pts = [(0, cy - L / 2), (0, cy), (sgn * L * 0.3, cy + L * 0.3)]
        if symbol == "double_bend":
            pts = [(-L * 0.15, cy - L / 2), (-L * 0.15, cy - L * 0.2), (L * 0.15, cy + L * 0.05), (L * 0.15, cy + L * 0.25)]
        sym += thick(pts, t * 2)
        tip = pts[-1]
        d0 = (tip[0] - pts[-2][0], tip[1] - pts[-2][1])
        Ld = math.hypot(*d0)
        ux, uy = d0[0] / Ld, d0[1] / Ld
        sym += [((tip[0] + uy * t, tip[1] - ux * t), (tip[0] + ux * t, tip[1] + uy * t), (tip[0] - uy * t, tip[1] + ux * t))]
    elif symbol in ("hump", "uneven"):
        n = 10
        base = cy - L * 0.25
        pts = [(-L / 2 + L * k / n, base + (L * 0.28 * math.sin(math.pi * k / n) if symbol == "hump"
                                            else L * 0.12 * abs(math.sin(2 * math.pi * k / n)))) for k in range(n + 1)]
        for a, b in zip(pts, pts[1:]):
            sym += quad_tris((a[0], base - t), (b[0], base - t), b, a)
    elif symbol == "signals":
        box = [(-L * 0.18, cy - L / 2), (L * 0.18, cy - L / 2), (L * 0.18, cy + L / 2), (-L * 0.18, cy + L / 2)]
        out.append(("black", 2, poly_tris(box)))
        for col, yy in (("red", L * 0.3), ("yellow", 0.0), ("green", -L * 0.3)):
            out.append((col, 3, disc_tris(0, cy + yy, L * 0.12, 16)))
    elif symbol == "roundabout":
        for k in range(3):
            a = math.radians(90 + k * 120)
            sym += _arrow_up(L * 0.5, L * 0.3, cx=L * 0.3 * math.cos(a), cy=cy + L * 0.3 * math.sin(a), ang=a - math.pi)
    elif symbol in ("narrows", "narrows_left", "narrows_right"):
        for sgn in (-1, 1):
            x0, x1 = sgn * L * 0.32, sgn * L * 0.12
            if symbol == "narrows" or (symbol == "narrows_left") == (sgn < 0):      # this side closes in
                sym += thick([(x0, cy - L / 2), (x0, cy - L * 0.15), (x1, cy + L * 0.12), (x1, cy + L / 2)], t * 1.4)
            else:
                sym += thick([(x1, cy - L / 2), (x1, cy + L / 2)], t * 1.4)
    elif symbol == "two_way":
        sym += _arrow_up(L, L * 0.3, cx=-L * 0.2, cy=cy)
        sym += _arrow_up(L, L * 0.3, cx=L * 0.2, cy=cy, ang=math.pi)
    elif symbol in ("merge_left", "merge_right"):
        sgn = -1 if symbol == "merge_left" else 1
        sym += _arrow_up(L, L * 0.3, cx=0, cy=cy)
        sym += thick([(sgn * L * 0.35, cy - L / 2), (sgn * L * 0.35, cy - L * 0.15), (0, cy + L * 0.15)], t * 1.6)
    elif symbol == "staggered":
        sym += quad_tris((-t, cy - L / 2), (t, cy - L / 2), (t, cy + L / 2), (-t, cy + L / 2)) + [((-t, cy + L / 2), (t, cy + L / 2), (0, cy + L / 2 + t))]
        sym += quad_tris((-L * 0.42, cy + L * 0.02), (0, cy + L * 0.02), (0, cy + L * 0.02 + 2 * t), (-L * 0.42, cy + L * 0.02 + 2 * t))
        sym += quad_tris((0, cy - L * 0.28), (L * 0.42, cy - L * 0.28), (L * 0.42, cy - L * 0.28 + 2 * t), (0, cy - L * 0.28 + 2 * t))
    elif symbol == "children":
        sym += _person(-L * 0.2, cy - L * 0.52, L * 0.98) + _person(L * 0.26, cy - L * 0.52, L * 0.76)
    elif symbol in ("pedestrians", "zebra"):
        sym += _person(0, cy - L * (0.36 if symbol == "zebra" else 0.52), L * (0.95 if symbol == "zebra" else 1.1), step=0.2)
        if symbol == "zebra":
            for k in range(-2, 3):
                x = k * L * 0.24
                sym += quad_tris((x - L * 0.07, cy - L * 0.52), (x + L * 0.07, cy - L * 0.52), (x + L * 0.07, cy - L * 0.42), (x - L * 0.07, cy - L * 0.42))
    elif symbol == "elderly":
        sym += _person(-L * 0.22, cy - L * 0.52, L * 0.95, stick=True) + _person(L * 0.22, cy - L * 0.52, L * 0.9)
    elif symbol in ("deer", "horse"):
        sym += _quadruped(L * 0.08, cy - L * 0.5, L * 0.9, symbol == "deer")
        if symbol == "horse":
            sym += _person(L * 0.08, cy + L * 0.02, L * 0.62, step=0.05)
    elif symbol == "cyclist":
        r = L * 0.2
        for q in (-1, 1):
            sym += ring_tris(q * L * 0.3, cy - L * 0.22, r * 0.78, r, 20)
        a, b, c_ = (-L * 0.3, cy - L * 0.22), (L * 0.3, cy - L * 0.22), (-L * 0.02, cy - L * 0.22)
        sym += thick([a, (-L * 0.16, cy + L * 0.14), (L * 0.18, cy + L * 0.14), c_, a], t * 0.7)
        sym += thick([b, (L * 0.16, cy + L * 0.24), (L * 0.28, cy + L * 0.24)], t * 0.7) + thick([c_, (-L * 0.18, cy + L * 0.2)], t * 0.7)
    elif symbol == "slippery":
        sym += _car(0, cy - L * 0.08, L * 0.52)
        for q in (-1, 1):
            sym += thick([(q * L * 0.15, cy - L * 0.12), (q * L * 0.15 + L * 0.12, cy - L * 0.25), (q * L * 0.15 - L * 0.08, cy - L * 0.38),
                          (q * L * 0.15 + L * 0.06, cy - L * 0.52)], t)
    elif symbol == "queues":
        for k, w_ in enumerate((0.42, 0.36, 0.3)):
            sym += _car((k - 1) * L * 0.2, cy - L * 0.5 + k * L * 0.32, L * w_)
    else:                                       # generic: exclamation mark (also children / pedestrians / slippery)
        sym += quad_tris((-t * 1.2, cy - L * 0.1), (t * 1.2, cy - L * 0.1), (t * 1.6, cy + L * 0.5), (-t * 1.6, cy + L * 0.5))
        sym += disc_tris(0, cy - L * 0.32, t * 1.5, 12)
    if sym:
        out.append(("black", 2, sym))
    return out


def sign_reduce_bend(side):
    """Bend warning (512) above a red REDUCE SPEED NOW plate (511)."""
    out = [(m, l, [tuple((x, y + 0.34) for x, y in t) for t in tr]) for m, l, tr in sign_warning("bend_" + side)]
    w, h, cy = 0.68, 0.52, -0.19
    out += [("white", 0, poly_tris([(-w / 2, cy - h / 2), (w / 2, cy - h / 2), (w / 2, cy + h / 2), (-w / 2, cy + h / 2)])),
            ("red", 1, poly_tris([(-w / 2 + .02, cy - h / 2 + .02), (w / 2 - .02, cy - h / 2 + .02), (w / 2 - .02, cy + h / 2 - .02), (-w / 2 + .02, cy + h / 2 - .02)]))]
    for k, txt in enumerate(("REDUCE", "SPEED", "NOW")):
        out.append(("white", 2, text_tris(txt, 0.105, char_w=0.06, stroke=0.018, gap=0.024, cy=cy + (1 - k) * 0.155)))
    return out


def sign_chevron(right, n=2, yellow=False, h=0.6):
    """Sharp deviation board (515 / 515.1): n white chevrons on black."""
    w = h * (1.0 if n == 1 else 0.75 * n)
    b = 0.05 if yellow else 0.0
    out = []
    if yellow:
        out.append(("yellow", 0, poly_tris([(-w / 2 - b, -h / 2 - b), (w / 2 + b, -h / 2 - b), (w / 2 + b, h / 2 + b), (-w / 2 - b, h / 2 + b)])))
    out.append(("black", 1 if yellow else 0, poly_tris([(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)])))
    q, a, t = (1 if right else -1), h * 0.32, h * 0.3
    tris = []
    for k in range(n):
        c = -w / 2 + w * (k + 0.5) / n
        x = c - q * (a + t) / 2
        for e in (-1, 1):                               # arms from the tip (mid height) to the top / bottom edge
            v = [(x, e * h * 0.42), (x + q * t, e * h * 0.42), (x + q * (a + t), 0), (x + q * a, 0)]
            area = sum(v[i][0] * v[(i + 1) % 4][1] - v[(i + 1) % 4][0] * v[i][1] for i in range(4))
            tris += quad_tris(*(v if area > 0 else v[::-1]))
    out.append(("white", 2, tris))
    return out


def outline_of(shape):
    """Bounding outline triangles of a face (for the grey back of the plate): layer-0 elements."""
    return [tri for mat, layer, tris in shape if layer == 0 for tri in tris]


def face_size(shape):
    xs = [p[0] for _, _, tris in shape for tri in tris for p in tri]
    ys = [p[1] for _, _, tris in shape for tri in tris for p in tri]
    return min(xs), max(xs), min(ys), max(ys)


# Mapillary class -> face builder
def mapillary_face(value):
    v = value
    if v.startswith("regulatory--maximum-speed-limit-"):
        try:
            n = int(v.split("limit-")[1].split("--")[0])
        except ValueError:
            return None
        if n not in (5, 10, 15, 20, 30, 40, 50, 60, 70):
            return None
        return sign_speed(n)
    if v.startswith("warning--tw-chevron-"):            # warning--tw-chevron-<left|right>-<n>[y]
        _, side, n = v.split("tw-")[1].split("-")
        return sign_chevron(side == "right", int(n.rstrip("y")), n.endswith("y"))
    f = FACE_TABLE.get(v)
    return f() if f else None


# Mapillary value -> face builder (also the sign list the review tool offers)
FACE_TABLE = {
    "regulatory--speed-limit-zone--g1": lambda: sign_zone(20),
    "regulatory--end-of-prohibition--g1": sign_nsl,
    "regulatory--yield--g1": sign_giveway,
    "regulatory--stop--g1": sign_stop, "regulatory--stop--g10": sign_stop,
    "regulatory--no-entry--g1": sign_no_entry,
    "regulatory--keep-left--g1": lambda: sign_blue_arrow("keep_left"),
    "regulatory--keep-right--g1": lambda: sign_blue_arrow("keep_right"),
    "regulatory--turn-left--g1": lambda: sign_blue_arrow("turn_left"),
    "regulatory--turn-right--g1": lambda: sign_blue_arrow("turn_right"),
    "regulatory--go-straight--g1": lambda: sign_blue_arrow("ahead"),
    "regulatory--turn-left-ahead--g1": lambda: sign_blue_arrow("turn_left"),
    "regulatory--one-way-straight--g1": lambda: sign_one_way(),
    "regulatory--one-way-right--g1": lambda: sign_one_way(ang=-math.pi / 2),
    "regulatory--no-right-turn--g1": lambda: sign_no_turn("right"),
    "regulatory--no-right-turn--g2": lambda: sign_no_turn("right"),
    "regulatory--no-left-turn--g1": lambda: sign_no_turn("left"),
    "regulatory--no-stopping--g1": sign_no_stopping,
    "regulatory--roundabout--g1": sign_roundabout,
    "regulatory--priority-over-oncoming-vehicles--g1": sign_priority_oncoming,
    "regulatory--give-way-to-oncoming-traffic--g1": sign_giveway_oncoming,
    "regulatory--no-heavy-goods-vehicles--g1": lambda: sign_red_ring(symbol="HGV"),
    "regulatory--no-motor-vehicles--g1": lambda: sign_red_ring(),
    "regulatory--height-limit--g1": lambda: sign_red_ring(symbol="H"),
    "regulatory--width-limit--g1": lambda: sign_red_ring(symbol="W"),
    "regulatory--no-buses--g1": lambda: sign_red_ring(symbol="BUS"),
    "regulatory--bicycles-only--g1": lambda: sign_blue_disc(),
    "regulatory--shared-path-bicycles-and-pedestrians--g1": lambda: sign_blue_disc(),
    "regulatory--dual-path-pedestrians-and-bicycles--g1": lambda: sign_blue_disc(),
    "regulatory--no-parking--g1": sign_no_stopping,
    "information--parking--g1": sign_parking, "information--parking--g5": sign_parking,
    "information--dead-end--g1": sign_dead_end,
    "warning--junction-with-a-side-road-perpendicular-left--g1": lambda: sign_warning("side_left"),
    "warning--junction-with-a-side-road-perpendicular-right--g1": lambda: sign_warning("side_right"),
    "warning--crossroads--g1": lambda: sign_warning("crossroads"),
    "warning--t-roads--g1": lambda: sign_warning("t_junction"),
    "warning--curve-left--g1": lambda: sign_warning("bend_left"),
    "warning--curve-right--g1": lambda: sign_warning("bend_right"),
    "warning--double-curve-first-left--g1": lambda: sign_warning("double_bend"),
    "warning--double-curve-first-right--g1": lambda: sign_warning("double_bend"),
    "warning--road-bump--g1": lambda: sign_warning("hump"),
    "warning--uneven-road--g1": lambda: sign_warning("uneven"),
    "warning--traffic-signals--g1": lambda: sign_warning("signals"),
    "warning--roundabout--g1": lambda: sign_warning("roundabout"),
    "warning--road-narrows--g1": lambda: sign_warning("narrows"),
    "warning--road-narrows-left--g1": lambda: sign_warning("narrows_left"),
    "warning--road-narrows-right--g1": lambda: sign_warning("narrows_right"),
    "warning--two-way-traffic--g1": lambda: sign_warning("two_way"),
    "warning--traffic-merges-left--g2": lambda: sign_warning("merge_left"),
    "warning--traffic-merges-right--g2": lambda: sign_warning("merge_right"),
    "warning--children--g1": lambda: sign_warning("children"),
    "warning--children--g3": lambda: sign_warning("children"),
    "warning--pedestrians-crossing--g5": lambda: sign_warning("zebra"),
    "warning--pedestrians-crossing--g6": lambda: sign_warning("zebra"),
    "warning--tw-pedestrians": lambda: sign_warning("pedestrians"),
    "warning--tw-elderly": lambda: sign_warning("elderly"),
    "warning--tw-queues": lambda: sign_warning("queues"),
    "warning--tw-reduce-bend-left": lambda: sign_reduce_bend("left"),
    "warning--tw-reduce-bend-right": lambda: sign_reduce_bend("right"),
    "warning--slippery-road-surface--g1": lambda: sign_warning("slippery"),
    "warning--other-danger--g1": lambda: sign_warning("danger"),
    "warning--roadworks--g3": lambda: sign_warning("danger"),
    "warning--wild-animals--g2": lambda: sign_warning("deer"),
    "warning--bicycles-crossing--g1": lambda: sign_warning("cyclist"),
    "warning--offset-roads--g1": lambda: sign_warning("staggered"),
    "warning--skewed-t-roads-right--g1": lambda: sign_warning("side_right"),
    "warning--equestrians-crossing--g1": lambda: sign_warning("horse"),
    "warning--height-restriction--g3": lambda: sign_warning("danger"),
    "warning--divided-highway-ends--g3": lambda: sign_warning("two_way"),
}

# names in data/sign_labels.json (signs Mapillary left unnamed, read from their photos) -> class used by the build
LABEL_VALUES = {
    "nsl": "regulatory--end-of-prohibition--g1", "keep-left": "regulatory--keep-left--g1", "keep-right": "regulatory--keep-right--g1",
    "bollard": "regulatory--keep-left--g1", "turn-left": "regulatory--turn-left--g1", "turn-right": "regulatory--turn-right--g1",
    "one-way": "regulatory--one-way-straight--g1", "mini-roundabout": "regulatory--roundabout--g1",
    "bend-left": "warning--curve-left--g1", "bend-right": "warning--curve-right--g1",
    "reduce-bend-left": "warning--tw-reduce-bend-left", "reduce-bend-right": "warning--tw-reduce-bend-right",
    "double-bend": "warning--double-curve-first-left--g1", "staggered": "warning--offset-roads--g1",
    "side-left": "warning--junction-with-a-side-road-perpendicular-left--g1",
    "side-right": "warning--junction-with-a-side-road-perpendicular-right--g1",
    "roundabout-ahead": "warning--roundabout--g1", "narrows": "warning--road-narrows--g1",
    "narrows-left": "warning--road-narrows-left--g1", "narrows-right": "warning--road-narrows-right--g1",
    "two-way": "warning--two-way-traffic--g1", "hump": "warning--road-bump--g1", "uneven": "warning--uneven-road--g1",
    "slippery": "warning--slippery-road-surface--g1", "deer": "warning--wild-animals--g2", "horse": "warning--equestrians-crossing--g1",
    "children": "warning--children--g1", "elderly": "warning--tw-elderly", "pedestrians": "warning--tw-pedestrians",
    "zebra-ahead": "warning--pedestrians-crossing--g5", "signals-ahead": "warning--traffic-signals--g1",
    "cyclists": "warning--bicycles-crossing--g1", "danger": "warning--other-danger--g1", "queues": "warning--tw-queues",
    "give-way": "regulatory--yield--g1", "stop": "regulatory--stop--g1", "no-entry": "regulatory--no-entry--g1",
    "no-right-turn": "regulatory--no-right-turn--g1", "no-left-turn": "regulatory--no-left-turn--g1",
    "priority-over": "regulatory--priority-over-oncoming-vehicles--g1", "give-way-oncoming": "regulatory--give-way-to-oncoming-traffic--g1",
    "no-stopping": "regulatory--no-stopping--g1", "no-through-road": "information--dead-end--g1",
}


def label_value(name):
    if name.startswith("speed-"):
        return f"regulatory--maximum-speed-limit-{name[6:]}--g1"
    if name.startswith("chevron-"):
        return "warning--tw-" + name
    return LABEL_VALUES.get(name)
