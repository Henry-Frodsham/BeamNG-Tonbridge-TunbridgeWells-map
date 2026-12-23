"""Advanced stop lines (the cycle box in front of the traffic at signals), only where a photo shows one:
data/cycle_boxes.json = middle of the FRONT line, direction of travel, depth to the vehicles' stop line, surface colour,
length of the lead-in cycle lane, and the evidence. build_signals moves the approach to the real vehicle stop line (paint
and the point AI cars stop at) and paint() draws the box; the lateral extent comes from the lanes as built."""
import json, math, os

import uk_road
import uk_signs as U

FN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "cycle_boxes.json")


def load():
    return json.load(open(FN, encoding="utf8")) if os.path.exists(FN) else []


def match(boxes, x, y, ux, uy):
    """-> (box, metres from (x, y) forward to its front line) or (None, 0)"""
    for b in boxes:
        dx, dy = b["x"] - x, b["y"] - y
        s = dx * ux + dy * uy
        if abs(s) < 15 and abs(dx * uy - dy * ux) < 8 and ux * b["dir"][0] + uy * b["dir"][1] > 0.9:
            return b, s
    return None, 0.0


def behind_line(x, y, ux, uy, L):
    """A lane arrow belongs behind the vehicles' stop line; its photographed position is only good to ~5 m. Returns how
    far to pull back the centre of an arrow L long that would lie in, or just ahead of, a cycle box (0 = leave it)."""
    for b in load():
        s = (b["x"] - x) * ux + (b["y"] - y) * uy
        lat = abs((b["x"] - x) * uy - (b["y"] - y) * ux)
        need = b["depth"] + L / 2 + 1.5
        if ux * b["dir"][0] + uy * b["dir"][1] > 0.9 and lat < 3.5 and -7 < s < need:
            return need - s
    return 0.0


def symbol(w=1.7):
    """Bicycle symbol (TSRGD 1057), x across the lane, y along the travel, w wide."""
    r, t = w * 0.205, w * 0.05
    a, b = (-w / 2 + r, r), (w / 2 - r, r)                       # wheel centres
    crank, seat, head = (-0.03 * w, r * 0.95), (-0.14 * w, r * 2.35), (0.2 * w, r * 2.3)
    out = U.ring_tris(*a, r - t, r, 20) + U.ring_tris(*b, r - t, r, 20)
    for line in ([a, crank, head, seat, a], [crank, (-0.16 * w, r * 2.75)], [b, (0.17 * w, r * 2.95), (0.29 * w, r * 2.95)],
                 [(-0.24 * w, r * 2.75), (-0.08 * w, r * 2.75)]):
        out += U.thick(line, t)
    return out


def paint(tiles, resample, normals, p, b, fx, fy, ux, uy, e0, e1, stats):
    """(fx, fy) = centreline point of the front line; e0..e1 = lateral extent, positive to the left of travel."""
    ctx = uk_road.Ctx(tiles=tiles, resample=resample, normals=normals, stats=stats)
    lx, ly = -uy, ux
    d = b["depth"]

    def at(back, lat):
        return fx - ux * back + lx * lat, fy - uy * back + ly * lat
    if b.get("surface") == "red":
        # below the lines: 2 cm over the road surface, in 1 m strips so it follows the camber
        n = max(1, int(round(e1 - e0)))
        for k in range(n):
            m = e0 + (e1 - e0) * (k + 0.5) / n
            uk_road.paint_line(ctx, [at(0, m), at(d, m)], (e1 - e0) / n, None, p.zf, "tw_paint_red", lift=0.02, step=0.5)
    uk_road.paint_line(ctx, [at(0, e0), at(0, e1)], 0.2, None, p.zf, "tw_paint_white", step=0.5)
    uk_road.paint_line(ctx, [at(0, e0), at(d, e0)], 0.1, None, p.zf, "tw_paint_white", step=0.5)
    if b.get("lead_in"):
        uk_road.paint_line(ctx, [at(d, e1 - 1.1), at(d + b["lead_in"], e1 - 1.1)], 0.1,
                           (4, 2) if b["lead_in"] > 8 else None, p.zf, "tw_paint_white", step=0.5)
    sx, sy = at(d / 2 + 0.55, (e0 + e1) / 2)
    uk_road.ground(ctx, symbol(min(1.7, (e1 - e0) * 0.6)), sx, sy, ux, uy, p.zf, "tw_paint_white")
    stats["cycle_boxes"] += 1
