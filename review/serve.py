"""Review tool: the aerial photo with everything the build painted / placed drawn on top, and editing tools whose
results go to data/overrides.json (the top authority in the build - see overrides.py).

    python review/serve.py            then open http://127.0.0.1:8765

Needs a build first (build3.py writes cache3/review/t_*.json) and the aerial tiles (sat_fetch.py -> cache3/sat).
Local only: the Esri imagery is for checking, never redistributed, so this is not published anywhere.
"""
import json, os, re, sys, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import overrides as OV        # noqa: E402
import uk_signs as U          # noqa: E402

SAT = os.path.join(ROOT, "cache3", "sat")
REV = os.path.join(ROOT, "cache3", "review")
PORT = int(os.environ.get("REVIEW_PORT", "8765"))


def names_index():
    """road name -> [x, y] of its longest piece (for the search box)."""
    best = {}
    if not os.path.isdir(REV):
        return {}
    for fn in os.listdir(REV):
        if not fn.startswith("t_"):
            continue
        for r in json.load(open(os.path.join(REV, fn))).get("road", []):
            n = r.get("name")
            if not n:
                continue
            pts = r["pts"]
            L = sum(((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 for a, b in zip(pts, pts[1:]))
            if n not in best or L > best[n][0]:
                best[n] = (L, pts[len(pts) // 2])
    return {n: v[1] for n, v in sorted(best.items())}


NAMES = None


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache" if ctype == "application/json" else "max-age=3600")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        global NAMES
        p = self.path.split("?")[0]
        if p in ("/", "/index.html"):
            return self.send(200, open(os.path.join(HERE, "index.html"), "rb").read(), "text/html; charset=utf-8")
        m = re.fullmatch(r"/sat/(-?\d+)_(-?\d+)\.jpg", p)
        if m:
            fn = os.path.join(SAT, f"s_{m[1]}_{m[2]}.jpg")
            return self.send(200, open(fn, "rb").read(), "image/jpeg") if os.path.exists(fn) else self.send(404, "")
        m = re.fullmatch(r"/lidar/(-?\d+)_(-?\d+)\.png", p)
        if m:
            fn = os.path.join(ROOT, "cache3", "lidar_int", f"i_{m[1]}_{m[2]}.png")
            return self.send(200, open(fn, "rb").read(), "image/png") if os.path.exists(fn) else self.send(404, "")
        m = re.fullmatch(r"/review/(-?\d+)_(-?\d+)\.json", p)
        if m:
            fn = os.path.join(REV, f"t_{m[1]}_{m[2]}.json")
            return self.send(200, open(fn, "rb").read()) if os.path.exists(fn) else self.send(200, b"{}")
        m = re.fullmatch(r"/shot/([\w./-]+)", p)
        if m and ".." not in m[1]:
            base = os.path.join(OV.beamng_user_dir(), m[1])
            for ext in (".png", ".jpg"):
                if os.path.exists(base + ext):
                    return self.send(200, open(base + ext, "rb").read(), "image/png" if ext == ".png" else "image/jpeg")
            return self.send(404, "")
        if p == "/api/overrides":
            OV.import_ingame_issues()                 # F1 reports from the game become notes
            d = json.load(open(OV.PATH, encoding="utf-8")) if os.path.exists(OV.PATH) else {}
            for k in ("erase", "paint", "signs", "notes", "reviewed", "nodes", "widths"):
                d.setdefault(k, [])
            return self.send(200, d)
        if p == "/api/parking":
            fn = os.path.join(ROOT, "build", "levels", "tunbridge_wells", "city.sites.json")
            out = []
            if os.path.exists(fn):
                import math
                for s in json.load(open(fn)).get("parkingSpots", []):
                    z, w = s["rot"][2], s["rot"][3]
                    a = 2 * math.atan2(z, w)                 # spot frame: rot*(0,1,0) = back of the car
                    bx, by = -math.sin(-a), math.cos(-a)     # matches parking_sites._qmul_vec
                    out.append([s["pos"][0], s["pos"][1], round(-bx, 3), round(-by, 3)])
            return self.send(200, out)
        if p == "/api/meta":
            if NAMES is None:
                NAMES = names_index()
            built = os.path.getmtime(REV) if os.path.isdir(REV) else 0
            return self.send(200, {"faces": sorted(U.FACE_TABLE) + sorted(
                f"regulatory--maximum-speed-limit-{n}--g1" for n in (10, 20, 30, 40, 50, 60, 70)),
                "styles": sorted(OV.PAINT_STYLES), "names": NAMES,
                "lidar": os.path.isdir(os.path.join(ROOT, "cache3", "lidar_int")),
                "built": time.strftime("%Y-%m-%d %H:%M", time.localtime(built))})
        self.send(404, "")

    def do_POST(self):
        if self.path != "/api/overrides":
            return self.send(404, "")
        n = int(self.headers.get("Content-Length", "0"))
        d = json.loads(self.rfile.read(n))
        clean = {k: d.get(k, []) for k in ("erase", "paint", "signs", "notes", "reviewed", "nodes", "widths")}
        for k in ("erase", "paint", "signs", "notes", "nodes", "widths"):
            for e in clean[k]:
                for f in list(e):
                    if f.startswith("_"):
                        del e[f]
        tmp = OV.PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(clean, f, indent=1)
            f.write("\n")
        os.replace(tmp, OV.PATH)
        self.send(200, {"ok": True, "counts": {k: len(v) for k, v in clean.items()}})


if __name__ == "__main__":
    print(f"review tool: http://127.0.0.1:{PORT}   (Ctrl+C to stop)")
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
