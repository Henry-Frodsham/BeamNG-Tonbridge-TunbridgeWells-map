"""Full-resolution crops of the direction signs Mapillary located, for reading their wording.
-> cache3/dir_crops/<feature>_<k>.jpg (the three largest views, original photo pixels) and cache3/survey/dir_index.json
{feature: {x, y (level m), dir (bearing the face points to), last, views: [[file, image, px width, px height, captured]]}}.
What each sign says is read by eye and kept in data/direction_signs.json - the build only uses that file."""
import io, json, os, sys, threading, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pyproj import Transformer
from fetch_mapillary_signs import api, bbox, C3
from PIL import Image

OUT = os.path.join(C3, "dir_crops")
IDX = os.path.join(C3, "survey", "dir_index.json")
VALUES = ("object--traffic-sign--direction-front", "information--general-directions--g1", "information--highway-interchange--g1")
T = Transformer.from_crs(4326, 27700, always_xy=True)


def one(f):
    x, y = T.transform(*f["geometry"]["coordinates"])
    x, y = x - 558500, y - 142600
    if abs(x) > 8250 or abs(y) > 8250:
        return None
    r = api(f"{f['id']}/detections?fields=image{{id,width,height,captured_at}},geometry")
    v = []
    for d in (r or {}).get("data", []):
        try:
            b, im = bbox(d["geometry"]), d["image"]
            w, h = im.get("width") or 2048, im.get("height") or 1536
            v.append(((b[2] - b[0]) * w * (b[3] - b[1]) * h, im["id"], b, im.get("captured_at")))
        except Exception:
            pass
    v.sort(key=lambda t: -t[0])
    out = []
    for k, (_, img, b, cap) in enumerate(v[:3]):
        fn = os.path.join(OUT, f"{f['id']}_{k}.jpg")
        try:
            if not os.path.exists(fn):
                u = api(f"{img}?fields=thumb_original_url")["thumb_original_url"]
                im = Image.open(io.BytesIO(urllib.request.urlopen(u, timeout=90).read())).convert("RGB")
                W, H = im.size
                mx, my = (b[2] - b[0]) * W * 0.15 + 4, (b[3] - b[1]) * H * 0.15 + 4
                im.crop((max(0, int(b[0] * W - mx)), max(0, int(b[1] * H - my)), min(W, int(b[2] * W + mx)),
                         min(H, int(b[3] * H + my)))).save(fn, quality=93)
            with Image.open(fn) as c:
                out.append([os.path.basename(fn), img, *c.size, cap])
        except Exception:
            continue
    return {"id": f["id"], "x": round(x, 1), "y": round(y, 1), "dir": f.get("aligned_direction"), "last": f.get("last_seen_at"),
            "n": len(v), "views": out}


def main():
    os.makedirs(OUT, exist_ok=True)
    M = [f for f in json.load(open(os.path.join(C3, "mapillary.json"))) if f["object_value"] in VALUES]
    have = json.load(open(IDX)) if os.path.exists(IDX) else {}
    lock = threading.Lock()

    def run(f):
        r = one(f)
        with lock:
            if r and r["views"]:
                have[r["id"]] = r
                if len(have) % 100 == 0:
                    print(len(have), flush=True)
                    json.dump(have, open(IDX, "w"))
    with ThreadPoolExecutor(16) as ex:
        list(ex.map(run, [f for f in M if f["id"] not in have]))
    json.dump(have, open(IDX, "w"))
    print("direction signs", len(have), "of", len(M))


if __name__ == "__main__":
    main()
