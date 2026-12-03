"""Common-sense cleanup of what the data sources produce (2026-12, "use your own inference" pass).

Every source still leaves things no real UK road would have. This module holds the rules that fix them:

  * signs      - two signs on the same spot for the same traffic: keep the one that fits the road (the speed limit the
                 road actually has, STOP only where there is a stop junction, no repeats of the same sign); unrelated
                 signs that share a spot are stacked on one post instead of drawn through each other.
  * stop signs - a photographed STOP sign is kept only on the minor arm of a junction just ahead of it (or at an OSM
                 highway=stop); that junction then gets a stop line instead of a give way line. Anything else
                 (lollipops, roadworks stop/go boards, misreads) is dropped.
  * give way   - the give way line runs along the major road's kerb (not square to the minor road), right where the
                 minor road's centreline meets that kerb, and spans the minor carriageway at that angle.
  * yellows    - double yellow lines continue across driveways and the joints between road pieces; short gaps with no
                 side road in them are filled.
  * box        - yellow boxes stay inside the kerbs and cover whole lanes.
  * parking    - (parking_sites.py) cars sit at the kerb, never leave less than a car's width for traffic, not
                 opposite each other on narrow streets, not on bends.
"""
import math
import os
from collections import defaultdict

# ------------------------------------------------------------------------------------------------ helpers
NO_YELLOW_BREAK_SERVICE = ("driveway", "parking_aisle", "drive-through", "alley", "emergency_access")


def minor_access(q):
    """Driveways, parking aisles and tracks: kerb lines (yellows) run straight across them."""
    return q.hw in ("track", "path", "footway", "cycleway") or \
        (q.hw == "service" and (q.tags.get("service") in NO_YELLOW_BREAK_SERVICE or q.tags.get("access") in ("private", "no")))


def pieces_at(carriage, pieces, x, y, margin=0.0):
    """Indices of the pieces whose carriageway contains (x, y)."""
    out = set()
    for s in carriage.g.get((int(math.floor(x / carriage.cell)), int(math.floor(y / carriage.cell))), ()):
        ax, ay, bx, by, half, ref = s
        if ref in out:
            continue
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 < 1e-9 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / L2))
        if math.hypot(x - ax - t * dx, y - ay - t * dy) < half + margin:
            out.add(ref)
    return out


def proj(pts, x, y):
    """-> (distance, s along, signed lateral (+ = left), tangent, foot point) of (x, y) on polyline pts."""
    best = None
    acc = 0.0
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy)
        if L < 1e-9:
            continue
        ux, uy = dx / L, dy / L
        t = max(0.0, min(L, (x - ax) * ux + (y - ay) * uy))
        fx, fy = ax + ux * t, ay + uy * t
        d = math.hypot(x - fx, y - fy)
        if best is None or d < best[0]:
            best = (d, acc + t, (x - fx) * -uy + (y - fy) * ux, (ux, uy), (fx, fy))
        acc += L
    return best


def sub_polyline(pts, s0, s1):
    """Part of a polyline between arc lengths s0 < s1."""
    out = []
    acc = 0.0
    for a, b in zip(pts, pts[1:]):
        L = math.dist(a, b)
        if L < 1e-9:
            continue
        lo, hi = max(s0, acc), min(s1, acc + L)
        if lo <= hi:
            pa = (a[0] + (b[0] - a[0]) * (lo - acc) / L, a[1] + (b[1] - a[1]) * (lo - acc) / L)
            pb = (a[0] + (b[0] - a[0]) * (hi - acc) / L, a[1] + (b[1] - a[1]) * (hi - acc) / L)
            if not out or math.dist(out[-1], pa) > 1e-6:
                out.append(pa)
            out.append(pb)
        acc += L
    return out


def heading_change(pts, s, r):
    """Absolute heading change (radians) of a polyline between arc lengths s - r and s + r."""
    acc = 0.0
    h0 = h1 = None
    for a, b in zip(pts, pts[1:]):
        L = math.dist(a, b)
        if L < 1e-9:
            continue
        h = math.atan2(b[1] - a[1], b[0] - a[0])
        if acc + L >= s - r and h0 is None:
            h0 = h
        if acc <= s + r:
            h1 = h
        acc += L
    if h0 is None or h1 is None:
        return 0.0
    return abs((h1 - h0 + math.pi) % (2 * math.pi) - math.pi)


