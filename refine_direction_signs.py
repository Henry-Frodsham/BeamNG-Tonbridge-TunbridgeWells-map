"""Better positions for data/direction_signs.json. Mapillary's own position of a sign is good across the line of sight but
sometimes 10 - 30 m out along it. This fits the sight lines of every photo that shows the sign (camera position, compass,
where the sign is in the picture) and its size in them, off the carriageways as built (cache3/review/: run a build first).
Tested on photos kept out of the fit (167 signs): bearing misfit 0.70 -> 0.36, size misfit 0.96 -> 0.75. Preferring places
close to a road made both worse - do not add it. Writes x, y back; Mapillary's position is kept as "raw".

  python refine_direction_signs.py           (photo-survey environment: needs mapbox_vector_tile, numpy, pyproj)"""
import glob, json, math, os
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from pyproj import Transformer

from fetch_mapillary_signs import api, bbox

FN = "data/direction_signs.json"
CACHE = "cache3/survey/dir_rays.json"
TF = Transformer.from_crs(4326, 27700, always_xy=True)


def rays(fid):
    """[[camera x, y, bearing, sign width in the picture (radians), captured_at]]"""
    r = api(f"{fid}/detections?fields=image{{id,width,height,captured_at,computed_geometry,computed_compass_angle,"
            "camera_type,camera_parameters},geometry")
    out = []
    for d in r.get("data", []):
        i = d["image"]
        if "computed_geometry" not in i or i.get("computed_compass_angle") is None:
            continue
        b = bbox(d["geometry"])
        u0, u1 = b[0], b[2]
        if u0 < 0.004 or u1 > 0.996:
            continue                                    # cut off by the picture edge
        if i.get("camera_type") in ("spherical", "equirectangular"):
            f = lambda u: (u - 0.5) * 2 * math.pi
        else:
            foc = (i.get("camera_parameters") or [0.85])[0] or 0.85
            k = i["width"] / max(i["width"], i["height"])
            f = lambda u: math.atan((u - 0.5) * k / foc)
        E, N = TF.transform(*i["computed_geometry"]["coordinates"])
        out.append([E - 558500, N - 142600, i["computed_compass_angle"] + math.degrees(f((u0 + u1) / 2)), f(u1) - f(u0), i["captured_at"]])
    return out


