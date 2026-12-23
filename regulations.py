"""Signs and priorities that come from the law or the map rather than from a photographed sign:
  * control_nodes(): OSM highway=stop / give_way nodes. They sit ON the approach, a few metres before the junction (all
    8 stop nodes and 97 of 98 give way nodes here), so they are resolved to (piece, end) = that arm gives way.
  * regulation_signs(): D-TRO banned turns, no entry points, vehicle bans, width / weight / height limits, plus OSM
    turn restrictions between real streets. Every sign needs a source row: nothing is guessed."""
import json, math, os, re
from collections import defaultdict
import inference as INF
import uk_signs as U
import dtro

HERE = os.path.dirname(os.path.abspath(__file__))
MINOR = ("driveway", "parking_aisle", "drive-through")


def control_nodes(ctx, kind, st, reach=60.0):
    """-> {(piece idx, at_end)} of the approaches a highway=<kind> node controls."""
    out = set()
    for nid, t in ctx.pt_tags.items():
        if t.get("highway") != kind or nid not in ctx.node_piece:
            continue
        p, i = ctx.node_piece[nid]
        if i in (0, len(p.pts) - 1) and len(ctx.ends_at.get(nid, ())) >= 3:
            continue                                     # on the junction itself: which arm is unknown
        d = (t.get("direction") or t.get(f"{kind}:direction") or "").lower()
        L = ctx.polyline_len(p.pts)
        s = sum(math.dist(a, b) for a, b in zip(p.pts[:i], p.pts[1:i + 1]))
        if d in ("forward", "backward"):
            ends = [(d == "forward") == (p.way_sign == 1)]
        elif d == "both":
            ends = [True, False]
        else:
            ends = [L - s < s]                           # untagged: the nearer junction
        for at_end in ends:
            q, e, dist = p, at_end, (L - s if at_end else s)
            for _ in range(4):                           # a joint of the same road between the node and the junction
                n = q.nids[-1] if e else q.nids[0]
                arms = [(a, b) for a, b in ctx.ends_at.get(n, ()) if a.drivable and a.tags.get("service") not in MINOR]
                nxt = [(a, b) for a, b in arms if a is not q]
                if len(arms) != 2 or dist > reach:
                    break
                q, e = nxt[0][0], not nxt[0][1]
                dist += ctx.polyline_len(q.pts)
            if dist <= reach:
                out.add((q.idx, e))
            else:
                st[f"control_{kind}_too_far"] += 1
    st[f"control_{kind}_arms"] = len(out)
    return out


def _clean(s):
    return re.sub(r"\s+", " ", (s or "").replace("&#039;", "'").replace("&quot;", '"').replace("&amp;", "&")).strip()


def _limit_face(types, desc):
    """(kind, face) for a D-TRO row, or None. Dimensions are read from the order's text."""
    d = _clean(desc)
    low = d.lower()
    if "dimensionMaximumWidth" in types:
        m = re.search(r"(\d+)'\s*-?\s*(\d+)\"", d)
        return ("limit:width", U.sign_limit("width", f"{m.group(1)}'{m.group(2)}\"" if m else None))
    if "dimensionMaximumHeightStructural" in types:
        m = re.search(r"(\d+)'\s*-?\s*(\d+)\"", d)
        return ("limit:height", U.sign_limit("height", f"{m.group(1)}'{m.group(2)}\"" if m else None))
    if "dimensionMaximumWeightStructural" in types:
        m = re.search(r"([\d.]+)\s*t", low)
        return ("limit:weight", U.sign_limit("weight", f"{m.group(1)}T" if m else None))
    if "movementOrderProhibitedAccess" in types:
        if low.startswith("no goods vehicles"):
            return ("limit:hgv", U.sign_red_ring(symbol="7.5T" if "7.5" in low else "HGV"))
        if low.startswith(("no motor vehicles", "prohibited access")):
            return ("nomotor", U.sign_red_ring())
        if low.startswith("no entry"):
            return ("noentry", U.sign_no_entry())
    return None


def _name(p):
    return (p.tags.get("name") or "").lower()


def _approach(ctx, idx, place, line, side):
    """The arm a banned-turn order is about: (piece, at_end), or None. The order's line runs through the turn, starting
    on the named street, so the arm is the one whose junction is at the line and from which the line bears to `side`."""
    (x0, y0), (x1, y1) = line[0], line[-1]
    dx, dy = x1 - x0, y1 - y0
    n = math.hypot(dx, dy) or 1.0
    dx, dy = dx / n, dy / n
    best = None
    for nid, arms in ctx.ends_at.items():
        c = ctx.nodepos.get(nid)
        if c is None or abs(c[0] - x0) > 45 or abs(c[1] - y0) > 45:
            continue
        real = [(q, e) for q, e in arms if q.drivable and q.hw != "track" and q.tags.get("service") not in MINOR]
        if len(real) < 3:
            continue
        for q, e in real:
            if (place and _name(q) != place) or (q.oneway and not e):
                continue
            pt, u = ctx.point_at_dist_from_end(q.pts, min(8.0, ctx.polyline_len(q.pts) * 0.5), from_end=e)
            if pt is None:
                continue
            cross = u[0] * dy - u[1] * dx                # > 0: the line bears left of the approach
            bear = -cross if side == "right" else cross
            along = u[0] * dx + u[1] * dy
            if bear < -0.25 or along < -0.6:
                continue
            d = min(math.hypot(c[0] - x0, c[1] - y0), math.hypot(c[0] - x1, c[1] - y1))
            sc = d + 6 * (1 - max(bear, 0)) + 0.5 * math.hypot(pt[0] - x0, pt[1] - y0)
            if best is None or sc < best[0]:
                best = (sc, q, e)
    return best and (best[1], best[2])


