"""What the street photos show (road_observations.py -> cache3/survey/observed.json), looked up while building.
Rules in uk_road.py only fill in where there is no photo."""
import json, math, os
from collections import defaultdict
import numpy as np

_DATA = {}
# median kerb-to-kerb width of the photographed two-way roads per class: (in town, outside)
CLASS_W = {"trunk": (7.6, 7.0), "primary": (6.9, 6.5), "secondary": (6.6, 6.0), "tertiary": (6.0, 5.6), "unclassified": (5.8, 4.3)}
LIDAR_SHORT = 0.4          # LIDAR kerb-to-kerb reads short on main roads (37 ways against photos, checked in the aerial photo)


def load(path):
    if path not in _DATA:
        d = json.load(open(path)) if os.path.exists(path) else {"samples": [], "widths": {}}
        by = defaultdict(list)
        for s in d["samples"]:
            by[s["way"]].append(s)
        _DATA[path] = (by, d["widths"])
    return _DATA[path]


def apply_widths(path, pieces, stats, tol=1.6):
    """Kerb-to-kerb width measured in the photos. Beats the road-class guess and the LIDAR / parcel estimates (LIDAR
    reads ~0.7 m narrow against the kerbs in the aerial photo, sometimes metres wide where a bank follows); never a surveyed (tagged) or hand-set width."""
    _, W = load(path)
    for p in pieces:
        w = W.get(str(p.way))
        if not w or not p.drivable or p.oneway or getattr(p, "wsrc", "guess") in ("tag", "hand") or p.tags.get("width"):
            continue
        wd, n, spread = w
        if n < 6 or spread > tol or not 2.8 <= wd <= 14:
            continue
        src = getattr(p, "wsrc", "guess")
        if src != "guess" and (n < 8 or abs(wd - p.width) < 0.4):
            continue
        stats["widths_from_photos"] += 1
        stats["widths_photo_change_dm"] += int(abs(wd - p.width) * 10)
        p.width, p.wsrc = wd, "photo"
    # roads nobody photographed: the same road measured elsewhere, else the median measured for its class (the old
    # class figures were 1 - 2 m too wide: a B road is ~6 m here, not 7.5)
    known = defaultdict(list)
    for p in pieces:
        if getattr(p, "wsrc", "guess") == "photo":
            known[(p.tags.get("name") or p.tags.get("ref"), p.hw)].append((p.width, p.pts[len(p.pts) // 2]))
    for p in pieces:
        src = getattr(p, "wsrc", "guess")
        if not p.drivable or p.oneway or p.roundabout or p.tags.get("width") or p.lanes > 2 or \
                p.hw.endswith("_link") or p.hw not in CLASS_W:
            continue
        if src == "lidar" and p.hw != "unclassified":
            p.width += LIDAR_SHORT
            stats["widths_lidar_corrected"] += 1
        elif src == "guess":
            x, y = p.pts[len(p.pts) // 2]
            near = [(math.dist((x, y), q), w) for w, q in known.get((p.tags.get("name") or p.tags.get("ref"), p.hw), ())]
            near = [w for d, w in sorted(near)[:3] if d < 2500]
            p.width = float(np.median(near)) if near else CLASS_W[p.hw][0 if p.urban else 1]
            p.wsrc = "photo_near" if near else "class"
            stats["widths_same_road" if near else "widths_class_median"] += 1


def centre_classes(path, p, rs, stats, reach=20.0):
    """For each point of rs (piece order): None (not photographed) or a class:
    'N' unmarked, 'C' centre line, 'H' hazard line, ('D', solid_left, solid_right) double white, left/right of the
    piece direction (the line nearer to traffic going WITH the piece is the left one)."""
    by, _ = load(path)
    S = by.get(p.way)
    out = [None] * len(rs)
    if not S:
        return out
    S = [s for s in S if s.get("c") and s["c"] != "S"]
    if not S:
        return out
    X = np.array([(s["x"], s["y"]) for s in S])
    newest = max(s["yr"] for s in S)
    age = np.array([0.6 ** max(newest - s["yr"], 0) for s in S])
    for k, (x, y) in enumerate(rs):
        d = np.hypot(X[:, 0] - x, X[:, 1] - y)
        near = np.flatnonzero(d < reach)
        if len(near) < 2:
            continue
        w = age[near] * np.exp(-(d[near] / 9.0) ** 2)
        tot = w.sum()
        if tot < 0.25:
            continue
        v = defaultdict(float)
        duty = dl = dr = wl = wr = 0.0
        a, b = rs[max(k - 1, 0)], rs[min(k + 1, len(rs) - 1)]
        for j, wj in zip(near, w):
            s = S[j]
            c = s["c"]
            v["M" if c in "CH" else c] += wj
            if c in "CH":
                duty += wj * s["d"]
            elif c == "D":
                fwd = s["t"][0] * (b[0] - a[0]) + s["t"][1] * (b[1] - a[1]) > 0
                n, f = s["nf"]
                l_, r_ = (n, f) if fwd else (f, n)
                dl += wj * l_
                dr += wj * r_
        # double lines are often misread as one (glare, worn paint) but one is hardly ever read as two: on the A21 the
        # share is 40 - 60 % where they are and ~0 where they are not
        if v["D"] >= 0.25 * tot and sum(S[j]["c"] == "D" for j in near) >= 3:
            q = v["D"]
            out[k] = ("D", dl / q > 0.55, dr / q > 0.55)
            if not (out[k][1] or out[k][2]):
                out[k] = "H"
        elif v["M"] >= 0.4 * tot:
            out[k] = "H" if duty / v["M"] > 0.5 else "C"
        elif v["N"] >= 0.8 * tot and len(near) >= (5 if p.tags.get("highway") in ("trunk", "primary", "secondary") else 3):
            out[k] = "N"
    # one stray stretch shorter than ~14 m between two alike is a misreading
    k = 0
    while k < len(out):
        j = k
        while j + 1 < len(out) and out[j + 1] == out[k]:
            j += 1
        if k > 0 and j + 1 < len(out) and j - k < 7 and out[k - 1] == out[j + 1] and out[k - 1] is not None:
            for q in range(k, j + 1):
                out[q] = out[k - 1]
        k = j + 1
    stats["centre_line_observed_pts"] += sum(c is not None for c in out)
    return out


def edge_lines(path, p, sgn, pts, stats, reach=30.0):
    """White line along the kerb on the left (sgn 1) or right (-1) of piece p: per point True / False as
    photographed by traffic on that side, None where nobody looked."""
    S = [s for s in load(path)[0].get(p.way, ()) if s.get("l") is not None]
    out = [None] * len(pts)
    if len(S) < 3:
        return out
    X = np.array([(s["x"], s["y"], s["t"][0], s["t"][1], s["l"], s["yr"]) for s in S], float)
    age = 0.6 ** (X[:, 5].max() - X[:, 5])
    for k, (x, y) in enumerate(pts):
        a, b = pts[max(k - 1, 0)], pts[min(k + 1, len(pts) - 1)]
        d = np.hypot(X[:, 0] - x, X[:, 1] - y)
        m = (d < reach) & ((X[:, 2] * (b[0] - a[0]) + X[:, 3] * (b[1] - a[1])) * sgn > 0)
        if m.sum() < 3:
            continue
        w = age[m] * np.exp(-(d[m] / 15.0) ** 2)
        yes = float((w * (X[m, 4] > 0.45)).sum() / w.sum())
        out[k] = True if yes > 0.6 else False if yes < 0.25 else None
    stats["edge_line_observed_pts"] += sum(o is not None for o in out)
    return out
