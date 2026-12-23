"""Turn restrictions (type=restriction relations) from the Geofabrik extracts -> cache3/restrictions.json
Rows: {id, tags, from: [way ids], to: [way ids], via: [["n"|"w", id], ...]}, only those using a way in the map."""
import glob, json, os
from concurrent.futures import ProcessPoolExecutor
import osmium
from fetch3 import CACHE


class H(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.rows = []

    def relation(self, r):
        t = dict(r.tags)
        if not t.get("type", "").startswith("restriction"):
            return
        row = {"id": r.id, "tags": t, "from": [], "to": [], "via": []}
        for m in r.members:
            if m.role in ("from", "to"):
                row[m.role].append(m.ref)
            elif m.role == "via":
                row["via"].append([m.type, m.ref])
        self.rows.append(row)


def read(f):
    h = H()
    for o in [osmium.io.Reader(f, osmium.osm.osm_entity_bits.RELATION)]:
        osmium.apply(o, h)
    return h.rows


def main():
    ways = {e["id"] for e in json.load(open(os.path.join(CACHE, "highways.json"), encoding="utf-8"))["elements"]}
    out = {}
    fs = sorted(glob.glob(os.path.join(CACHE, "pbf", "*.osm.pbf")))
    with ProcessPoolExecutor(len(fs)) as ex:
        for rows in ex.map(read, fs):
            for r in rows:
                if set(r["from"]) & ways and set(r["to"]) & ways:
                    out[r["id"]] = r
    json.dump(list(out.values()), open(os.path.join(CACHE, "restrictions.json"), "w"))
    print(len(out), "restrictions")


if __name__ == "__main__":
    main()
