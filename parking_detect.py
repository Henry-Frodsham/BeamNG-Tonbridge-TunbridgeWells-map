"""Where do people actually park? Scan the aerial photo along both kerbs of every town road and find runs of
car-sized 'not asphalt' blobs in the kerbside lane -> cache3/parking_obs.json, which build3.py turns into BeamNG
parking spots (levels/tunbridge_wells/city.sites.json, used by the game's own parked-traffic system).

    python parking_detect.py                 # needs cache3/review/t_*.json (a build) and cache3/sat (sat_fetch.py)
    python parking_detect.py --debug X Y     # writes cache3/parking_debug.png: 120 m crop around X,Y with the runs

The photo is a single snapshot, so this is "where cars were parked that day" - good evidence of where kerbside
parking is normal. Runs are then cut back from junction mouths / yellow lines by the build.
"""
import json, math, os, sys
from collections import OrderedDict
import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
SAT = os.path.join(HERE, "cache3", "sat")
REV = os.path.join(HERE, "cache3", "review")
OUT = os.path.join(HERE, "cache3", "parking_obs.json")
T, PX = 500, 1667
MPP = T / PX
URBAN_MIN = 15          # OSM buildings in the 250 m square around the road
PARK_HW = {"residential", "unclassified", "tertiary", "living_street"}     # main roads: OSM parking tags only
                                                                           # (photo runs there were mostly kerb edges)


class Sat:
    def __init__(self, n=40):
        self.c = OrderedDict()
        self.n = n

    def tile(self, ix, iy):
        k = (ix, iy)
        if k in self.c:
            self.c.move_to_end(k)
            return self.c[k]
        fn = os.path.join(SAT, f"s_{ix}_{iy}.jpg")
        a = np.asarray(Image.open(fn).convert("RGB"), dtype=np.float32) if os.path.exists(fn) else None
        self.c[k] = a
        if len(self.c) > self.n:
            self.c.popitem(last=False)
        return a

    def sample(self, xs, ys):
        """RGB at level points (nan where no photo)."""
        out = np.full((len(xs), 3), np.nan, np.float32)
        ix = np.floor(xs / T).astype(int)
        iy = np.floor(ys / T).astype(int)
        for k in set(zip(ix.tolist(), iy.tolist())):
            a = self.tile(*k)
            if a is None:
                continue
            m = (ix == k[0]) & (iy == k[1])
            px = np.clip(((xs[m] - k[0] * T) / MPP).astype(int), 0, PX - 1)
            py = np.clip(((k[1] * T + T - ys[m]) / MPP).astype(int), 0, PX - 1)
            out[m] = a[py, px]
        return out


def resample(pts, step):
    out = [pts[0]]
    acc = 0.0
    for a, b in zip(pts, pts[1:]):
        L = math.dist(a, b)
        if L < 1e-9:
            continue
        d = step - acc
        while d <= L:
            t = d / L
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
            d += step
        acc = L - (d - step)
    if math.dist(out[-1], pts[-1]) > step * 0.3:
        out.append(pts[-1])
    return np.array(out)


def normals(P):
    d = np.zeros_like(P)
    d[1:-1] = P[2:] - P[:-2]
    d[0] = P[1] - P[0]
    d[-1] = P[-1] - P[-2]
    n = np.linalg.norm(d, axis=1, keepdims=True) + 1e-9
    d /= n
    return np.stack([-d[:, 1], d[:, 0]], 1), d          # left normal, tangent


def classify(rgb, ref):
    """-> (car-ish, car highlight/colour) per pixel. rgb (N, 3), ref (N, 3) local asphalt colour.
    Tuned on Judd Road / Silverdale Road (most parked cars in the photo are dark grey, black or silver). Shadows are
    only ever darker and grey, so a run must also contain highlights or colour to count."""
    br = rgb.mean(1)
    rb = ref.mean(1)
    cdiff = np.linalg.norm((rgb - br[:, None]) - (ref - rb[:, None]), axis=1)
    green = (rgb[:, 1] > rgb[:, 0] + 6) & (rgb[:, 1] > rgb[:, 2] + 2)       # tree canopy / verge
    any_ = ((np.abs(br - rb) > 24) | (cdiff > 22)) & ~green
    lit = ((br > rb + 30) | (cdiff > 26)) & ~green
    return any_, lit


