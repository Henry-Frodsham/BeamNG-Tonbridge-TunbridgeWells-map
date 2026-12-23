"""Turn the per-photo line measurements (photo_lines.py) into observations on the road network.
-> cache3/survey/observed.json {"samples": [...], "widths": {way: [width, n, spread]}}
A sample: {way, x, y (centreline ~9 m ahead of the camera), t (travel direction), c: centre line class, near/far
painted share for double lines, l: edge line on the near side, i: extra lines inside the near half, n: lanes this way}
Centre classes: N none, C centre (1008: 1/3 painted), H hazard (1004: 2/3 painted), D double white (1013), S looks like a single solid line:
almost always a broken line smeared by motion, so it votes for nothing (observed.py).
Only what is seen on both sides counts: a photo whose road edges are hidden by traffic gives no 'none'."""
import json, math, os, sys
from collections import Counter, defaultdict
import numpy as np

C3 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache3")
AHEAD = 9.0
EDGE = 0.3                   # the segmented road edge takes in the channel / a little verge on both sides


def solve_heights(F, D, R, lane_h, glob):
    """Camera height of every drive. Dashcams sit at ~1.25 m, but some drives were filmed from 2.5 - 4 m (van roof,
    mast), and only a few passed the A21 whose lanes give the scale. Drives share roads, so all heights and road
    widths are solved together: log(height) + log(edge to edge in camera heights) = log(width + EDGE), tied down by
    the lane-calibrated drives and, loosely, by LIDAR widths (which read ~0.6 m narrow). -> heights, drives whose
    height is known to better than ~10 %."""
    raw = defaultdict(list)
    for f in F:
        d, r = D[f["id"]], R[f["road"]]
        if r["oneway"] or "L" not in d or "R" not in d or d["L"][1] >= 0.12 or d["R"][1] >= 0.12:
            continue
        a, b = d["L"][0], d["R"][0]
        if a < -0.1 and b > 0.1:
            raw[(f["seq"], f["road"])].append(b - a)
    raw = {k: (float(np.median(v)), len(v)) for k, v in raw.items() if len(v) >= 3}
    seqs = sorted({k[0] for k in raw} | set(lane_h))
    roads = sorted({k[1] for k in raw})
    si, ri = {q: i for i, q in enumerate(seqs)}, {q: i + len(seqs) for i, q in enumerate(roads)}
    rows, y, sg = [], [], []

    def eq(terms, val, sigma):
        rows.append(terms)
        y.append(val)
        sg.append(sigma)
    for (q, road), (w, n) in raw.items():
        eq([(si[q], 1), (ri[road], -1)], -math.log(w), 0.08 + 0.15 / math.sqrt(n))
    for q in seqs:
        eq([(si[q], 1)], math.log(lane_h.get(q, glob)), 0.03 if q in lane_h else 0.6)
    for road in roads:
        if R[road]["wsrc"] == "lidar":
            eq([(ri[road], 1)], math.log(R[road]["w"] + 0.6 + EDGE), 0.18)
        else:
            eq([(ri[road], 1)], math.log(6.0), 0.5)
    n = len(seqs) + len(roads)
    A = np.zeros((len(rows), n))
    for i, t in enumerate(rows):
        for j, c in t:
            A[i, j] = c
    y, w = np.array(y), 1 / np.array(sg)
    for _ in range(6):                                          # robust: a road whose width varies along it
        N = (A * w[:, None] ** 2).T @ A
        x = np.linalg.solve(N, A.T @ (w ** 2 * y))
        res = np.abs(A @ x - y) * (1 / np.array(sg))
        w = 1 / np.array(sg) / np.sqrt(np.maximum(1.0, res / 1.5))
    sd = np.sqrt(np.diag(np.linalg.inv(N)))
    hs = {q: float(math.exp(x[i])) for q, i in si.items()}
    sure = {q for q, i in si.items() if sd[i] < 0.10 or (sd[i] < 0.2 and abs(math.log(hs[q] / glob)) < 0.12)}
    print(f"camera heights: {len(seqs)} drives, {len(sure)} known; high mounts:",
          sorted(round(hs[q], 1) for q in seqs if hs[q] > 1.7))
    return hs, sure


