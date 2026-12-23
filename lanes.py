"""Lanes set aside at the side of the carriageway: with-flow bus lanes (Kent's legal orders, D-TRO) and on-road cycle
lanes (OSM cycleway:*=lane). Offsets are positive to the left of the piece direction, as offset_line in build3."""
import math, re
import uk_signs as U

BUS_W = 3.0
TAPER = 25.0


def _norm(s):
    return re.sub(r"[^a-z]", "", (s or "").lower())


def _cum(pts):
    out = [0.0]
    for a, b in zip(pts, pts[1:]):
        out.append(out[-1] + math.dist(a, b))
    return out


def bus_lanes(rows, pieces, stats):
    """p.bus = [(s0, s1, side, at_start, at_end)]. The order gives a chord between the two ends of the lane, drawn in
    the direction of the traffic it serves with the lane on its near side (checked from the air on St John's Road:
    BUS LANE text and the thick line are on the left of the chord in every one that can be seen)."""
    for r in rows or ():
        if "miscBusLaneWithTrafficFlow" not in r["types"] or "bus" not in (r.get("desc") or "").lower():
            continue
        name = _norm(r["place"].split(" - ")[0])
        for ln in r.get("lines") or ():
            (ax, ay), (bx, by) = ln[0], ln[-1]
            L = math.hypot(bx - ax, by - ay)
            if L < 20:
                continue
            ux, uy = (bx - ax) / L, (by - ay) / L
            for p in pieces:
                if _norm(p.tags.get("name")) != name or not p.drivable or p.oneway or p.width < 9.0:
                    continue
                dx, dy = p.pts[-1][0] - p.pts[0][0], p.pts[-1][1] - p.pts[0][1]
                D = math.hypot(dx, dy)
                if D < 1 or abs(dx * ux + dy * uy) < 0.75 * D:
                    continue
                side = 1 if dx * ux + dy * uy > 0 else -1
                s = _cum(p.pts)
                inside = []
                for (x, y), d in zip(p.pts, s):
                    t, o = (x - ax) * ux + (y - ay) * uy, abs(-(x - ax) * uy + (y - ay) * ux)
                    if -3 <= t <= L + 3 and o < 45:
                        inside.append((d, t))
                if len(inside) < 2 or inside[-1][0] - inside[0][0] < 3:
                    continue
                # distance along the order (0 at the start of the lane) at each end of the stretch
                p.bus = getattr(p, "bus", None) or []
                p.bus.append((inside[0][0], inside[-1][0], side, inside[0][1], inside[-1][1], L))
                stats["bus_lane_m"] += int(inside[-1][0] - inside[0][0])


def shift_at(p, d):
    """How far the centre line moves away from the bus lane at distance d along piece p (signed offset)."""
    for s0, s1, side, t0, t1, L in getattr(p, "bus", None) or ():
        if s0 - 0.01 <= d <= s1 + 0.01:
            t = t0 + (t1 - t0) * (d - s0) / max(s1 - s0, 1e-6)
            f = max(0.0, min(1.0, t / TAPER, (L - t) / TAPER))
            return -side * BUS_W / 2 * f
    return 0.0


def shifted(p, pts, normals, meet=0.0):
    """pts (along p from its start) moved over beside the bus lane; meet > 0 returns to the mapped line within that
    distance of both ends (the AI's road must still join the others at the junction nodes)."""
    if not getattr(p, "bus", None):
        return pts
    c, ns = _cum(pts), normals(pts)
    out = []
    for q, n, d in zip(pts, ns, c):
        o = shift_at(p, d)
        if meet:
            o *= max(0.0, min(1.0, d / meet, (c[-1] - d) / meet))
        out.append((q[0] + n[0] * o, q[1] + n[1] * o))
    return out