class Urban:
    """Building count within ~100 m (OSM footprints), to keep parking to built-up streets."""
    def __init__(self):
        from pyproj import Transformer
        tr = Transformer.from_crs("EPSG:4326", "EPSG:27700", always_xy=True)
        bl = json.load(open(os.path.join(HERE, "cache3", "buildings.json")))
        bl = next(iter(bl.values())) if isinstance(bl, dict) else bl
        lon = np.array([np.mean([g["lon"] for g in b["geometry"] if g]) for b in bl if b.get("geometry")])
        lat = np.array([np.mean([g["lat"] for g in b["geometry"] if g]) for b in bl if b.get("geometry")])
        e, n = tr.transform(lon, lat)
        self.c = 50.0
        x, y = (np.asarray(e) - 558500 + 8192) / self.c, (np.asarray(n) - 142600 + 8192) / self.c
        H = np.zeros((int(16384 / self.c) + 1,) * 2)
        ok = (x >= 0) & (y >= 0) & (x < H.shape[1]) & (y < H.shape[0])
        np.add.at(H, (y[ok].astype(int), x[ok].astype(int)), 1)
        from scipy import ndimage
        self.H = ndimage.uniform_filter(H, 5) * 25            # buildings in the 250 m square around

    def __call__(self, x, y):
        i, j = int((y + 8192) / self.c), int((x + 8192) / self.c)
        return self.H[min(max(i, 0), self.H.shape[0] - 1), min(max(j, 0), self.H.shape[1] - 1)]


def road_runs(r, sat):
    """[(side, [(x, y)...] where the cars sit, occupancy)] for one road piece."""
    pts = [tuple(q) for q in r["pts"]]
    if len(pts) < 2:
        return []
    P = resample(pts, 1.0)
    if len(P) < 6:
        return []
    N, D = normals(P)
    w = r["w"]
    cs = []
    for o in (-0.8, -0.4, 0.0, 0.4, 0.8):
        q = P + N * o
        cs.append(sat.sample(q[:, 0], q[:, 1]))
    CS = np.stack(cs)                                       # (5, n, 3)
    C = np.nanmedian(CS, axis=0)
    if np.isnan(C).all():
        return []
    ref = np.empty_like(C)
    for i in range(len(P)):
        ref[i] = np.nanmedian(C[max(0, i - 12): i + 13], axis=0)
    okr = ~np.isnan(ref).any(1)
    # the centre must look like clear asphalt: grey, and mostly not 'car' (else the centreline is off the road,
    # or the whole road is in shadow / under trees)
    cen = np.zeros(len(P))
    for k in range(CS.shape[0]):
        ok = okr & ~np.isnan(CS[k]).any(1)
        a_, _ = classify(np.where(ok[:, None], CS[k], 0), np.where(ok[:, None], ref, 0))
        cen += a_ & ok
    cen /= CS.shape[0]
    grey = np.abs(ref - ref.mean(1, keepdims=True)).max(1) < 14
    out = []
    for side in (1, -1):
        offs = np.arange(1.2, w / 2 + 0.45, 0.3)       # 1.2 m off the centreline to just past the modelled kerb
        if len(offs) < 3:
            continue
        hits = np.zeros((len(offs), len(P)))
        lit = np.zeros(len(P))
        cnt = np.zeros(len(P))
        for j, o in enumerate(offs):
            for a in (-0.5, 0.0, 0.5):
                q = P + N * side * o + D * a
                rgb = sat.sample(q[:, 0], q[:, 1])
                ok = ~np.isnan(rgb).any(1) & okr
                h1 = np.zeros(len(P), bool)
                h2 = np.zeros(len(P), bool)
                h1[ok], h2[ok] = classify(rgb[ok], ref[ok])
                hits[j] += h1
                lit += h2
                if j == 0:
                    cnt += ok
        cnt = np.maximum(cnt, 1)
        frac = hits.sum(0) / (cnt * len(offs))
        litf = lit / (cnt * len(offs))
        on = (frac >= 0.4) & (cen <= 0.2) & grey
        idx = np.flatnonzero(on)
        if not len(idx):
            continue
        groups = np.split(idx, np.flatnonzero(np.diff(idx) > 2) + 1)    # close gaps of <= 1.5 m between cars
        for g in groups:
            if len(g) < 4:                                             # >= 3.5 m: at least a car
                continue
            i0, i1 = max(0, g[0] - 1), min(len(P) - 1, g[-1] + 1)
            if litf[i0:i1 + 1].mean() < 0.10 or cen[i0:i1 + 1].mean() > 0.12:
                continue
            prof = hits[:, i0:i1 + 1].sum(1)
            o = float((offs * prof).sum() / max(prof.sum(), 1e-6))      # where the cars actually sit
            o = min(o, w / 2 - 0.9)                                    # but on the modelled carriageway
            line = P[i0:i1 + 1] + N[i0:i1 + 1] * side * o
            out.append((side, [(round(float(x), 2), round(float(y), 2)) for x, y in line],
                        round(float(frac[i0:i1 + 1].mean()), 2)))
    return out