def main():
    fr = json.load(open(os.path.join(C3, "survey", "frames.json")))
    fn = os.path.join(C3, "survey", "lines_test.json" if "--test" in sys.argv else "lines.json")
    D = json.load(open(fn))
    R = fr["roads"]
    F = [f for f in fr["frames"] if f["id"] in D and "lines" in D[f["id"]]]
    # camera height per drive, from the lane widths of the A21 dual carriageway (3.65 m between the lane line and the
    # edge line). NOT from the LIDAR widths: those read ~0.7 m narrow (checked against the kerbs in the aerial photo).
    rat = defaultdict(list)
    for f in F:
        d, r = D[f["id"]], R[f["road"]]
        if not r["oneway"] or r["hw"] != "trunk":
            continue
        ln = [q for q in d["lines"] if q[2] < 14 and q[3] > 12]
        solid = [q[0] for q in ln if q[1] > 0.75]
        for q in ln:
            gap = [abs(q[0] - e) for e in solid if 1.5 < abs(q[0] - e) < 4.5]
            if 0.08 < q[1] < 0.4 and gap:
                rat[f["seq"]].append(3.65 / min(gap))
    glob = float(np.median([v for q in rat.values() for v in q])) if rat else 1.22
    hs = {k: float(np.median(v)) for k, v in rat.items() if len(v) >= 15}
    hs = {k: v for k, v in hs.items() if 1.0 <= v <= 1.6}
    hs, sure = solve_heights(F, D, R, hs, glob)
    # rear-facing cameras (the 2019 survey car): driving on the left puts the near kerb on the RIGHT of the picture.
    # Those photos are read mirrored, as traffic going the other way would see the road.
    side = defaultdict(list)
    for f in F:
        d, r = D[f["id"]], R[f["road"]]
        if not r["oneway"] and "L" in d and "R" in d and d["L"][1] < 0.12 and d["R"][1] < 0.12:
            side[f["seq"]].append(d["R"][0] + d["L"][0])            # > 0: more road on the right = facing forward
    rear = {k for k, v in side.items() if len(v) >= 3 and np.median(v) < -0.3}
    unsure = {k for k, v in side.items() if len(v) < 3 or abs(np.median(v)) <= 0.3}
    samples, wid, st = [], defaultdict(list), Counter({"rear_drives": len(rear)})
    for f in F:
        d, r = D[f["id"]], R[f["road"]]
        h = hs.get(f["seq"], glob)
        known = f["seq"] in sure
        if f["seq"] in rear:
            d = dict(d, lines=[[-q[0], *q[1:7], [q[7][1], q[7][0], *q[7][2:]] if q[7] else q[7]] for q in d["lines"]],
                     **{a: [-d[b][0], *d[b][1:]] for a, b in (("L", "R"), ("R", "L")) if b in d})
            if "L" in D[f["id"]] and "R" not in D[f["id"]]:
                d.pop("L", None)
            if "R" in D[f["id"]] and "L" not in D[f["id"]]:
                d.pop("R", None)
            f = dict(f, sg=f["sg"])
            st["rear_facing"] += 1
        L = d["L"][0] * h if "L" in d and d["L"][1] < 0.2 else None
        Rr = d["R"][0] * h if "R" in d and d["R"][1] < 0.2 else None
        if L is not None and not -7 < L < -0.4:
            L = None
        if Rr is not None and not 0.4 < Rr < 16:
            Rr = None
        P = r["pts"]
        acc = np.r_[0, np.cumsum([math.dist(a, b) for a, b in zip(P, P[1:])])]
        s = f["s"] + f["sg"] * AHEAD
        if not -4 <= s <= acc[-1] + 4:
            st["beyond_piece"] += 1
            continue
        s = min(max(s, 0), acc[-1])
        x, y = (float(np.interp(s, acc, [p[k] for p in P])) for k in (0, 1))
        k = min(max(int(np.searchsorted(acc, s)) - 1, 0), len(P) - 2)
        n = math.dist(P[k], P[k + 1]) or 1.0
        dr = -f["sg"] if f["seq"] in rear else f["sg"]             # direction of the traffic on the near side
        t = [dr * (P[k + 1][0] - P[k][0]) / n, dr * (P[k + 1][1] - P[k][1]) / n]
        if L is not None and Rr is not None and d["L"][1] < 0.12 and d["R"][1] < 0.12 and not r["oneway"] and known:
            wid[r["osm"]].append(Rr - L - EDGE)
        white, edge_l, edge_r, yell = [], None, None, 0
        for X, duty, yel, con, ns, nr, cs, dbl in d["lines"]:
            X *= h
            if yel > 14:
                yell += 1
                continue
            if L is not None and X < L + 0.75:
                edge_l = max(edge_l or 0, duty)
            elif Rr is not None and X > Rr - 0.75:
                edge_r = max(edge_r or 0, duty)
            elif L is not None and X < L or Rr is not None and X > Rr:
                continue
            else:
                white.append((X, duty, dbl, con))
        white.sort()
        o = {"way": r["osm"], "x": round(x, 1), "y": round(y, 1), "t": [round(v, 3) for v in t], "yr": 1970 + int(f["t"] // 31556952000),
             "id": f["id"]}
        if edge_l is not None:
            o["l"] = round(edge_l, 2)
        elif L is not None:
            o["l"] = 0.0
        right = [q for q in white if q[0] > 0.25]
        left = [q for q in white if q[0] <= -0.45]
        if r["oneway"]:
            if L is not None and Rr is not None:
                o["n"] = 1 + len([q for q in white if 0.12 < q[1]])
        else:
            if right:
                X, duty, dbl, con = right[0]
                if dbl and max(dbl[:2]) >= 0.7 and 0.12 <= dbl[2] * h <= 0.5:
                    o["c"], o["nf"] = "D", dbl[:2]
                else:
                    o["c"] = "S" if duty > 0.9 else "H" if duty > 0.5 else "C"
                    o["d"] = duty
                o["cx"] = round(X, 2)
                if L is not None and Rr is not None:
                    o["cf"] = round((X - L) / (Rr - L), 3)
                if len(right) > 1:
                    o["more"] = [[round(q[0], 2), q[1]] for q in right[1:3]]
            elif L is not None and Rr is not None and Rr - L > 2.5 and not left and f["seq"] not in unsure:
                o["c"] = "N"
        if left:
            o["i"] = [[round(q[0] - (L if L is not None else 0), 2), q[1]] for q in left[:2]]
        st[o.get("c", "-")] += 1
        samples.append(o)
    # trunk / primary: the far edge is read short across a wide, busy road (A21, Tonbridge Road: 0.8 m against the
    # aerial photo); the near lane is read well, so take twice the near lane where the centre line was seen
    cf = defaultdict(list)
    for o in samples:
        if o.get("cf") and o.get("c") in ("C", "H", "D"):
            cf[o["way"]].append(o["cf"])
    hw_of = {r["osm"]: r["hw"] for r in R}
    W = {}
    for w, v in wid.items():
        if len(v) >= 5:
            c = float(np.median(cf[w])) if len(cf[w]) >= 20 else 0.5
            if hw_of[w] in ("trunk", "primary") and 0.5 < c < 0.6:
                v = [(q + EDGE) * 2 * c - EDGE for q in v]
            W[w] = [round(float(np.median(v)), 2), len(v), round(float(np.subtract(*np.percentile(v, [75, 25]))), 2)]
    json.dump({"samples": samples, "widths": W}, open(os.path.join(C3, "survey", "observed.json"), "w"))
    print(len(samples), "samples", dict(st), len(W), "way widths; camera heights", len(hs), "median", round(glob, 2),
          "iqr", np.round(np.percentile(list(hs.values()) or [0], [25, 75]), 2))
    return samples, W, R


if __name__ == "__main__":
    main()