def regulation_signs(ctx, idx, place_sign, near_sign, st):
    """place_sign(face, kind, p, x, y, travel dir, side +1 near / -1 off)."""
    def on_approach(q, e, face, kind, both=False, back=None):
        L = ctx.polyline_len(q.pts)
        back = back if back is not None else 7.0
        pt, u = ctx.point_at_dist_from_end(q.pts, min(back, L * 0.6), from_end=e)
        if pt is None:
            return False
        if near_sign(pt[0], pt[1], kind, 35.0, u):
            st["reg_already_photographed"] += 1
            return False
        ok = False
        for s in ((1, -1) if both else (1,)):
            ok = place_sign(face, kind, q, pt[0], pt[1], u, s) or ok
        return ok

    banned = set()                                       # (junction area, side, approach) already signed
    for r in ctx.dtro_rows or ():
        ty = r["types"]
        side = "right" if "bannedMovementNoRightTurn" in ty else "left" if "bannedMovementNoLeftTurn" in ty else None
        if side and r["lines"] and len(r["lines"][0]) >= 2:
            if not ctx.inb(*r["lines"][0][0]):
                continue
            pl = dtro.street(r.get("place"))
            pl = "" if not pl or "not specified" in pl else pl
            a = _approach(ctx, idx, pl, r["lines"][0], side)
            if a is None:
                st["reg_turn_unmatched"] += 1
                continue
            if (a[0].idx, a[1], side) in banned:
                continue
            banned.add((a[0].idx, a[1], side))
            if on_approach(a[0], a[1], U.sign_no_turn(side), f"regulatory--no-{side}-turn--g1"):
                st["reg_banned_turns_dtro"] += 1
            continue
        f = _limit_face(ty, r["desc"])
        if f is None or r["kind"] != "point" or not r["lines"]:
            continue
        kind, face = f
        x, y = r["lines"][0][0]
        if not ctx.inb(x, y):
            continue
        pl = dtro.street(r.get("place"))
        hit = idx.nearest(x, y, 12.0, pred=lambda q: q.drivable and _name(q) == pl) or \
            idx.nearest(x, y, 8.0, pred=lambda q: q.drivable and q.tags.get("service") != "driveway")
        if hit is None:
            st["reg_point_off_road"] += 1
            continue
        p = hit[1]
        pr = INF.proj(p.pts, x, y)
        L = ctx.polyline_len(p.pts)
        ux, uy = pr[3]
        if kind == "noentry":
            if not p.oneway:
                st["reg_noentry_two_way"] += 1           # one-way plug on a two-way street: direction not in the order
                continue
            ux, uy = -ux, -uy                            # faces traffic coming against the one-way
        elif pr[1] > L / 2:                              # entered from the nearer end of the street
            ux, uy = -ux, -uy
        if near_sign(x, y, kind, 35.0, (ux, uy)):
            st["reg_already_photographed"] += 1
            continue
        qx, qy = pr[4]
        done = False
        for s in (1, -1):
            done = place_sign(face, kind, p, qx, qy, (ux, uy), s) or done
        st["reg_" + kind.replace("limit:", "limit_")] += int(done)

    # OSM turn restrictions between two real streets that no order covered (the A26 etc. just outside Kent's orders).
    # U-turn bans and only_straight_on are mostly routing helpers at refuges and are not signed.
    fn = os.path.join(HERE, "cache3", "restrictions.json")
    by_way = defaultdict(list)
    for p in ctx.pieces:
        by_way[p.way].append(p)
    for r in (json.load(open(fn)) if os.path.exists(fn) else ()):
        t = r["tags"].get("restriction", "")
        face = {"no_right_turn": ("regulatory--no-right-turn--g1", U.sign_no_turn("right")),
                "no_left_turn": ("regulatory--no-left-turn--g1", U.sign_no_turn("left")),
                "only_left_turn": ("regulatory--turn-left--g1", U.sign_blue_arrow("turn_left")),
                "only_right_turn": ("regulatory--turn-right--g1", U.sign_blue_arrow("turn_right"))}.get(t)
        via = [v[1] for v in r["via"] if v[0] == "n"]
        if face is None or not via:
            continue
        if any(q.hw == "service" for w in r["to"] + r["from"] for q in by_way.get(w, ())[:1]):
            st["reg_osm_service_skipped"] += 1
            continue
        for w in r["from"]:
            for p in by_way.get(w, ()):
                for e, n in ((True, p.nids[-1]), (False, p.nids[0])):
                    if n != via[0] or (p.oneway and not e):
                        continue
                    side = "right" if "right" in t else "left"
                    if t.startswith("no_") and (p.idx, e, side) in banned:
                        continue
                    if on_approach(p, e, face[1], face[0]):
                        st["reg_turns_osm"] += 1
