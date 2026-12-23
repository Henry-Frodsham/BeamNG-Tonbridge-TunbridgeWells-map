"""Index of every Mapillary photo in the map: position, heading, camera model and pose (no pixels).
-> cache3/mapillary_images.json  (one row per image; used by the photo surveys)"""
import json, os, threading, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from fetch3 import osm_bbox, CACHE

HERE = os.path.dirname(os.path.abspath(__file__))
TOK = open(os.path.join(HERE, "mapillary_token.txt")).read().strip()
OUT = os.path.join(CACHE, "mapillary_images")
FIELDS = ("id,captured_at,sequence,is_pano,width,height,camera_type,camera_parameters,computed_geometry,"
          "computed_compass_angle,computed_rotation,computed_altitude,geometry,compass_angle,make,model")
STEP = 0.004          # degrees; the images endpoint only answers for small boxes


def get(bb):
    q = {"access_token": TOK, "fields": FIELDS, "bbox": ",".join(f"{v:.6f}" for v in bb), "limit": "2000"}
    u = "https://graph.mapillary.com/images?" + urllib.parse.urlencode(q)
    err = None
    for t in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "beamng-level-generator"}), timeout=90) as r:
                return json.load(r).get("data", [])
        except urllib.error.HTTPError as e:
            err = e.code                                  # never print the URL: it holds the token
        except Exception as e:
            err = type(e).__name__
        time.sleep(2 * (t + 1))
    raise RuntimeError(f"failed {bb}: {err}")


def tile(bb, name, depth=0):
    fn = os.path.join(OUT, name + ".json")
    if os.path.exists(fn):
        return json.load(open(fn))
    try:
        d = get(bb)
        full = len(d) >= 1990
    except RuntimeError:
        if depth >= 4:
            raise
        full = True
    if full and depth < 5:
        w, s, e, n = bb
        mx, my = (w + e) / 2, (s + n) / 2
        d = []
        for k, sub in enumerate(((w, s, mx, my), (mx, s, e, my), (w, my, mx, n), (mx, my, e, n))):
            d += tile(sub, f"{name}_{k}", depth + 1)
    json.dump(d, open(fn + ".tmp", "w"))
    os.replace(fn + ".tmp", fn)
    return d


def main():
    os.makedirs(OUT, exist_ok=True)
    S, W, N, E = osm_bbox()
    jobs = []
    for j in range(int((N - S) / STEP) + 1):
        for i in range(int((E - W) / STEP) + 1):
            x, y = W + i * STEP, S + j * STEP
            jobs.append(((x, y, min(x + STEP, E), min(y + STEP, N)), f"i{i:03d}_{j:03d}"))
    out, lock, done, bad = {}, threading.Lock(), [0], []

    def run(job):
        try:
            d = tile(*job)
        except RuntimeError as e:
            with lock:
                bad.append(str(e))
            return
        with lock:
            for f in d:
                out[f["id"]] = f
            done[0] += 1
            if done[0] % 200 == 0:
                print(f"  {done[0]}/{len(jobs)}  {len(out)} images", flush=True)
    with ThreadPoolExecutor(16) as ex:
        list(ex.map(run, jobs))
    json.dump(list(out.values()), open(os.path.join(CACHE, "mapillary_images.json"), "w"))
    print(f"done: {len(out)} images, {len(bad)} boxes failed", bad[:3], flush=True)


if __name__ == "__main__":
    main()
