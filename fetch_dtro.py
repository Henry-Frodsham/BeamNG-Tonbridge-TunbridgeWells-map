"""Fetch the legal traffic regulation orders (DfT D-TRO, https://d-tro.dft.gov.uk) for the map area.

    python fetch_dtro.py            # index + every permanent order of the traffic authorities below
    python fetch_dtro.py --refresh  # re-download orders even if cached

Credentials: dtro_credentials.json (git-ignored) = {"client_id": ..., "client_secret": ...} - the "API KEY" and
"API SECRET" of a D-TRO consumer app (register at d-tro.dft.gov.uk). Never commit or print them.

API (production, Apigee): POST /v1/oauth-generator (client credentials, HTTP basic auth) -> access_token, valid 30 min;
POST /v1/search {"page", "pageSize" <= 50, "queries": [{"traCreator": id, ...}]}; GET /v1/dtros/{id} -> full order
{"id", "schemaVersion", "data": {"source": {...provision[]...}}}. Geometry is WKT, "SRID=27700;..." (British National
Grid), so it maps straight onto level metres (BNG - (558500, 142600)).

Writes cache3/dtro/index.json (search rows) and cache3/dtro/orders/<id>.json, then cache3/dtro.json: every provision
with a geometry inside the map (see dtro.py for how the build uses it).
"""
import json, os, sys, time
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "cache3", "dtro")
API = "https://dtro.dft.gov.uk"
TRAS = {2275: "Kent County Council"}       # Kent is the traffic authority for every road in the map but the trunk roads
TEMPORARY = ("ttro", "ttmo")                # temporary orders (road works closures): not part of the permanent network


class Client:
    def __init__(self):
        p = os.path.join(HERE, "dtro_credentials.json")
        if not os.path.exists(p):
            sys.exit("dtro_credentials.json missing - see the docstring")
        self.c = json.load(open(p))
        self.tok, self.exp = None, 0.0
        self.s = requests.Session()

    def headers(self):
        if time.time() > self.exp - 60:
            r = self.s.post(API + "/v1/oauth-generator", data={"grant_type": "client_credentials"},
                            auth=(self.c["client_id"], self.c["client_secret"]), timeout=60)
            r.raise_for_status()
            j = r.json()
            self.tok, self.exp = j["access_token"], time.time() + float(j.get("expires_in", 1799))
            self.app = j.get("application_name", "")
        return {"Authorization": "Bearer " + self.tok, "Content-Type": "application/json", "X-App-Id": self.app}

    def call(self, method, path, body=None):
        for attempt in range(5):
            try:
                r = self.s.request(method, API + path, headers=self.headers(), json=body, timeout=120)
            except requests.RequestException:
                time.sleep(2 + 3 * attempt)
                continue
            if r.status_code == 401:
                self.exp = 0
                continue
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(2 + 3 * attempt)
                continue
            r.raise_for_status()
            return r.json()
        raise RuntimeError(f"{method} {path} kept failing")


def index(cl):
    rows = []
    for tra in TRAS:
        page = 1
        while True:
            j = cl.call("POST", "/v1/search", {"page": page, "pageSize": 50, "queries": [{"traCreator": tra}]})
            rows += j["results"]
            if page % 20 == 0:
                print(f"  {TRAS[tra]}: page {page}/{j['totalPages']}")
            if page >= j["totalPages"]:
                break
            page += 1
    return rows


def permanent(row):
    orp = row.get("orderReportingPoint") or []
    return not any(o.lower().startswith(TEMPORARY) for o in orp)


def main():
    refresh = "--refresh" in sys.argv
    os.makedirs(os.path.join(OUT, "orders"), exist_ok=True)
    cl = Client()
    print("D-TRO: searching...")
    rows = index(cl)
    json.dump(rows, open(os.path.join(OUT, "index.json"), "w"))
    keep = [r for r in rows if permanent(r)]
    print(f"  {len(rows)} orders, {len(keep)} permanent")
    for k, r in enumerate(keep):
        fn = os.path.join(OUT, "orders", r["id"] + ".json")
        if os.path.exists(fn) and not refresh:
            continue
        json.dump(cl.call("GET", "/v1/dtros/" + r["id"]), open(fn, "w"))
        if k % 50 == 0:
            print(f"  fetched {k}/{len(keep)}")
    import dtro
    n = dtro.extract(os.path.join(OUT, "orders"), os.path.join(HERE, "cache3", "dtro.json"))
    print(f"  {n} provisions inside the map -> cache3/dtro.json")


if __name__ == "__main__":
    main()