def paint(ctx, P, paint_line, ground, mat):
    st = ctx.stats
    for p in P:
        for s0, s1, side, t0, t1, L in getattr(p, "bus", None) or ():
            rs = ctx.resample(p.pts, 1.0)
            c = _cum(rs)
            idx = [k for k, d in enumerate(c) if s0 <= d <= s1]
            if len(idx) < 3:
                continue
            tt = {k: t0 + (t1 - t0) * (c[k] - s0) / max(s1 - s0, 1e-6) for k in idx}
            ns = ctx.normals(rs)
            line = {k: (rs[k][0] + ns[k][0] * side * (p.width / 2 - BUS_W * min(1.0, 0.1 + tt[k] / TAPER)),
                        rs[k][1] + ns[k][1] * side * (p.width / 2 - BUS_W * min(1.0, 0.1 + tt[k] / TAPER))) for k in idx}
            # entry taper: broken (1010); then the thick continuous line (1049), broken across side road mouths
            near_side = lambda k: any(q is not p and q.drivable and q.hw != "service" and
                                      (_out(q, e)[0] * ns[k][0] + _out(q, e)[1] * ns[k][1]) * side > 0.4
                                      for nd, d in ((p.nids[0], c[k]), (p.nids[-1], c[-1] - c[k])) if d < 8.0
                                      for q, e in ctx.ends_at.get(nd, ()))
            solid = [tt[k] >= TAPER and not near_side(k) for k in idx]
            i = 0
            while i < len(idx):
                j = i
                while j + 1 < len(idx) and solid[j + 1] == solid[i]:
                    j += 1
                seg = [line[k] for k in idx[i:min(j + 2, len(idx))]]
                if len(seg) >= 2:
                    paint_line(ctx, seg, 0.25, None if solid[i] else (1.0, 1.0), p.zf, mat)
                i = j + 1
            for want in [TAPER + 8.0 + 150.0 * m for m in range(10)]:
                if want > L - 12:
                    break
                k = min(idx, key=lambda q: abs(tt[q] - want))
                if abs(tt[k] - want) > 1.0 or k + 1 >= len(rs):
                    continue
                tx, ty = ns[k][1] * side, -ns[k][0] * side
                o = side * (p.width / 2 - BUS_W / 2)
                x, y = rs[k][0] + ns[k][0] * o, rs[k][1] + ns[k][1] * o
                for m, w in enumerate(("BUS", "LANE")):             # read bottom up by the driver
                    ground(ctx, U.ground_text(w, 1.6), x + tx * m * 2.8, y + ty * m * 2.8, tx, ty, p.zf, mat)
                st["bus_lane_texts"] += 1
        # cycle lanes
        t = p.tags
        if not p.drivable or p.roundabout or p.hw in ("service", "track"):
            continue
        for tag_side in ("left", "right"):
            v = t.get("cycleway:" + tag_side) or t.get("cycleway:both") or t.get("cycleway")
            if v != "lane" or (t.get("cycleway") == "lane" and p.oneway and tag_side == "right" and "cycleway:right" not in t):
                continue
            sd = (1 if tag_side == "left" else -1) * (p.way_sign or 1)
            if any(b[2] == sd for b in getattr(p, "bus", None) or ()):      # cycles share the bus lane
                continue
            try:
                w = float(t.get(f"cycleway:{tag_side}:width") or t.get("cycleway:width") or 1.5)
            except ValueError:
                w = 1.5
            kind = t.get(f"cycleway:{tag_side}:lane") or t.get("cycleway:both:lane") or t.get("cycleway:lane")
            rs = ctx.resample(p.pts, 2.0)
            c = _cum(rs)
            if c[-1] < 20 or p.width - 2 * w < 4.0:
                st["cycle_lane_no_room"] += 1
                continue
            seg = [q for q, d in zip(ctx.offset_line(rs, sd * (p.width / 2 - w)), c) if 5 < d < c[-1] - 5]
            if len(seg) >= 2:
                paint_line(ctx, seg, 0.1 if kind == "advisory" else 0.15, None if kind == "exclusive" else (4.0, 2.0), p.zf, mat)
                st["cycle_lane_m"] += int(c[-1])


def _out(q, at_end):
    """Unit direction leaving the junction along piece q."""
    a, b = (q.pts[-1], q.pts[-2]) if at_end else (q.pts[0], q.pts[1])
    L = math.dist(a, b) or 1.0
    return (b[0] - a[0]) / L, (b[1] - a[1]) / L
