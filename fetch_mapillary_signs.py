"""Crops of the traffic signs Mapillary located but could not name (object--traffic-sign--front, ~3,100 here).
For each: the image detections (outline inside each photo) -> cache3/sign_crops/<feature>_<k>.jpg from the two largest
views, plus cache3/survey/sign_index.json {feature: {x,y lon/lat, dir, crops, views}}. Named afterwards by read_signs.py."""
import base64, json, os, sys, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
C3 = os.path.join(HERE, "cache3")
OUT = os.path.join(C3, "sign_crops")
TOK = open(os.path.join(HERE, "mapillary_token.txt")).read().strip()


def api(path):
    for t in range(5):
        try:
            rq = urllib.request.Request("https://graph.mapillary.com/" + path, headers={"Authorization": "OAuth " + TOK})
            return json.load(urllib.request.urlopen(rq, timeout=60))
        except Exception:
            time.sleep(1.5 * (t + 1))
    return None


def bbox(geom):
    """Outline (base64 Mapbox vector tile, 4096 grid) -> (x0, y0, x1, y1) as fractions of the photo."""
    import mapbox_vector_tile as mvt
    d = mvt.decode(base64.b64decode(geom), default_options={"y_coord_down": True})
    ly = next(iter(d.values()))
    ext = ly.get("extent", 4096)
    P = []

    def walk(c):
        if isinstance(c[0], (int, float)):
            P.append(c)
        else:
            for q in c:
                walk(q)
    for f in ly["features"]:
        walk(f["geometry"]["coordinates"])
    xs, ys = [p[0] / ext for p in P], [p[1] / ext for p in P]
    return min(xs), min(ys), max(xs), max(ys)


def one(f):
    import io
    from PIL import Image
    r = api(f"{f['id']}/detections?fields=image,geometry,value")
    if not r or not r.get("data"):
        return None
    v = []
    for d in r["data"]:
        try:
            b = bbox(d["geometry"])
            v.append(((b[2] - b[0]) * (b[3] - b[1]), d["image"]["id"], b))
        except Exception:
            pass
    v.sort(reverse=True)
    crops = []
    for k, (a, img, b) in enumerate(v[:2]):
        fn = os.path.join(OUT, f"{f['id']}_{k}.jpg")
        if not os.path.exists(fn):
            u = api(f"{img}?fields=thumb_2048_url")
            if not u or "thumb_2048_url" not in u:
                continue
            try:
                im = Image.open(io.BytesIO(urllib.request.urlopen(u["thumb_2048_url"], timeout=60).read())).convert("RGB")
            except Exception:
                continue
            W, H = im.size
            cx, cy, s = (b[0] + b[2]) / 2 * W, (b[1] + b[3]) / 2 * H, max((b[2] - b[0]) * W, (b[3] - b[1]) * H)
            q = max(s * 0.75, 14)
            c = im.crop((int(cx - q), int(cy - q), int(cx + q), int(cy + q)))
            c.info["px"] = s
            c.resize((224, 224), Image.LANCZOS).save(fn, quality=92)
        crops.append([os.path.basename(fn), img, [round(z, 4) for z in b]])
    return {"id": f["id"], "ll": f["geometry"]["coordinates"], "dir": f.get("aligned_direction"), "last": f.get("last_seen_at"),
            "views": len(v), "crops": crops}


def main():
    os.makedirs(OUT, exist_ok=True)
    M = [f for f in json.load(open(os.path.join(C3, "mapillary.json"))) if f["object_value"] == "object--traffic-sign--front"]
    idx = os.path.join(C3, "survey", "sign_index.json")
    have = json.load(open(idx)) if os.path.exists(idx) else {}
    todo = [f for f in M if f["id"] not in have]
    if len(sys.argv) > 1:
        todo = todo[:int(sys.argv[1])]
    lock = threading.Lock()

    def run(f):
        r = one(f)
        with lock:
            if r:
                have[r["id"]] = r
            if len(have) % 250 == 0:
                print(len(have), flush=True)
                json.dump(have, open(idx, "w"))
    with ThreadPoolExecutor(16) as ex:
        list(ex.map(run, todo))
    json.dump(have, open(idx, "w"))
    print("signs", len(have), "of", len(M))


if __name__ == "__main__":
    main()
