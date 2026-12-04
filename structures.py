"""Bridges that work for a car: headroom under every deck, parapets that don't cross lanes, footbridges that don't
hang over the road.

  * Headroom: wherever a deck (road, rail or foot) crosses a drivable road, the underside clears that road by the UK
    standard 5.1 m (16'6"), or by the road's OSM maxheight where a low bridge is signed. LIDAR deck heights of narrow
    structures are often the road below (the scan line misses a 2 m footbridge), and decks pinned to the ground at
    their ends sag over the outer lanes.
  * Parapets: where two roads merge on a bridge (a slip road joining the A26 over the A21 at Morleys) each piece had
    parapets along both sides right up to the shared node, so the parapets of one ran across the lanes of the other
    and walled off the deck. A parapet is now left out wherever it would stand on another road at deck level.
  * Footbridges mapped alongside a road bridge (the separate footway over the Medway beside Cannon Lane / Vale Road)
    are the road bridge's own pavement: where they overlap the road they are not built a second time.
"""
import math, os
import re

CLEAR = 5.1             # m, standard UK minimum headroom over a public road (16'6")
CROSS_DEG = 25          # a deck this far off parallel to a road is crossing it


def parse_maxheight(s):
    """OSM maxheight -> metres (None if absent / not a number)."""
    if not s or s in ("none", "default", "no_sign", "no_indications", "below_default"):
        return None
    s = s.strip()
    m = re.match(r"^(\d+)'\s*(?:(\d+)\")?$", s)
    if m:
        return int(m.group(1)) * 0.3048 + int(m.group(2) or 0) * 0.0254
    m = re.match(r"^([\d.]+)\s*(m)?$", s)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            return None
    return None


class Under:
    """What is on / under a point, from the carriageway index (segments carry piece.idx)."""

    def __init__(self, carriage, pieces):
        self.c = carriage
        self.by_idx = {p.idx: p for p in pieces}

    def roads(self, x, y, r, own=None):
        """-> [(piece, distance from its centreline, (tx, ty), (fx, fy))] for drivable pieces within half + r."""
        out = {}
        cell = self.c.cell
        ci, cj = int(math.floor(x / cell)), int(math.floor(y / cell))
        for i in (ci - 1, ci, ci + 1):
            for j in (cj - 1, cj, cj + 1):
                for ax, ay, bx, by, half, ref in self.c.g.get((i, j), ()):
                    if ref == own:
                        continue
                    q = self.by_idx.get(ref)
                    if q is None or not q.drivable:
                        continue
                    dx, dy = bx - ax, by - ay
                    L2 = dx * dx + dy * dy
                    if L2 < 1e-9:
                        continue
                    t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / L2))
                    fx, fy = ax + t * dx, ay + t * dy
                    d = math.hypot(x - fx, y - fy)
                    if d < half + r and (ref not in out or d < out[ref][1]) and hasattr(q, "zf"):
                        L = math.sqrt(L2)
                        out[ref] = (q, d, (dx / L, dy / L), (fx, fy))
        return list(out.values())

    def level_road(self, x, y, z, margin, own=None, dz=1.5):
        """True if another road's carriageway is here at about height z (a parapet here would block it)."""
        for q, d, _, (fx, fy) in self.roads(x, y, margin, own):
            if abs(q.zf(fx, fy) - z) < dz:
                return True
        return False

    @staticmethod
    def joins_at_level(q, x, y, z, half):
        """(x, y) = the point of q nearest the deck sample. True if that is q's end at about deck height: it joins the bridge (a junction at the
        deck end) rather than passing under it, even if it falls away from there. Mount Pleasant Road's bridge at
        Tunbridge Wells station was lifted 4.7 m to "clear" Vale Road / High Street, which meet it at its end."""
        pts = getattr(q, "pts", None)
        if not pts:
            return False
        for ex, ey in (pts[0], pts[-1]):
            if math.hypot(ex - x, ey - y) < half + 3.0 and abs(q.zf(ex, ey) - z) < 1.0:
                return True
        return False

    def need_over(self, x, y, z, tx, ty, half, own=None):
        """Height the deck top must reach at (x, y) to clear every road it crosses here (0 if none)."""
        need = 0.0
        L = math.hypot(tx, ty) or 1.0
        tx, ty = tx / L, ty / L
        for q, d, (ux, uy), (fx, fy) in self.roads(x, y, half + 0.5, own):
            if abs(tx * ux + ty * uy) > math.cos(math.radians(CROSS_DEG)):
                continue                                    # running alongside, not over
            zq = q.zf(fx, fy)
            if zq > z - 0.5:
                continue                                    # a road at deck level (a junction on the bridge)
            if self.joins_at_level(q, fx, fy, z, half):
                continue
            hmax = parse_maxheight(q.tags.get("maxheight")) if getattr(q, "tags", None) else None
            need = max(need, zq + (min(CLEAR, hmax + 0.05) if hmax else CLEAR))
            if os.environ.get("TW_HEADROOM_DEBUG") and zq + CLEAR > z:
                print(f"    headroom: deck at {x:.0f},{y:.0f} z {z:.2f} over {q.tags.get('name') or q.hw} "
                      f"(deck={q.deck is not None}) zq {zq:.2f} at {fx:.0f},{fy:.0f}")
        return need