# ------------------------------------------------------------------------------------------------ give way lines
def giveway_geometry(ctx, p, at_end, major, setback=0.25):
    """Where the minor piece p (approaching its end at_end) meets the kerb of `major`.
    -> (back, C, (lx, ly) line direction, n_out) or None:
       back   = distance from p's end to C along p,
       C      = point on p's centreline 'setback' metres before the major kerb,
       line   = unit direction of the major kerb at C (the give way line runs along it),
       n_out  = unit normal of the line pointing away from the major road (into the minor road)."""
    half = major.width / 2
    L = ctx.polyline_len(p.pts)
    prev = None
    dd = 0.5
    while dd < min(L, half + 25.0):
        q, _ = ctx.point_at_dist_from_end(p.pts, dd, from_end=at_end)
        if q is None:
            break
        pr = proj(major.pts, q[0], q[1])
        if pr is None:
            return None
        gap = pr[0] - half
        if gap >= setback:
            # refine between the previous sample and this one
            if prev is not None and prev[1] < setback:
                f = (setback - prev[1]) / max(gap - prev[1], 1e-6)
                dd = prev[0] + (dd - prev[0]) * f
                q, _ = ctx.point_at_dist_from_end(p.pts, dd, from_end=at_end)
                pr = proj(major.pts, q[0], q[1])
            tx, ty = pr[3]
            fx, fy = pr[4]
            nx, ny = q[0] - fx, q[1] - fy
            n = math.hypot(nx, ny)
            if n < 1e-6:
                return None
            nx, ny = nx / n, ny / n
            # the kerb direction is perpendicular to the normal from the centreline
            lx, ly = -ny, nx
            return dd, q, (lx, ly), (nx, ny)
        prev = (dd, gap)
        dd += 0.25
    return None


def giveway_ends(C, line, minor_dir, e0, e1):
    """End points of a give way line through C running along `line` that spans the minor carriageway between lateral
    offsets e0..e1 (minor_dir = minor travel direction; lateral + = left of travel). None if too oblique."""
    lx, ly = -minor_dir[1], minor_dir[0]
    k = line[0] * lx + line[1] * ly                 # lateral metres per metre along the line
    if abs(k) < 0.5:                                # minor road meets the kerb at < 30 degrees: keep it square
        return None
    a, b = e0 / k, e1 / k
    return (C[0] + line[0] * a, C[1] + line[1] * a), (C[0] + line[0] * b, C[1] + line[1] * b)


# ------------------------------------------------------------------------------------------------ stop signs
def plausible_stops(ctx, mref, stop_nodes, junction_nodes, real_ends, stats):
    """Filter photographed STOP signs / STOP legends. Returns the junction nodes that the kept ones belong to (they
    get a stop line); drops the rest from mref in place."""
    STOP = ("regulatory--stop--g1", "regulatory--stop--g10")
    TXT = "marking--discrete--text--stop"
    osm_stop_pts = [ctx.nodepos[n] for n in stop_nodes if n in ctx.nodepos]
    new_nodes = set()
    keep = []
    for r in mref:
        v = r["v"]
        if v not in STOP and v != TXT:
            keep.append(r)
            continue
        p, (tx, ty) = r["piece"], r["t"]
        x, y = r["x"], r["y"]
        hit = None
        for at_end, nid in ((True, p.nids[-1]), (False, p.nids[0])):
            if nid is None or nid not in junction_nodes or nid not in ctx.nodepos:
                continue
            jx, jy = ctx.nodepos[nid]
            d = math.hypot(jx - x, jy - y)
            ahead = (jx - x) * tx + (jy - y) * ty
            if d > 30 or ahead < -3:
                continue
            arms = real_ends(nid)
            top = max(q.rank for q, _ in arms)
            # on the minor arm: something busier (or as busy, for a crossroads) meets it here
            if p.rank < top or sum(1 for q, _ in arms if q.rank == top) >= 3:
                hit = nid
                break
        if hit is None and any(math.hypot(a - x, b - y) < 30 for a, b in osm_stop_pts):
            hit = "osm"
        if hit is None:
            stats["infer_stop_dropped"] += 1
            continue
        if hit != "osm" and v in STOP:
            new_nodes.add(hit)
        keep.append(r)
    mref[:] = keep
    # a STOP legend needs a stop junction (from a sign or OSM)
    stop_pts = osm_stop_pts + [ctx.nodepos[n] for n in new_nodes]
    out = []
    for r in mref:
        if r["v"] == TXT and not any(math.hypot(a - r["x"], b - r["y"]) < 30 for a, b in stop_pts):
            stats["infer_stop_text_dropped"] += 1
            continue
        out.append(r)
    mref[:] = out
    stats["infer_stop_junctions_from_signs"] = len(new_nodes)
    return new_nodes


