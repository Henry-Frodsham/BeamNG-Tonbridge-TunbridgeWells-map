"""Kerbside parking spots -> levels/tunbridge_wells/city.sites.json, which the game's own parked-traffic system
(lua/ge/extensions/gameplay/parking.lua via gameplay_city.getSites) fills with real parked vehicles when the player
turns on traffic with parked cars.

Where: kerbside runs where the aerial photo shows cars parked (parking_detect.py -> cache3/parking_obs.json) plus
OSM parking:<side>=lane/street_side/on_kerb/half_on_kerb, minus anywhere it would be illegal or silly: within 10 m of a
junction (Highway Code rule 243), on yellow lines / zig-zags / KEEP CLEAR (anything the build painted yellow or as a
glyph nearby), and on OSM parking:<side>=no / no_stopping.

Spot frame (verified from parkingSpot.lua moveResetVehicleTo): rot * (0, 1, 0) points to the BACK of the car;
BeamNG LuaQuat * vec3 rotates by the conjugate of the usual convention, which _beam_rot below reproduces.
"""
import json, math, os
import overrides as OV

SPOT_LEN, SPOT_W = 6.0, 2.3


def _qmul_vec(q, v):
    """BeamNG LuaQuat.__mul(quat, vec3) (lua/common/mathlib.lua)."""
    x, y, z, w = q
    ax, ay, az = v
    # qv = 2 * (a x b)
    cx, cy, cz = (y * az - z * ay) * 2, (z * ax - x * az) * 2, (x * ay - y * ax) * 2
    # b - qv * w + a x qv
    return (ax - cx * w + (y * cz - z * cy), ay - cy * w + (z * cx - x * cz), az - cz * w + (x * cy - y * cx))


def _beam_rot(fx, fy):
    """Quaternion (x, y, z, w) whose spot frame has the car facing (fx, fy)."""
    want = (-fx, -fy)                      # local +y = back of the car
    for sgn in (1, -1):
        a = sgn * math.atan2(-want[0], want[1])
        q = (0.0, 0.0, math.sin(a / 2), math.cos(a / 2))
        r = _qmul_vec(q, (0.0, 1.0, 0.0))
        if abs(r[0] - want[0]) < 1e-6 and abs(r[1] - want[1]) < 1e-6:
            return q
    raise AssertionError("rotation convention")


def _resample(pts, step):
    out, acc = [], 0.0
    nxt = step / 2
    for a, b in zip(pts, pts[1:]):
        L = math.dist(a, b)
        if L < 1e-9:
            continue
        while nxt <= acc + L:
            t = (nxt - acc) / L
            out.append(((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t), ((b[0] - a[0]) / L, (b[1] - a[1]) / L)))
            nxt += step
        acc += L
    return out


CAR_HALF = 0.95          # half the width of a typical parked car
KERB_GAP = 0.15          # car body to kerb
FREE_TWO_WAY = 3.0       # carriageway left for traffic beside a parked car (or between two): one car + margin
FREE_ONE_WAY = 2.7
BEND_DEG = 35            # no parking where the road turns more than this within +-12 m (blind, blocks the bend)


def sensible(cands, pieces, stats):
    """Common-sense pass (inference.py): put every car at its kerb, and drop the ones that would obviously block
    traffic - on a road too narrow to pass a parked car, opposite another parked car on a narrow street, or on a bend.
    """
    import uk_road
    import inference as INF
    idx = uk_road.PieceIndex(pieces)
    out = []
    for c in cands:
        hit = idx.nearest(c["x"], c["y"], 4.0, pred=lambda q: q.hw != "pedestrian")
        if hit is None:
            stats["parking_infer_no_road"] += 1
            continue
        d, p, k, t, (px, py), (ux, uy), side = hit
        sgn = 1 if side >= 0 else -1
        w = p.width
        if c["src"] == "photo":                        # the photo says which kerb, the map says where that kerb is
            lat = w / 2 - CAR_HALF - KERB_GAP
            c["x"], c["y"] = px - uy * sgn * lat, py + ux * sgn * lat
        else:
            lat = abs(side)
        need = FREE_ONE_WAY if p.oneway else FREE_TWO_WAY
        free = w / 2 + lat - CAR_HALF
        if free < need:
            stats["parking_infer_road_too_narrow"] += 1
            continue
        # BeamNG's AI keeps to the middle of its lane and will not cross the centre line to pass a parked car: on
        # through routes (B roads and up) a car parked in the lane stopped or wrecked the AI traffic (A26 Cannon Lane,
        # in-game report 2026-12-04). Keep it only where a car can pass it inside its own lane.
        if not p.oneway and p.rank >= 6 and lat - CAR_HALF < w / 4 + CAR_HALF + 0.3:
            stats["parking_dropped_blocks_ai_lane"] += 1
            continue
        pr = INF.proj(p.pts, c["x"], c["y"])
        if not p.oneway and pr is not None and INF.heading_change(p.pts, pr[1], 12.0) > math.radians(BEND_DEG):
            stats["parking_infer_on_bend"] += 1
            continue
        c.update(piece=p, s=pr[1] if pr else 0.0, lat=lat, sgn=sgn, need=need)
        out.append(c)
    # opposite each other: both cars must leave room between them
    run_len = {}
    for c in out:
        run_len[c["run"]] = run_len.get(c["run"], 0) + 1
    by_piece = {}
    for c in out:
        by_piece.setdefault(id(c["piece"]), []).append(c)
    dead = set()
    for lst in by_piece.values():
        lst.sort(key=lambda c: c["s"])
        for i, a in enumerate(lst):
            for b in lst[i + 1:]:
                if b["s"] - a["s"] > SPOT_LEN:
                    break
                if a["sgn"] == b["sgn"] or id(a) in dead or id(b) in dead:
                    continue
                if a["lat"] + b["lat"] - 2 * CAR_HALF < a["need"]:
                    # keep the side with the longer row of cars (isolated detections are the doubtful ones)
                    lose = a if (run_len[a["run"]], a["src"] == "osm") < (run_len[b["run"]], b["src"] == "osm") else b
                    dead.add(id(lose))
                    stats["parking_infer_opposite_pinch"] += 1
    return [c for c in out if id(c) not in dead]


