"""Choose and download the street photos the marking survey needs: for every drivable road piece and direction of
travel, one forward-looking photo every STEP metres (newest first). Needs fetch_mapillary_images.py and one full build
(road geometry from cache3/review). -> cache3/survey/frames.json + cache3/mly_photos/<id>.jpg"""
import glob, json, math, os, sys, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
C3 = os.path.join(HERE, "cache3")
PH = os.path.join(C3, "mly_photos")
STEP = 5.0
SKIP = ("service", "track", "pedestrian")


def roads():
    seen, out = set(), []
    for f in sorted(glob.glob(os.path.join(C3, "review", "t_*.json"))):
        for r in json.load(open(f))["road"]:
            k = (r["osm"], tuple(r["pts"][0]), tuple(r["pts"][-1]))
            if k not in seen:
                seen.add(k)
                out.append(r)
    return out


def choose():
    from pyproj import Transformer
    from scipy.spatial import cKDTree
    R = [r for r in roads() if r["hw"] not in SKIP]
    pts, tan, ref = [], [], []
    for k, r in enumerate(R):
        P = np.array(r["pts"], float)
        d = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
        s = np.arange(0, d[-1], 1.0)
        if len(s) < 3:
            continue
        x, y = np.interp(s, d, P[:, 0]), np.interp(s, d, P[:, 1])
        tx, ty = np.gradient(x), np.gradient(y)
        n = np.hypot(tx, ty) + 1e-9
        pts.append(np.c_[x, y]); tan.append(np.c_[tx / n, ty / n]); ref.append(np.c_[np.full(len(s), k), s])
    pts, tan, ref = map(np.vstack, (pts, tan, ref))
    I = json.load(open(os.path.join(C3, "mapillary_images.json")))
    g = np.array([i["computed_geometry"]["coordinates"] for i in I])
    e, n = Transformer.from_crs(4326, 27700, always_xy=True).transform(g[:, 0], g[:, 1])
    X = np.c_[e - 558500 - 0.16, n - 142600 - 0.08]
    h = np.radians([i["computed_compass_angle"] for i in I])
    D = np.c_[np.sin(h), np.cos(h)]
    T = cKDTree(pts)
    dist, near = T.query(X, k=12, distance_upper_bound=9.0)
    cell = {}
    for j, i in enumerate(I):
        best = None
        for d, q in zip(dist[j], near[j]):
            if not np.isfinite(d):
                break
            c = float(tan[q] @ D[j])
            if abs(c) > 0.93 and (best is None or d < best[0]):       # looks along this road
                best = (d, q, 1 if c > 0 else -1)
        if best is None or i["height"] < 700:
            continue
        d, q, sg = best
        k, s = int(ref[q][0]), float(ref[q][1])
        yr = i["captured_at"]
        key = (k, sg, int(s // STEP))
        sc = (yr // 31_536_000_000, -d)
        if key not in cell or sc > cell[key][0]:
            cell[key] = (sc, {"id": i["id"], "road": k, "s": round(s, 1), "sg": sg, "x": round(float(X[j][0]), 2),
                              "y": round(float(X[j][1]), 2), "a": i["computed_compass_angle"], "rot": i["computed_rotation"],
                              "cam": i["camera_parameters"], "t": yr, "seq": i["sequence"], "wh": [i["width"], i["height"]]})
    F = [v[1] for v in cell.values()]
    os.makedirs(os.path.join(C3, "survey"), exist_ok=True)
    json.dump({"roads": R, "frames": F}, open(os.path.join(C3, "survey", "frames.json"), "w"))
    return F


def download(ids):
    tok = open(os.path.join(HERE, "mapillary_token.txt")).read().strip()
    os.makedirs(PH, exist_ok=True)
    todo = [i for i in ids if not os.path.exists(os.path.join(PH, i + ".jpg"))]
    done, lock, bad = [0], threading.Lock(), []

    def batch(b):
        for t in range(5):
            try:
                rq = urllib.request.Request("https://graph.mapillary.com/?ids=" + ",".join(b) + "&fields=thumb_1024_url",
                                            headers={"Authorization": "OAuth " + tok})
                urls = json.load(urllib.request.urlopen(rq, timeout=60))
                break
            except Exception as e:
                err = type(e).__name__
                time.sleep(2 * (t + 1))
        else:
            bad.append(err)
            return
        for i in b:
            u = urls.get(i, {}).get("thumb_1024_url")
            for t in range(3):
                try:
                    raw = urllib.request.urlopen(u, timeout=60).read()
                    fn = os.path.join(PH, i + ".jpg")
                    open(fn + ".tmp", "wb").write(raw)
                    os.replace(fn + ".tmp", fn)
                    break
                except Exception:
                    time.sleep(1 + t)
            else:
                bad.append(i)
        with lock:
            done[0] += len(b)
            if done[0] % 1000 < len(b):
                print(f"  {done[0]}/{len(todo)}", flush=True)
    with ThreadPoolExecutor(24) as ex:
        list(ex.map(batch, [todo[k:k + 20] for k in range(0, len(todo), 20)]))
    print(f"photos: {len(todo)} wanted, {len(bad)} failed", bad[:3])


if __name__ == "__main__":
    F = choose()
    from collections import Counter
    print(len(F), "frames on", len({f["road"] for f in F}), "road pieces", Counter(time.gmtime(f["t"] / 1000).tm_year for f in F))
    if "--choose" not in sys.argv:
        download([f["id"] for f in F])