# ------------------------------------------------------------------------------------------------ signs
def sign_family(kind):
    if kind is None:
        return None, None
    if kind.startswith("regulatory--maximum-speed-limit-"):
        try:
            return "speed", int(kind.split("limit-")[1].split("--")[0])
        except ValueError:
            return "speed", None
    if kind.startswith("speed:"):
        return "speed", int(kind[6:])
    if kind in ("nsl", "regulatory--end-of-prohibition--g1"):
        return "speed", 60
    if kind == "regulatory--speed-limit-zone--g1":
        return "speed", 20
    if kind in ("stop", "regulatory--stop--g1", "regulatory--stop--g10"):
        return "priority", "stop"
    if kind in ("giveway", "regulatory--yield--g1"):
        return "priority", "giveway"
    if kind in ("noentry", "regulatory--no-entry--g1"):
        return "noentry", None
    return kind, None


def resolve_signs(queue, stop_ok, stats):
    """queue: dicts {kind, x, y, nx, ny, road, src ('mly'/'rule'), rank (more = better evidence), ...} with final
    post positions. Returns the kept ones, with 'stack_on' set for signs that share a post with an earlier one."""
    G = 16.0
    grid = defaultdict(list)
    for i, s in enumerate(queue):
        grid[(int(s["x"] // G), int(s["y"] // G))].append(i)
    dead = set()

    def score(s):
        fam, val = sign_family(s["kind"])
        sc = s.get("rank", 0)
        road = s.get("road")
        if fam == "speed" and val is not None:
            if road is not None and (val == road.mph or (val == 60 and road.mph >= 60)):
                sc += 100
            elif s.get("fits") and val in s["fits"]:
                sc += 60
        if fam == "priority":
            sc += 100 if (val == "stop") == stop_ok(s) else 0
        return sc

    order = sorted(range(len(queue)), key=lambda i: -score(queue[i]))
    for i in order:
        if i in dead:
            continue
        s = queue[i]
        fam, val = sign_family(s["kind"])
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                for j in grid.get((int(s["x"] // G) + a, int(s["y"] // G) + b), ()):
                    if j == i or j in dead:
                        continue
                    t = queue[j]
                    if s["nx"] * t["nx"] + s["ny"] * t["ny"] < 0.7:
                        continue                                  # facing other traffic
                    d = math.hypot(s["x"] - t["x"], s["y"] - t["y"])
                    fam2, val2 = sign_family(t["kind"])
                    if fam2 != fam or fam is None:
                        continue
                    same_road = t.get("road") is s.get("road") or d < 6
                    # across the road from each other (terminal signs come in pairs, one each side)
                    lat = abs((t["x"] - s["x"]) * -s["ny"] + (t["y"] - s["y"]) * s["nx"])
                    if val2 == val and lat > 3.0:
                        continue
                    # the same sign twice for the same traffic within 15 m, or two contradicting ones (20 and 30;
                    # STOP and GIVE WAY) - keep the better one (queue order = best evidence + fits the road)
                    if d < 15 and same_road:
                        dead.add(j)
                        stats["infer_sign_dup_same" if val2 == val else "infer_sign_dup_conflict"] += 1
    kept = [s for i, s in enumerate(queue) if i not in dead]
    # unrelated signs on the same spot for the same traffic: one post, stacked
    kept.sort(key=lambda s: -score(s))
    posts = []
    for s in kept:
        for post in posts:
            h = post[0]
            if math.hypot(s["x"] - h["x"], s["y"] - h["y"]) < 1.2 and s["nx"] * h["nx"] + s["ny"] * h["ny"] > 0.7:
                s["stack_on"] = post[-1]
                s["x"], s["y"] = h["x"], h["y"]
                post.append(s)
                stats["infer_signs_stacked"] += 1
                break
        else:
            posts.append([s])
    return [s for post in posts for s in post]


# ------------------------------------------------------------------------------------------------ yellow lines
def yellow_lines(items, pieces, carriage, polyline_len, paint, stats, max_gap=15.0, join_gap=8.0):
    """items: (piece, sgn, line, in_span flags) for each road side that may get double yellows (line = kerb offset
    polyline, in_span = where the rules want yellows). Paints them with gaps that make sense:
      * a yellow line continues across driveways / parking aisles / tracks and over the joints of its own road;
      * it stops only where a real road meets that kerb;
      * gaps shorter than max_gap between two yellow stretches of the same kerb are filled unless a road joins there;
      * stretches on consecutive pieces of the same kerb are joined across the piece joint (no wedge gaps on bends)."""
    runs = []                                           # (piece, line points)
    for p, sgn, ln, span in items:
        if len(ln) < 2:
            continue
        blk = []
        for x, y in ln:
            hits = pieces_at(carriage, pieces, x, y, 0.4)
            hits.discard(p.idx)
            real = [q for q in (pieces[i] for i in hits)
                    if q.hw != "pedestrian" and not minor_access(q) and q.way != p.way and
                    not (q.tags.get("name") and q.tags.get("name") == p.tags.get("name") and not q.roundabout)]
            blk.append(bool(real))
        keep = [s and not b for s, b in zip(span, blk)]
        stats["infer_yellow_driveway_kept_pts"] += sum(1 for s, b, k in zip(span, blk, keep) if s and k)
        # fill short in-line gaps with no side road in them
        idx = [k for k, v in enumerate(keep) if v]
        if idx:
            acc = [0.0]
            for a, b in zip(ln, ln[1:]):
                acc.append(acc[-1] + math.dist(a, b))
            for a, b in zip(idx, idx[1:]):
                if b - a > 1 and acc[b] - acc[a] < max_gap and not any(blk[a:b + 1]):
                    for k in range(a, b):
                        keep[k] = True
                    stats["infer_yellow_gaps_filled"] += 1
        cur = []
        for pt, k in zip(ln, keep):
            if k:
                cur.append(pt)
            else:
                if len(cur) >= 2:
                    runs.append((p, cur))
                cur = []
        if len(cur) >= 2:
            runs.append((p, cur))
    runs = [r for r in runs if polyline_len(r[1]) >= 4.0]
    # join stretches across piece joints
    ends = []
    for i, (p, pts) in enumerate(runs):
        for e, (a, b) in ((0, (pts[0], pts[1])), (1, (pts[-1], pts[-2]))):
            L = math.dist(a, b) or 1.0
            ends.append((a, ((a[0] - b[0]) / L, (a[1] - b[1]) / L), i, e))
    G = 10.0
    eg = defaultdict(list)
    for k, e in enumerate(ends):
        eg[(int(e[0][0] // G), int(e[0][1] // G))].append(k)
    used = set()
    links = []
    cands = []
    for k, (a, d, i, e) in enumerate(ends):
        for gx in (-1, 0, 1):
            for gy in (-1, 0, 1):
                for m in eg.get((int(a[0] // G) + gx, int(a[1] // G) + gy), ()):
                    if m <= k:
                        continue
                    b, d2, j, e2 = ends[m]
                    if i == j:
                        continue
                    v = (b[0] - a[0], b[1] - a[1])
                    D = math.hypot(*v)
                    if D > join_gap:
                        continue
                    if D > 0.05:
                        fwd = (v[0] * d[0] + v[1] * d[1]) / D
                        back = -(v[0] * d2[0] + v[1] * d2[1]) / D
                        lat = abs(v[0] * -d[1] + v[1] * d[0])
                        if fwd < 0.8 or back < 0.8 or lat > 0.8:
                            continue
                    if d[0] * d2[0] + d[1] * d2[1] > -0.6:               # the two lines must continue each other
                        continue
                    cands.append((D, k, m))
    cands.sort()
    pi, pj = None, None
    for D, k, m in cands:
        if k in used or m in used:
            continue
        a, _, i, _ = ends[k]
        b, _, j, _ = ends[m]
        pi, pj = runs[i][0], runs[j][0]
        if pi.deck is not None or pj.deck is not None:
            continue
        # no real road may join the kerb inside the gap
        bad = False
        for t in (0.25, 0.5, 0.75):
            x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            for q in (pieces[n] for n in pieces_at(carriage, pieces, x, y, 0.4)):
                if q is pi or q is pj or q.hw == "pedestrian" or minor_access(q):
                    continue
                if q.way in (pi.way, pj.way) or (q.tags.get("name") and q.tags.get("name") in
                                                 (pi.tags.get("name"), pj.tags.get("name"))):
                    continue
                bad = True
        if bad:
            continue
        used.add(k)
        used.add(m)
        if D > 0.05:
            links.append((pi, [a, b]))
            stats["infer_yellow_joints_joined"] += 1
    for p, pts in runs + links:
        paint(p, pts)
        stats["yellow_lines"] += 1


# ------------------------------------------------------------------------------------------------ yellow box
def fit_box(poly, main, pieces, offset_line, stats, kerb_inset=0.25, snap=True):
    """Make a yellow box polygon sensible: inside the kerbs, and (for boxes along a road) covering whole lanes of the
    road it sits on. poly: shapely Polygon. main: the road piece the box belongs to."""
    from shapely.geometry import LineString, Polygon
    from shapely.ops import unary_union
    cx, cy = poly.centroid.x, poly.centroid.y
    near = [q for q in pieces if q.drivable and q.deck is None and q.hw != "pedestrian" and
            any(abs(x - cx) < 80 and abs(y - cy) < 80 for x, y in q.pts)]
    carr = unary_union([LineString(q.pts).buffer(q.width / 2, cap_style="flat", join_style="round") for q in near
                        if len(q.pts) >= 2])
    carr = carr.buffer(1.0).buffer(-1.0)              # close slivers between piece ends
    inner = carr.buffer(-kerb_inset)
    out = poly
    # lane snapping along the main road
    pr = [proj(main.pts, x, y) for x, y in poly.exterior.coords]
    if snap and all(r is not None for r in pr):
        s0, s1 = min(r[1] for r in pr), max(r[1] for r in pr)
        t0, t1 = min(r[2] for r in pr), max(r[2] for r in pr)
        w = main.width
        n = (main.lf or 0) + (main.lb or 0)
        if n <= 0:
            n = 1 if main.oneway else 2
        bounds = [-w / 2 + k * w / n for k in range(n + 1)]
        on_road = sum(1 for r in pr if abs(r[2]) <= w / 2 + 0.5) / len(pr)
        if s1 - s0 > 4 and on_road > 0.6:
            a = min(bounds, key=lambda b_: abs(b_ - t0))
            b = min(bounds, key=lambda b_: abs(b_ - t1))
            if b <= a:                                 # narrower than a lane: the whole lane it is in
                k = max(0, min(n - 1, int((((t0 + t1) / 2) + w / 2) // (w / n))))
                a, b = bounds[k], bounds[k + 1]
            seg = sub_polyline(main.pts, s0, s1)
            if len(seg) >= 2:
                band = Polygon(offset_line(seg, a) + offset_line(seg, b)[::-1])
                if not band.is_valid:
                    band = band.buffer(0)
                main_strip = LineString(main.pts).buffer(w / 2, cap_style="flat")
                rest = poly.difference(main_strip)
                out = band.union(rest) if not rest.is_empty and rest.area > 2.0 else band
                if abs(a - t0) > 0.3 or abs(b - t1) > 0.3:
                    stats["infer_box_lane_snapped"] += 1
    before = out.area
    out = out.intersection(inner)
    if before - out.area > 0.5:
        stats["infer_box_kerb_clipped"] += 1
    if out.is_empty:
        return poly.intersection(inner) if not poly.intersection(inner).is_empty else poly
    sm = out.buffer(-0.5, join_style="mitre").buffer(0.5, join_style="mitre")   # no slivers or spikes into corners
    if not sm.is_empty and sm.area > 0.8 * out.area:
        out = sm
    if out.geom_type != "Polygon":
        out = max(out.geoms, key=lambda g: g.area)
    return out.simplify(0.05)


# ---------------------------------------------------------------------------------------------------- crossings
_SAT = []


def _sat():
    if not _SAT:
        try:
            from parking_detect import Sat, SAT
            _SAT.append(Sat(60) if os.path.isdir(SAT) else None)
        except Exception:
            _SAT.append(None)
    return _SAT[0]


def zebra_stripes(x, y, ux, uy, width, search=8.0):
    """How strongly the aerial photo shows zebra stripes across the road near (x, y): the amplitude of the brightness
    across the carriageway at the 1.2 m stripe period (0.6 m stripe + 0.6 m gap, TSRGD 1001.2), best within +-search m
    along the road. None if there is no photo. Tagged zebras score ~6-30 (median 12); plain road ~3-12 (median 5.5),
    so only a high score is evidence - a low one proves nothing (trees, shadow, a node a few metres off)."""
    import numpy as np
    sat = _sat()
    if sat is None:
        return None
    lx, ly = -uy, ux
    hw = width / 2 - 0.4
    if hw < 1.5:
        return None
    lat = np.arange(-hw, hw, 0.15)
    ph = np.exp(-2j * math.pi * lat / 1.2)
    best = 0.0
    for a in np.arange(-search, search + 0.01, 0.5):
        prof = np.zeros(len(lat))
        for b in (-0.9, -0.45, 0.0, 0.45, 0.9):
            rgb = sat.sample(x + ux * (a + b) + lx * lat, y + uy * (a + b) + ly * lat)
            if np.isnan(rgb).any():
                return None
            prof += rgb.mean(1)
        prof /= 5
        best = max(best, float(np.abs(((prof - prof.mean()) * ph).mean()) * 2))
    return best


ZEBRA_PHOTO_SURE = 12.0          # stripes this clear are a zebra whatever OSM says
ZEBRA_PHOTO_BACKED = 8.0         # enough to back up a Mapillary zebra detection


def zebra_ok(p, x, y, ux, uy, explicit, mly_near, stats):
    """Should a crossing here be painted as a zebra?
    explicit: OSM says zebra (crossing_ref / crossing / crossing:markings) - mappers stood there, keep.
    Otherwise (OSM 'uncontrolled' / 'marked', which in the UK is mostly a dropped kerb or a refuge, or a Mapillary
    detection alone): only with the photo's stripes behind it."""
    if explicit:
        stats["infer_zebra_osm"] += 1
        return True
    sc = zebra_stripes(x, y, ux, uy, p.width)
    if sc is not None and (sc >= ZEBRA_PHOTO_SURE or (mly_near and sc >= ZEBRA_PHOTO_BACKED)):
        stats["infer_zebra_photo_confirmed"] += 1
        return True
    stats["infer_zebra_dropped_unconfirmed"] += 1
    return False


def signal_crossing_ok(x, y, mly, stats, r=40.0):
    """A signal-controlled crossing (pelican / puffin / toucan) where Mapillary has driven past (any detections
    within r) but seen no traffic light is not there any more (or never was). No coverage: trust OSM."""
    seen = lights = 0
    for f in mly:
        if abs(f["x"] - x) < r and abs(f["y"] - y) < r and math.hypot(f["x"] - x, f["y"] - y) < r:
            seen += 1
            if f["v"].startswith("object--traffic-light") or f["v"] == "marking--discrete--stop-line":
                lights += 1
    if lights or seen < 4:
        stats["infer_signal_crossing_kept"] += 1
        return True
    stats["infer_signal_crossing_dropped_no_lights"] += 1
    return False