def main():
    roads = []
    for fn in os.listdir(REV):
        if fn.startswith("t_"):
            roads += json.load(open(os.path.join(REV, fn))).get("road", [])
    urban = Urban()
    roads = [r for r in roads if r["hw"] in PARK_HW and r["w"] >= 4.8
             and r.get("urban", True) and urban(*r["pts"][len(r["pts"]) // 2]) >= URBAN_MIN]
    roads.sort(key=lambda r: (math.floor(r["pts"][0][1] / T), math.floor(r["pts"][0][0] / T)))
    sat = Sat()
    res = []
    total = 0.0
    for k, r in enumerate(roads):
        for side, line, occ in road_runs(r, sat):
            L = sum(math.dist(a, b) for a, b in zip(line, line[1:]))
            total += L
            res.append({"osm": r.get("osm"), "side": side, "pts": line, "occ": occ, "len": round(L, 1),
                        "hw": r["hw"], "w": r["w"], "oneway": r.get("oneway", False)})
        if k % 500 == 0:
            print(f"  {k}/{len(roads)} roads, {len(res)} runs, {total / 1000:.1f} km", flush=True)
    json.dump(res, open(OUT, "w"), separators=(",", ":"))
    print(f"parking: {len(res)} kerbside runs, {total / 1000:.1f} km, ~{int(total / 6)} cars -> {OUT}")


def debug(x, y, R=60):
    sat = Sat()
    x0, y0 = x - R, y - R
    n = int(2 * R / MPP)
    xs, ys = np.meshgrid(x0 + (np.arange(n) + 0.5) * MPP, y0 + 2 * R - (np.arange(n) + 0.5) * MPP)
    img = sat.sample(xs.ravel(), ys.ravel()).reshape(n, n, 3)
    im = Image.fromarray(np.nan_to_num(img).astype(np.uint8)).resize((n * 2, n * 2))
    dr = ImageDraw.Draw(im)
    tf = lambda q: ((q[0] - x0) / MPP * 2, (y0 + 2 * R - q[1]) / MPP * 2)
    for fn in os.listdir(REV):
        if not fn.startswith("t_"):
            continue
        for r in json.load(open(os.path.join(REV, fn))).get("road", []):
            if r["hw"] not in PARK_HW or r["w"] < 4.8:
                continue
            if min(math.dist(q, (x, y)) for q in r["pts"]) > R * 1.5:
                continue
            dr.line([tf(q) for q in r["pts"]], fill=(255, 255, 0), width=1)
            for side, line, occ in road_runs(r, sat):
                dr.line([tf(q) for q in line], fill=(255, 0, 255), width=5)
    fn = os.path.join(HERE, "cache3", "parking_debug.png")
    im.save(fn)
    print(fn)


if __name__ == "__main__":
    if "--debug" in sys.argv:
        k = sys.argv.index("--debug")
        debug(float(sys.argv[k + 1]), float(sys.argv[k + 2]))
    else:
        main()
