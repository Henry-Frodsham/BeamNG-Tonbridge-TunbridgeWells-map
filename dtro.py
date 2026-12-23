"""DfT D-TRO traffic regulation orders (fetched by fetch_dtro.py) -> the legal rules of the map's roads.

extract() flattens every order into provisions with geometry in level metres (cache3/dtro.json):
  {"order": id, "tro": order name, "ref": provision reference, "types": [regulationType...], "desc": provision text,
   "place": street name, "kind": "point" | "line" | "polygon", "lines": [[[x, y], ...], ...], "dir": direction,
   "side": lateralPosition, "times": short summary of the time conditions or "", "value": speed limit / dimension}

The orders are the legal record (the council's own Traffic Regulation Orders), so they outrank OSM tags and rules of
thumb - but their geometry is drawn by the council's mapping system and can be a few metres off, or a degenerate
point for a whole street. Matching to road pieces happens in the build (see build3.py / uk_road.py).
"""
import glob, json, math, os, re
from collections import defaultdict

E0, N0 = 558500.0, 142600.0
LIMIT = 8100.0

_NUM = re.compile(r"-?\d+(?:\.\d+)?")


def _wkt_parts(wkt):
    """'SRID=27700;LINESTRING(x y, ...)' / MULTI... / POINT / POLYGON -> (kind, [[(x, y), ...], ...]) in BNG."""
    if not isinstance(wkt, str):
        return None, []
    body = wkt.split(";", 1)[-1].strip()
    head = body.split("(", 1)[0].strip().upper()
    kind = "point" if "POINT" in head else "polygon" if "POLYGON" in head else "line"
    parts = []
    # innermost parenthesised coordinate lists
    for grp in re.findall(r"\(([^()]+)\)", body):
        nums = [float(v) for v in _NUM.findall(grp)]
        pts = [(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
        if pts:
            parts.append(pts)
    return kind, parts


def _geoms(place):
    out = []
    for key, sub in (("pointGeometry", "point"), ("linearGeometry", "linestring"), ("polygon", "polygon"),
                     ("directedLinear", "directedLineString")):
        g = place.get(key)
        if not isinstance(g, dict):
            continue
        kind, parts = _wkt_parts(g.get(sub))
        if parts:
            out.append((kind, parts, g.get("direction"), g.get("lateralPosition")))
    return out


def _walk(o, key):
    """Every value stored under `key` anywhere inside o."""
    if isinstance(o, dict):
        for k, v in o.items():
            if k == key:
                yield v
            yield from _walk(v, key)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v, key)


def _times(reg):
    out = []
    for tv in _walk(reg, "recurringTimePeriodOfDay"):
        for p in tv if isinstance(tv, list) else [tv]:
            if isinstance(p, dict) and p.get("startTimeOfPeriod"):
                out.append(f"{p['startTimeOfPeriod'][:5]}-{p.get('endTimeOfPeriod', '')[:5]}")
    days = sorted({d for v in _walk(reg, "applicableDay") for d in (v if isinstance(v, list) else [v])})
    s = ",".join(sorted(set(out)))
    if days and len(days) < 7:
        s = (s + " " if s else "") + "/".join(d[:3] for d in days)
    return s


def _value(reg):
    for key in ("maxValue", "value", "speedValue", "numericValue"):
        for v in _walk(reg, key):
            if isinstance(v, (int, float)):
                return v
    return None


def extract(orders_dir, out_path):
    rows = []
    for fn in glob.glob(os.path.join(orders_dir, "*.json")):
        try:
            j = json.load(open(fn, encoding="utf-8"))
        except ValueError:
            continue
        src = (j.get("data") or {}).get("source") or {}
        for pv in src.get("provision") or []:
            regs = pv.get("regulation") or []
            regs = regs if isinstance(regs, list) else [regs]
            types = sorted({t for r in regs for t in _walk(r, "regulationType") if isinstance(t, str)})
            places = pv.get("regulatedPlace") or []
            places = places if isinstance(places, list) else [places]
            for pl in places:
                for kind, parts, direction, side in _geoms(pl):
                    lv = [[(round(x - E0, 2), round(y - N0, 2)) for x, y in part] for part in parts]
                    if not any(abs(x) < LIMIT and abs(y) < LIMIT for part in lv for x, y in part):
                        continue
                    rows.append({"order": j.get("id"), "tro": src.get("troName", ""), "ref": pv.get("reference", ""),
                                 "types": types, "desc": pv.get("provisionDescription", ""),
                                 "place": pl.get("description", ""), "place_type": pl.get("type", ""),
                                 "kind": kind, "lines": lv, "dir": direction, "side": side,
                                 "times": _times(regs), "value": _value(regs), "action": pv.get("actionType", "")})
    json.dump(rows, open(out_path, "w", encoding="utf-8"))
    return len(rows)


YELLOW = ("kerbsideNoWaiting",)
BAYS = ("kerbsidePermitParkingPlace", "kerbsidePaymentParkingPlace", "kerbsideParkingPlace",
        "kerbsideDisabledBadgeHoldersOnly")


def street(place):
    """'LONDON ROAD - side of road: north-west' -> 'london road'."""
    return (place or "").split(" - side of road")[0].strip().lower()


def _resample(pts, step):
    out = [pts[0]]
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        L = math.hypot(bx - ax, by - ay)
        n = max(1, int(L / step))
        for k in range(1, n + 1):
            out.append((ax + (bx - ax) * k / n, ay + (by - ay) * k / n))
    return out


def _follow(ends, cum, by_node, max_pieces=12):
    """The kerb between two PieceIndex hits on the same street: walk the street's pieces from the first hit to the
    second, keeping to the same physical side. -> [((piece idx, sgn), s0, s1), ...] or None."""
    (_, pa, ka, ta, _, _, sda), (_, pb, kb, tb, _, _, sdb) = ends
    sa = cum[pa.idx][ka] + ta * (cum[pa.idx][ka + 1] - cum[pa.idx][ka])
    sb = cum[pb.idx][kb] + tb * (cum[pb.idx][kb + 1] - cum[pb.idx][kb])
    side_a, side_b = (1 if sda >= 0 else -1), (1 if sdb >= 0 else -1)
    if pa is pb:
        if side_a != side_b:
            return None
        return [((pa.idx, side_a), min(sa, sb), max(sa, sb))]
    name = (pa.tags.get("name") or "").lower()
    # breadth-first over same-named pieces; state = (piece, node we left it by)
    from collections import deque
    prev = {}
    dq = deque()
    for leave_end in (0, -1):
        n = pa.nids[leave_end]
        if n is not None:
            dq.append((pa, leave_end, 0))
            prev[(pa.idx, leave_end)] = None
    found = None
    while dq and found is None:
        p, leave_end, depth = dq.popleft()
        n = p.nids[leave_end]
        if depth >= max_pieces:
            continue
        for q in by_node.get(n, ()):
            if q is p or (q.tags.get("name") or "").lower() != name:
                continue
            enter_end = 0 if q.nids[0] == n else -1
            if q is pb:
                found = (q, enter_end, (p.idx, leave_end))
                break
            key = (q.idx, -1 - enter_end)              # we leave q by its other end
            if key in prev:
                continue
            prev[key] = (p.idx, leave_end, enter_end)
            dq.append((q, -1 - enter_end, depth + 1))
    if found is None:
        return None
    # rebuild the chain A -> ... -> B
    by_idx = {pa.idx: pa, pb.idx: pb}
    for v in by_node.values():
        for q in v:
            by_idx[q.idx] = q
    chain = []                                          # (piece, enter_end or None, leave_end or None)
    qb, enter_b, back = found
    chain.append((qb, enter_b, None))
    cur = back
    while cur is not None:
        pidx, leave = cur
        info = prev.get((pidx, leave))
        enter = None if info is None else info[2]
        chain.append((by_idx[pidx], enter, leave))
        cur = None if info is None else (info[0], info[1])
    chain.reverse()
    # side relative to the direction of travel A -> B
    out = []
    p0, _, leave0 = chain[0]
    fwd0 = leave0 == -1
    path_side = side_a if fwd0 else -side_a
    L0 = cum[p0.idx][-1]
    out.append(((p0.idx, side_a), sa, L0) if fwd0 else ((p0.idx, side_a), 0.0, sa))
    for q, enter, leave in chain[1:-1]:
        fwd = enter == 0
        out.append(((q.idx, path_side if fwd else -path_side), 0.0, cum[q.idx][-1]))
    qb, enter_b, _ = chain[-1]
    fwd_b = enter_b == 0
    if (path_side if fwd_b else -path_side) != side_b:
        return None                                    # the two ends are on opposite kerbs: not one line
    out.append(((qb.idx, side_b), 0.0, sb) if fwd_b else ((qb.idx, side_b), sb, cum[qb.idx][-1]))
    return out


def kerb_spans(rows, pieces, PieceIndex, stats):
    """Snap kerbside restrictions onto road sides. -> {(piece idx, sgn, cls): [(s0, s1), ...]} with sgn +1 = left of
    the piece's point order (offset_line convention), s = metres along the piece, cls = "double" (no waiting at any
    time), "single" (no waiting at set times) or "bay" (a legal parking place). Each restriction line is matched to the
    road it names where that road is within reach, else to the nearest road within 2.5 m of the kerb."""
    idx = PieceIndex(pieces)
    cum = {}
    for p in pieces:
        acc = [0.0]
        for (ax, ay), (bx, by) in zip(p.pts, p.pts[1:]):
            acc.append(acc[-1] + math.hypot(bx - ax, by - ay))
        cum[p.idx] = acc

    def ok(p):
        return p.drivable and p.deck is None and p.hw != "pedestrian"
    by_node = defaultdict(list)
    for p in pieces:
        if ok(p) and len(p.pts) >= 2:
            for n in (p.nids[0], p.nids[-1]):
                if n is not None:
                    by_node[n].append(p)
    raw = defaultdict(list)
    for r in rows:
        if r["kind"] != "line":
            continue
        if any(t in YELLOW for t in r["types"]):
            cls = "double" if r["times"] in ("", "00:00-23:59") else "single"
        elif any(t in BAYS for t in r["types"]):
            cls = "bay"
        else:
            continue
        name = street(r.get("place"))
        for part in r["lines"]:
            if len(part) < 2 or math.hypot(part[-1][0] - part[0][0], part[-1][1] - part[0][1]) < 1.0:
                stats["dtro_kerb_degenerate"] += 1
                continue
            hits = defaultdict(list)
            # long straight chords (a whole curved street's kerb drawn start to end): the ends are on the kerb, the
            # middle cuts through the houses - use the stretch of the named street between the two ends
            if len(part) == 2 and math.hypot(part[1][0] - part[0][0], part[1][1] - part[0][1]) > 15 and name:
                ends = [idx.nearest(x, y, 8.0, pred=lambda p: ok(p) and (p.tags.get("name") or "").lower() == name)
                        for x, y in part]
                spans = _follow(ends, cum, by_node) if all(e is not None for e in ends) else None
                if spans:
                    for key_, s0_, s1_ in spans:
                        raw[key_ + (cls,)].append((s0_, s1_))
                    stats["dtro_kerb_lines_" + cls] += 1
                    stats["dtro_kerb_chords_followed"] += 1
                    continue
            for x, y in _resample(part, 1.0):
                h = idx.nearest(x, y, 6.0, pred=lambda p: ok(p) and (p.tags.get("name") or "").lower() == name)
                if h is None or h[0] > 6.0:
                    h = idx.nearest(x, y, 2.5, pred=ok)
                if h is None:
                    stats["dtro_kerb_pts_unmatched"] += 1
                    continue
                d, p, k, t, _, _, side = h
                L = cum[p.idx][k + 1] - cum[p.idx][k]
                hits[(p.idx, 1 if side >= 0 else -1, cls)].append(cum[p.idx][k] + t * L)
            for key, ss in hits.items():
                if len(ss) < 2:
                    continue
                ss.sort()
                a = ss[0]
                for u, v in zip(ss, ss[1:] + [None]):
                    if v is None or v - u > 3.0:
                        raw[key].append((max(0.0, a - 0.5), u + 0.5))
                        a = v
            stats["dtro_kerb_lines_" + cls] += 1
    return dict(raw)


_SPEED = re.compile(r"^\s*(\d{2})\s*mph", re.I)


def apply_speeds(rows, pieces, stats, MPH=0.44704):
    """Speed limit orders: polygons round the roads they cover, described "20mph", "20mph zone", "40mph",
    "Derestricted"... A piece takes the order's limit when most of it lies inside such a polygon for its own street (or
    an unnamed one). Legal orders beat OSM tags and photographed signs. Returns how many pieces changed."""
    from shapely.geometry import Polygon, Point
    from shapely.prepared import prep
    polys = []
    for r in rows:
        if r["kind"] != "polygon" or r["types"]:
            continue
        d = r["desc"] or ""
        m = _SPEED.match(d)
        mph = int(m.group(1)) if m else ("national" if d.lower().startswith("derestricted") else None)
        if mph is None:
            continue
        for part in r["lines"]:
            if len(part) < 4:
                continue
            g = Polygon(part)
            if not g.is_valid:
                g = g.buffer(0)
            if g.is_empty:
                continue
            polys.append((prep(g), g.bounds, mph, street(r.get("place"))))
    changed = 0
    for p in pieces:
        if not p.drivable or len(p.pts) < 2 or p.tags.get("highway") in ("motorway", "trunk", "trunk_link", "service",
                                                                           "track", "living_street", "pedestrian"):
            continue                       # trunk roads are National Highways'; car parks / drives aren't in the orders
        name = (p.tags.get("name") or "").lower()
        samples = _resample(p.pts, 5.0)
        votes = defaultdict(int)
        for x, y in samples:
            # zones and single-road orders overlap: an order naming this street beats an area one; then the lowest
            hit = []
            for pg, (x0, y0, x1, y1), mph, place in polys:
                # an unnamed road takes only area orders (zones), never a neighbouring named road's corridor
                if x0 <= x <= x1 and y0 <= y <= y1 and (not place or place == name) and pg.contains(Point(x, y)):
                    hit.append((0 if (place and place == name) else 1, 999 if mph == "national" else mph, mph))
            if hit:
                votes[min(hit)[2]] += 1
        if not votes:
            continue
        mph, n = max(votes.items(), key=lambda kv: kv[1])
        if n < 0.6 * len(samples):
            continue
        if mph == "national":
            mph = 70 if p.tags.get("dual_carriageway") == "yes" or (p.oneway and p.rank >= 6) else 60
        if p.mph != mph:
            changed += 1
            stats[f"dtro_speed_{p.mph}_to_{mph}"] += 1
        p.speed = mph * MPH
        p.mph = mph
        p.mph_src = "dtro"
    stats["dtro_speed_pieces_changed"] = changed
    return changed


_CACHE = {}


def load(path):
    if path not in _CACHE:
        _CACHE[path] = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else []
    return _CACHE[path]