def build_sites(pieces, ends_at, hs, review, obs_path, offset_line, stats, inb=lambda x, y: True, bays=()):
    """-> sites dict (or None if there is nothing to write). bays: legal parking places from the council's orders
    (D-TRO) as (kerb-offset points, sgn, way, "dtro") runs - where people are allowed to park, photographed or not."""
    runs = list(bays)
    if os.path.exists(obs_path):
        for r in json.load(open(obs_path)):
            runs.append((r["pts"], r["side"], r.get("osm"), "photo"))
    by_way = {}
    for p in pieces:
        if p.drivable:
            by_way.setdefault(getattr(p, "way", None), []).append(p)
    banned_sides = set()
    for p in pieces:
        if not p.drivable or len(p.pts) < 2:
            continue
        for sgn in (1, -1):
            side = ("left" if sgn == 1 else "right") if p.way_sign == 1 else ("right" if sgn == 1 else "left")
            tag = p.tags.get(f"parking:{side}") or p.tags.get("parking:both")
            rest = p.tags.get(f"parking:{side}:restriction") or p.tags.get("parking:both:restriction")
            if tag == "no" or rest in ("no_parking", "no_stopping", "no_standing"):
                banned_sides.add((getattr(p, "way", None), sgn))
            elif tag in ("lane", "street_side", "on_kerb", "half_on_kerb") and p.width >= 5.0:
                inset = 1.1 if tag in ("lane", "street_side") else 0.4
                runs.append((offset_line(p.pts, sgn * (p.width / 2 - inset)), sgn, getattr(p, "way", None), "osm"))
    # junction mouths
    jpts = []
    for n, lst in ends_at.items():
        dr = [(q, at_end) for q, at_end in lst if q.drivable]
        if len(dr) >= 3:
            q, at_end = dr[0]
            jpts.append(q.pts[-1] if at_end else q.pts[0])
    # no-parking paint: anything yellow, and every glyph (zig-zags, KEEP CLEAR, SLOW, arrows at junctions)
    G = 8.0
    grid = {}

    def add(x, y, r):
        grid.setdefault((int(x // G), int(y // G)), []).append((x, y, r))
    for x, y in jpts:
        add(x, y, 10.0)
    for rec in review["paint"]:
        if rec["m"] == "yellow" or rec["w"] >= 0.2:            # yellow lines; give way / stop lines
            r = 1.8 if rec["m"] == "yellow" else 3.0
            for run in rec["runs"]:
                for k in range(0, len(run), 2):
                    add(run[k][0], run[k][1], r)
    for rec in review["glyph"]:
        for q in rec["hull"]:
            add(q[0], q[1], 2.5)

    def blocked(x, y):
        gx, gy = int(x // G), int(y // G)
        for i in (gx - 2, gx - 1, gx, gx + 1, gx + 2):
            for j in (gy - 2, gy - 1, gy, gy + 1, gy + 2):
                for px, py, r in grid.get((i, j), ()):
                    if (x - px) ** 2 + (y - py) ** 2 < (r + SPOT_LEN / 2) ** 2:
                        return True
        return False

    cands = []
    taken = {}
    for ri, (pts, side, way, src) in enumerate(runs):
        if (way, side) in banned_sides:
            stats["parking_runs_banned_osm"] += 1
            continue
        oneway = any(q.oneway for q in by_way.get(way, []))
        for (x, y), (tx, ty) in _resample(pts, SPOT_LEN):
            if not inb(x, y):
                continue
            if blocked(x, y):
                stats["parking_spots_blocked"] += 1
                continue
            if OV.erased(x, y, "parking"):
                stats["parking_spots_erased"] += 1
                continue
            key = (int(x // 3), int(y // 3))
            if key in taken:
                continue
            taken[key] = 1
            # UK: park facing the way traffic flows on your side; one-way streets: both sides face the flow
            fx, fy = (tx, ty) if (side == 1 or oneway) else (-tx, -ty)
            cands.append({"x": x, "y": y, "f": (fx, fy), "run": ri, "src": src})
    cands = sensible(cands, pieces, stats)
    spots = []
    for c in cands:
        x, y = c["x"], c["y"]
        q = _beam_rot(*c["f"])
        spots.append({"name": f"tw_kerb_{len(spots)}", "oldId": 100000 + len(spots),   # sortedList needs oldId
                      "pos": [round(x, 2), round(y, 2), round(hs(x, y) + 0.05, 2)],
                      "rot": [round(v, 6) for v in q], "scl": [SPOT_W, SPOT_LEN, 3],
                      "isMultiSpot": False, "spotAmount": 1, "spotDirection": "Left", "spotOffset": 0,
                      "spotRotation": 0, "color": [1, 1, 1],
                      "customFields": {"names": {}, "tags": {"street": True, c["src"]: True}, "types": {}, "values": {}}})
        stats["parking_spots_" + c["src"]] += 1
    if not spots:
        return None
    return {"name": "city", "description": "Kerbside parking observed in aerial imagery + OSM parking tags",
            "dir": "/levels/tunbridge_wells/", "filename": "city.sites.json",
            "locations": [], "zones": [], "parkingSpots": spots}