def raise_for_headroom(rs, dk, half, soffit, under, own=None, ramp=10.0, keep_ends=False):
    """Raise a deck profile (rs points, dk heights) so its underside (top - soffit) clears every road it crosses.
    The lift fades out over `ramp` metres per metre raised; keep_ends holds both ends where they are (road decks
    whose ends meet other decks / approach ramps). -> (new dk list, metres raised at most)."""
    n = len(rs)
    if n < 2:
        return list(dk), 0.0
    s = [0.0]
    for a, b in zip(rs, rs[1:]):
        s.append(s[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    lifts = []
    for k in range(n):
        j0, j1 = max(0, k - 1), min(n - 1, k + 1)
        tx, ty = rs[j1][0] - rs[j0][0], rs[j1][1] - rs[j0][1]
        L = math.hypot(tx, ty) or 1.0
        need = under.need_over(rs[k][0], rs[k][1], dk[k], tx / L, ty / L, half, own)
        if need and need + soffit > dk[k] + 0.02:
            lifts.append((s[k], need + soffit - dk[k]))
    if not lifts:
        return list(dk), 0.0
    out = []
    for k in range(n):
        add = 0.0
        for sk, dz in lifts:
            R = max(4.0, dz * ramp)
            u = abs(s[k] - sk)
            if u < R:
                t = u / R
                add = max(add, dz * (1 - t * t * (3 - 2 * t)) if u > 1.0 else dz)
        if keep_ends:
            e = min(s[k], s[-1] - s[k])
            add *= min(1.0, e / 6.0)
        out.append(float(dk[k]) + add)
    return out, max(dz for _, dz in lifts)


def parapet_runs(rs, zl, offset, under, own, offset_line):
    """Split a parapet line at `offset` from the deck centreline into the stretches that don't stand on another
    road at deck level. -> [(points of the deck centreline, heights)] per run."""
    ln = offset_line(rs, offset)
    keep = [not under.level_road(x, y, z, 0.45, own) for (x, y), z in zip(ln, zl)]
    runs, cur = [], []
    for k, ok in enumerate(keep):
        if ok:
            cur.append(k)
        else:
            if len(cur) >= 2:
                runs.append(cur)
            cur = []
    if len(cur) >= 2:
        runs.append(cur)
    return [([rs[k] for k in r], [zl[k] for k in r]) for r in runs], keep.count(False)


def alongside_mask(rs, zl, half, under):
    """Footbridge samples that overlap a road running alongside within headroom (a duplicate of the road bridge's
    pavement, or an OSM line a few metres off) -> list of bools, True = leave this sample out."""
    out = []
    for k, ((x, y), z) in enumerate(zip(rs, zl)):
        j0, j1 = max(0, k - 1), min(len(rs) - 1, k + 1)
        tx, ty = rs[j1][0] - rs[j0][0], rs[j1][1] - rs[j0][1]
        L = math.hypot(tx, ty) or 1.0
        tx, ty = tx / L, ty / L
        bad = False
        for q, d, (ux, uy), (fx, fy) in under.roads(x, y, half + 2.6):
            if abs(tx * ux + ty * uy) <= math.cos(math.radians(CROSS_DEG)):
                continue
            pave = q.pw if (q.pave_l or q.pave_r) else 0.0
            if d > q.width / 2 + pave + 0.35 + half:         # clear of the road deck and its parapet: its own bridge
                continue
            if z - q.zf(fx, fy) < CLEAR:
                bad = True
                break
        out.append(bad)
    return out
