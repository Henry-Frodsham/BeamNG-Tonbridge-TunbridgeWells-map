"""Ordnance Survey NGD 'Road Track Or Path' polygons (surveyed carriageway / pavement / traffic-calming outlines,
~1:1250) for the map area -> cache3/os_ngd/<collection>.geojson (BNG, level coordinates NOT applied).

    1. Make a free OS Data Hub account (https://osdatahub.os.uk), create an API project with "OS NGD API - Features",
       paste its key into os_api_key.txt in this folder (git-ignored, never commit it).
    2. python fetch_os_ngd.py              (Road Track Or Path + Road Line, ~1 km tiles, 100 features per request)

Licence: OS NGD is premium data (covered by the Data Hub's monthly free allowance). It may NOT be redistributed:
nothing derived from it may go into the public repo or a shared zip - see docs/DATA_SOURCES.md. build3.py only uses it
when the cache exists, so the public build stays OS-free.
"""
import json, os, sys, time, urllib.error, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "cache3", "os_ngd")
BASE = "https://api.os.uk/features/ngd/ofa/v1/collections/{}/items"
BNG = "http://www.opengis.net/def/crs/EPSG/0/27700"
COLLECTIONS = ["trn-fts-roadtrackorpath-3", "trn-fts-roadline-1"]
E0, N0, R = 558500, 142600, 8192
STEP = 1000


def key():
    fn = os.path.join(HERE, "os_api_key.txt")
    if not os.path.exists(fn):
        sys.exit("no os_api_key.txt - see the docstring for how to get a free OS Data Hub key")
    return open(fn).read().strip()


def get(url):
    for a in range(6):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/geo+json"}),
                                                     timeout=120).read())
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                sys.exit(f"OS API refused the key ({e.code}) - check the project has OS NGD API - Features")
            time.sleep(2 * (a + 1))
        except Exception:
            time.sleep(2 * (a + 1))
    raise RuntimeError("OS API failed: " + url.split("key=")[0])


def fetch(coll, k):
    os.makedirs(OUT, exist_ok=True)
    part = os.path.join(OUT, coll + ".partial.json")
    done = json.load(open(part)) if os.path.exists(part) else {"tiles": [], "features": {}}
    tiles = [(e, n) for n in range(N0 - R, N0 + R, STEP) for e in range(E0 - R, E0 + R, STEP)]
    for i, (e, n) in enumerate(tiles):
        tk = f"{e}_{n}"
        if tk in done["tiles"]:
            continue
        off = 0
        while True:
            q = urllib.parse.urlencode({"key": k, "bbox": f"{e},{n},{e + STEP},{n + STEP}", "bbox-crs": BNG,
                                        "crs": BNG, "limit": 100, "offset": off})
            d = get(BASE.format(coll) + "?" + q)
            fs = d.get("features", [])
            for f in fs:
                fid = f.get("id") or f["properties"].get("osid")
                done["features"][fid] = f
            if len(fs) < 100:
                break
            off += 100
        done["tiles"].append(tk)
        if i % 10 == 0:
            json.dump(done, open(part, "w"))
            print(f"  {coll}: {i + 1}/{len(tiles)} km tiles, {len(done['features'])} features", flush=True)
    json.dump({"type": "FeatureCollection", "features": list(done["features"].values())},
              open(os.path.join(OUT, coll + ".geojson"), "w"))
    os.remove(part)
    print(f"{coll}: {len(done['features'])} features")


if __name__ == "__main__":
    k = key()
    for c in (sys.argv[1:] or COLLECTIONS):
        fetch(c, k)