def roads():
    G = defaultdict(list)
    for fn in glob.glob("cache3/review/t_*.json"):
        for r in json.load(open(fn))["road"]:
            if r["hw"] in ("track", "footway", "path", "steps", "cycleway", "bridleway"):
                continue
            for a, b in zip(r["pts"], r["pts"][1:]):
                n = max(1, int(math.dist(a, b) // 25))
                for c in {(int((a[0] + (b[0] - a[0]) * k / n) // 40), int((a[1] + (b[1] - a[1]) * k / n) // 40)) for k in range(n + 1)}:
                    G[c].append((a, b, r["w"] / 2))
    return G


def edge_dist(G, X, Y):
    """Distance outside the nearest carriageway edge (negative on the road) for arrays of points."""
    out = np.full(X.shape, 60.0)
    segs = {s for i in range(int(X.min() // 40) - 1, int(X.max() // 40) + 2) for j in range(int(Y.min() // 40) - 1, int(Y.max() // 40) + 2)
            for s in ((tuple(a), tuple(b), w) for a, b, w in G.get((i, j), ()))}
    for (ax, ay), (bx, by), w in segs:
        dx, dy = bx - ax, by - ay
        t = np.clip(((X - ax) * dx + (Y - ay) * dy) / max(dx * dx + dy * dy, 1e-9), 0, 1)
        out = np.minimum(out, np.hypot(X - ax - t * dx, Y - ay - t * dy) - w)
    return out


def solve(e, R, G):
    """Least squares over a grid round Mapillary's position: bearings (compass ~2.5 deg, camera ~1.5 m) and the sign's
    size (width in the picture x distance must give the same sign in every photo)."""
    x0, y0 = e.get("raw", [e["x"], e["y"]])
    R = [r for r in R if 2 < math.hypot(r[0] - x0, r[1] - y0) < 120]
    if len(R) < 3:
        return None
    g = np.arange(-45, 45.1, 0.75)
    X, Y = np.meshgrid(x0 + g, y0 + g)
    c, V = np.zeros(X.shape), []
    for cx, cy, brg, w, _ in R:
        D = np.maximum(np.hypot(X - cx, Y - cy), 1.0)
        b = np.degrees(np.arctan2(X - cx, Y - cy)) - brg
        b = (b + 180) % 360 - 180
        c += np.minimum((b / np.hypot(2.5, np.degrees(1.5 / np.maximum(D, 3)))) ** 2, 9)
        o = np.abs((np.degrees(np.arctan2(cx - X, cy - Y)) - e["dir"] + 180) % 360 - 180)
        V.append(np.log(max(w, 1e-4) * D / np.cos(np.radians(np.minimum(o, 70)))))
    V = np.array(V)
    c += np.minimum(((V - np.median(V, axis=0)) / 0.15) ** 2, 9).sum(axis=0)
    d = edge_dist(G, X, Y)
    t = c * min(1.0, 6 / len(R)) + ((X - x0) ** 2 + (Y - y0) ** 2) / 400 + np.where(d < 0, 25 * d * d, 0)
    k = np.unravel_index(np.argmin(t), t.shape)
    return float(X[k]), float(Y[k]), float(d[k]), float(c[k] / len(R))


def near_edge(G, x, y, brg):
    """Vector from (x, y) to the closest road edge if (x, y) is off the road, None without a road within
    70 m; further than 20 m off it has to run the way the sign faces (bearing brg)."""
    best = None
    for i in range(-2, 3):
        for j in range(-2, 3):
            for (ax, ay), (bx, by), w in G.get((int(x // 40) + i, int(y // 40) + j), ()):
                dx, dy = bx - ax, by - ay
                t = min(1, max(0, ((x - ax) * dx + (y - ay) * dy) / max(dx * dx + dy * dy, 1e-9)))
                vx, vy = ax + t * dx - x, ay + t * dy - y
                D = math.hypot(vx, vy)
                turn = (math.degrees(math.atan2(dx, dy)) - brg + 90) % 180 - 90
                if D > 20 and abs(turn) > 35:
                    continue
                if best is None or D - w < best[0]:
                    k = max(0.0, D - w * 0.5) / max(D, 1e-9)          # to the middle of a lane
                    best = (D - w, vx * k, vy * k)
    return best if best and best[0] < 70 else None


def to_road(e, R, G):
    """Two known faults: a drive whose GPS track runs beside the road (its signs are off by the same amount), and a sign
    only seen from far away, whose distance is weak: slid along the line of sight to the verge. False = no road here."""
    x, y = e["x"], e["y"]
    one = lambda x, y: float(edge_dist(G, np.array([x]), np.array([y]))[0])
    if one(x, y) < 10:
        return True
    cams = [near_edge(G, r[0], r[1], e["dir"]) for r in R]
    if R and sum(c is None for c in cams) > len(cams) / 2:
        return False
    cams = [c for c in cams if c]
    off = float(np.median([c[0] for c in cams])) if cams else 0.0
    if off > 8:
        sx, sy = float(np.median([c[1] for c in cams])), float(np.median([c[2] for c in cams]))
        x, y = x + sx, y + sy
        R = [[r[0] + sx, r[1] + sy] + r[2:] for r in R]
        e["fix"] = "gps"
    if R and one(x, y) > 10:
        r = min(R, key=lambda r: math.hypot(r[0] - x, r[1] - y))
        D = math.hypot(r[0] - x, r[1] - y)
        if D > 18:
            u = ((x - r[0]) / D, (y - r[1]) / D)
            c = [(abs(t - D), t) for t in np.arange(8, D + 25, 0.5) if 0.3 < one(r[0] + u[0] * t, r[1] + u[1] * t) < 5]
            if c:
                t = min(c)[1]
                x, y = r[0] + u[0] * t, r[1] + u[1] * t
                e["fix"] = e.get("fix", "") + "verge"
    e["x"], e["y"] = round(float(x), 1), round(float(y), 1)
    return one(x, y) < 38


def main():
    J = json.load(open(FN, encoding="utf8"))
    ids = [i for e in J["signs"] for i in e["ids"]]
    C = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    todo = [i for i in ids if i not in C]

    def get(i):
        try:
            return i, rays(i)
        except Exception as ex:
            print(i, type(ex).__name__)
            return i, None
    with ThreadPoolExecutor(12) as ex:
        C.update({i: r for i, r in ex.map(get, todo) if r is not None})
    json.dump(C, open(CACHE, "w"))
    G = roads()
    before, after, fit, moved, kept = [], [], [], [], 0
    gone = []
    for e in J["signs"]:
        raw = e.get("raw", [e["x"], e["y"]])
        e.pop("fix", None)
        before.append(float(edge_dist(G, np.array([raw[0]]), np.array([raw[1]]))[0]))
        R = max((C.get(i, []) for i in e["ids"]), key=len)              # one plate: its sizes must be comparable
        s = solve(e, R, G)
        if s is None or s[3] > 9:                       # too few photos, or they do not agree with each other
            kept += 1
            e["x"], e["y"] = raw
        else:
            e["x"], e["y"] = round(s[0], 1), round(s[1], 1)
            fit.append(s[3])
        e["raw"] = raw
        if not to_road(e, R, G):
            gone.append(e)
            continue
        after.append(float(edge_dist(G, np.array([e["x"]]), np.array([e["y"]]))[0]))
        moved.append(math.dist(raw, (e["x"], e["y"])))
    J["signs"] = [e for e in J["signs"] if e not in gone]
    print("dropped, no road near:", [(e["raw"], e["spec"][:40]) for e in gone])
    print("fixes", {k: sum(e.get("fix") == k for e in J["signs"]) for k in ("gps", "verge", "gpsverge")})
    q = lambda v: [round(float(x), 1) for x in np.percentile(v, [10, 25, 50, 75, 90, 97])]
    print("signs", len(J["signs"]), "left as they were", kept)
    print("metres from road edge, before", q(before), "\n                      after ", q(after))
    print("moved", q(moved), "| misfit", q(fit))
    with open(FN, "w", encoding="utf8", newline="\n") as f:
        f.write('{"_doc": ' + json.dumps(J["_doc"].split(" raw =")[0] + " raw = Mapillary's own position before refine_direction_signs.py.", ensure_ascii=False) + ',\n "signs": [\n' +
                ",\n".join("  " + json.dumps(e, ensure_ascii=False) for e in J["signs"]) + "\n]}\n")


if __name__ == "__main__":
    main()
