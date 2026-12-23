"""Measure the painted lines in every segmented survey photo.

The vanishing point of the road (u0, v0) is found per photo as the point that makes the kerbs and painted lines
parallel on the ground. With it, a pixel's lateral position is X = (u - u0) / (v - v0) in camera heights and its
distance is proportional to 1 / (v - v0): neither needs the focal length. Each line's painted fraction (duty) is read
from the photo along the line at equal ground steps; UK patterns are told apart by it (centre 2/4 and 3/6 = 0.33,
hazard 4/2 and 6/3 = 0.67, lane 1/5 and 2/7 ~ 0.2, solid = 1).
-> cache3/survey/lines.json : id -> {u0, v0, q, L, R, lines: [[X, duty, yellow, contrast, z-span]]}"""
import json, math, os, sys
from concurrent.futures import ProcessPoolExecutor
import cv2, numpy as np
cv2.setNumThreads(1)

C3 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache3")
ROADISH = (13, 14, 24, 23, 8, 7, 10, 41, 36, 43)
VEH = (52, 54, 55, 56, 57, 59, 60, 61, 62, 20, 21)


def undistort_pts(u, v, cam, w, h):
    f, k1, k2 = cam
    s = max(w, h)
    x, y = (u - w / 2) / (f * s), (v - h / 2) / (f * s)
    a, b = x, y
    for _ in range(5):
        r2 = a * a + b * b
        d = 1 + r2 * (k1 + k2 * r2)
        a, b = x / d, y / d
    return a * f * s + w / 2, b * f * s + h / 2


def distort_pts(u, v, cam, w, h):
    f, k1, k2 = cam
    s = max(w, h)
    x, y = (u - w / 2) / (f * s), (v - h / 2) / (f * s)
    r2 = x * x + y * y
    d = 1 + r2 * (k1 + k2 * r2)
    return x * d * f * s + w / 2, y * d * f * s + h / 2


def runs(row):
    e = np.flatnonzero(np.diff(np.r_[0, row.astype(np.int8), 0]))
    return e[::2], e[1::2]


def measure(fr):
    try:
        sg = cv2.imread(os.path.join(C3, "mly_seg", fr["id"] + ".png"), 0)
        im = cv2.imread(os.path.join(C3, "mly_photos", fr["id"] + ".jpg"))
        if sg is None or im is None:
            return None
        h, w = sg.shape
        road = np.isin(sg, ROADISH)
        ys = np.flatnonzero(road.sum(1) > w * 0.02)
        if len(ys) < 40:
            return {"id": fr["id"], "bad": "no road"}
        top = ys[0]
        mk, cu, le, ri = [], [], [], []
        lm, kb = sg == 24, sg == 2
        for y in range(top, h, 2):
            a, b = runs(lm[y])
            for p, q in zip(a, b):
                if 1 <= q - p <= 0.09 * w:
                    mk.append(((p + q - 1) / 2, y))
            a, b = runs(road[y])
            if len(a) == 0:
                continue
            k = [j for j in range(len(a)) if b[j] - a[j] > 6]
            if not k:
                continue
            x0, x1 = a[k[0]], b[k[-1]] - 1
            # only real kerb / verge edges: not a vehicle, the bonnet or the photo edge
            if x0 > 2 and sg[y, max(x0 - 3, 0)] not in VEH + (64, 63):
                le.append((x0, y))
            if x1 < w - 3 and sg[y, min(x1 + 3, w - 1)] not in VEH + (64, 63):
                ri.append((x1, y))
        cam = fr["cam"]
        und = lambda L: np.array(undistort_pts(*np.array(L, float).T, cam, w, h)).T if L else np.zeros((0, 2))
        M, Le, Ri = und(mk), und(le), und(ri)
        A = np.vstack([M, Le, Ri])
        if len(A) < 60:
            return {"id": fr["id"], "bad": "few points"}
        # vanishing point: the (u0, v0) - and bend c - for which the points fall on the fewest parallel lines. The
        # bin is a fixed share of the road's own spread, or a horizon set too high would win by squeezing everything
        wt = np.r_[np.full(len(M), 2.0), np.ones(len(Le) + len(Ri))]
        prior = fr.get("v0")

        # the same rows are judged for every candidate: from a little below the first road row down
        ref = (prior * h if prior is not None else top) + 0.06 * h
        fix = A[:, 1] > ref
        if fix.sum() < 40:
            return {"id": fr["id"], "bad": "few points"}
        A, wt = A[fix], wt[fix]
        ww = wt * np.minimum((A[:, 1] - ref + 0.06 * h) / (0.15 * h), 1.5)

        def score(u0, v0, c=0.0):
            dv = A[:, 1] - v0
            if dv.min() < 0.02 * h:
                return 0.0
            X = (A[:, 0] - u0 - c * h * h * 0.01 / dv) / dv
            p0, p1 = np.percentile(X, (4, 96))
            if p1 - p0 < 0.4:
                return 0.0
            k = ((X - p0) / (p1 - p0) * 90 + 8).astype(int)
            m = (k >= 0) & (k < 106)
            H = np.bincount(k[m], ww[m], 107)
            H = H + 0.5 * np.r_[H[1:], 0] + 0.5 * np.r_[0, H[:-1]]
            return float((H ** 2).sum()) / float(ww.sum()) ** 2
        best = (0.0, 0.5 * w, prior * h if prior else (top / h + 0.0) * h, 0.0)
        V = np.arange(max(top / h - 0.07, 0.12), min(top / h + 0.03, 0.8), 0.01) if prior is None else \
            prior + np.arange(-0.018, 0.0181, 0.006)
        Cs = (0.0,) if prior is None else (-1.2, -0.8, -0.5, -0.3, -0.15, 0.0, 0.15, 0.3, 0.5, 0.8, 1.2)
        for u in np.arange(0.2, 0.801, 0.02) * w:
            for v in (V if prior is None else V[1::2]) * h:
                for c in Cs:
                    q = score(u, v, c)
                    if q > best[0]:
                        best = (q, u, v, c)
        for du, dv_, dc in ((0.008, 0.006, 0.1), (0.003, 0.003, 0.05)):
            _, u1, v1, c1 = best
            for u in u1 + np.arange(-2, 3) * du * w:
                for v in v1 + np.arange(-2, 3) * dv_ * h:
                    if prior is not None and abs(v / h - prior) > 0.022:
                        continue
                    for c in c1 + (np.arange(-1, 2) * dc if prior is not None else np.zeros(1)):
                        q = score(u, v, c)
                        if q > best[0]:
                            best = (q, u, v, c)
        sc, u0, v0, c0 = best
        if prior is None:
            return {"id": fr["id"], "v0": round(v0 / h, 4), "q": round(sc, 4)}

        def X_of(P):
            if not len(P):
                return np.zeros(0)
            dv = P[:, 1] - v0
            ok = dv > 0.055 * h
            return (P[ok, 0] - u0 - c0 * h * h * 0.01 / dv[ok]) / dv[ok]
        out = {"id": fr["id"], "u0": round(u0 / w, 4), "v0": round(v0 / h, 4), "c": round(c0, 3), "q": round(sc, 4)}
        for k, P in (("L", Le), ("R", Ri)):
            X = X_of(P)
            if len(X) > 12:
                md = float(np.median(X))
                out[k] = [round(md, 2), round(float(np.median(np.abs(X - md))), 3), len(X)]
        # lines: peaks of the marking histogram
        X = X_of(M)
        lines = []
        if len(X) >= 8:
            H = np.bincount(np.clip(((X + 9) / 0.05).astype(int), 0, 359), minlength=360).astype(float)
            G = np.convolve(H, [1, 1, 1, 1, 1], "same")
            lab = cv2.cvtColor(im, cv2.COLOR_BGR2LAB).astype(np.float32)
            while True:
                k = int(np.argmax(G))
                if G[k] < 7 or len(lines) >= 8:
                    break
                sel = np.abs(X - ((k + 0.5) * 0.05 - 9)) < 0.15
                x0 = float(np.median(X[sel])) if sel.any() else (k + 0.5) * 0.05 - 9
                G[max(k - 6, 0):k + 7] = 0
                lines.append(line_profile(lab, sg, x0, u0, v0, c0, cam, w, h))
        out["lines"] = [q for q in lines if q]
        return out
    except Exception as e:
        return {"id": fr["id"], "bad": repr(e)[:80]}


def line_profile(lab, sg, x0, u0, v0, c0, cam, w, h):
    # equal ground steps: distance ~ 1/(v - v0); from the bonnet to 0.06 h under the horizon
    t = np.linspace(1 / (0.42 * h), 1 / (0.055 * h), 260)
    dv = 1 / t
    v = v0 + dv
    off = np.arange(-0.42, 0.4201, 0.03)
    Xs = x0 + off
    U = u0 + Xs[None] * dv[:, None] + c0 * h * h * 0.01 / dv[:, None]
    Vv = np.repeat(v[:, None], len(off), 1)
    a, b = distort_pts(U, Vv, cam, w, h)
    I = cv2.remap(lab, a.astype(np.float32), b.astype(np.float32), cv2.INTER_LINEAR, borderValue=(-1, 0, 0))
    ia, ib = np.clip(a.round().astype(int), 0, w - 1), np.clip(b.round().astype(int), 0, h - 1)
    ins = (a > 1) & (a < w - 2) & (b > 1) & (b < h - 2)
    C = np.isin(sg[ib, ia], ROADISH) & ins
    m0 = len(off) // 2
    good = C[:, m0 - 4:m0 + 5].mean(1) > 0.8
    if good.sum() < 60:
        return None
    Lx = I[..., 0]
    mid = Lx[:, m0 - 4:m0 + 5].max(1)
    side = np.median(np.c_[Lx[:, :5], Lx[:, -5:]], 1)
    con = mid - side
    con = np.convolve(con, np.ones(3) / 3, "same")
    cg = con[good]
    hi, lo = np.percentile(cg, 92), np.percentile(cg, 8)
    thr = max(6.0, 0.45 * hi)
    if hi < 9:
        return None
    on = (con > thr) & good
    duty = on.sum() / good.sum()
    j = np.argmax(Lx[:, m0 - 4:m0 + 5], 1) + m0 - 4
    yel = float(np.median((I[np.arange(len(t)), j, 2] - np.median(np.c_[I[:, :5, 2], I[:, -5:, 2]], 1))[on])) if on.any() else 0
    # mean cross profile where painted, for double lines and width
    cs = (Lx - side[:, None])[on].mean(0) if on.any() else np.zeros(len(off))
    # two lines side by side (double white / hatching edge): painted share of each half on its own
    dbl = None
    pk = [j for j in range(1, len(off) - 1) if cs[j] >= cs[j - 1] and cs[j] > cs[j + 1] and cs[j] > 0.45 * cs.max()]
    if len(pk) >= 2 and cs.max() > 8:
        p, q = sorted(sorted(pk, key=lambda j: -cs[j])[:2])
        if 3 <= q - p <= 10 and cs[p:q + 1].min() < 0.72 * min(cs[p], cs[q]):
            dd = []
            for j in (p, q):
                z = np.convolve(Lx[:, max(j - 1, 0):j + 2].max(1) - side, np.ones(3) / 3, "same")
                hz = np.percentile(z[good], 92)
                dd.append(round(float(((z > max(6.0, 0.45 * hz)) & good).sum() / good.sum()), 2))
            dbl = dd + [round((q - p) * 0.03, 2)]
    # period in units of (camera height x focal): count the painted runs over the good span
    a_, b_ = runs(on & good)
    nrun = int(((b_ - a_) >= 3).sum())
    return [round(x0, 3), round(float(duty), 3), round(yel, 1), round(float(hi), 1), int(good.sum()), nrun,
            [int(c) for c in np.round(cs / max(cs.max(), 1e-6) * 9)], dbl]


def main():
    F = json.load(open(os.path.join(C3, "survey", "frames.json")))["frames"]
    ALL = F
    F = [f for f in F if os.path.exists(os.path.join(C3, "mly_seg", f["id"] + ".png"))]
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    fn = os.path.join(C3, "survey", "lines.json" if not n else "lines_test.json")
    if n:
        want = {F[k]["id"] for k in np.random.default_rng(1).choice(len(F), min(n, len(F)), replace=False)}
        sq = {f["seq"] for f in F if f["id"] in want}
        F = [f for f in F if f["seq"] in sq]
    # full run: carry on from an earlier one (delete lines.json / horizons.json after changing measure())
    hf = os.path.join(C3, "survey", "horizons.json")
    done = json.load(open(fn)) if not n and os.path.exists(fn) else {}
    hor = json.load(open(hf)) if not n and done and os.path.exists(hf) else {}
    # the horizon belongs to the camera mount: per drive, the median of up to 80 photos fitted freely
    from collections import Counter, defaultdict
    seq = defaultdict(list)
    for f in F:
        seq[f["seq"]].append(f)
    if not n:                                    # a drive still being segmented has no settled horizon yet: next run
        tot = Counter(f["seq"] for f in ALL)
        seq = {k: g for k, g in seq.items() if len(g) >= 0.5 * tot[k] or k in hor}
        F = [f for g in seq.values() for f in g]
    rng = np.random.default_rng(2)
    probe = [g[k] for q, g in seq.items() if q not in hor for k in rng.permutation(len(g))[:80]]
    with ProcessPoolExecutor(12) as ex:
        v = defaultdict(list)
        for f, r in zip(probe, ex.map(measure, probe, chunksize=8)):
            if r and "v0" in r:
                v[f["seq"]].append((r["v0"], r["q"]))
        for k, L in v.items():
            L.sort(key=lambda a: -a[1])
            hor[k] = float(np.median([a[0] for a in L[:max(5, len(L) // 3)]]))
        F = [dict(f, v0=hor[f["seq"]]) for f in F if f["seq"] in hor]
        if n:
            F = [f for f in F if f["id"] in want]
        F = [f for f in F if f["id"] not in done]
        out = [r for r in ex.map(measure, F, chunksize=8) if r]
    json.dump({**done, **{r["id"]: r for r in out}}, open(fn, "w"))
    if not n:
        json.dump(hor, open(hf, "w"))
    print(len(out), "photos,", sum("bad" in r for r in out), "unusable,", sum(len(r.get("lines", ())) for r in out), "lines")


if __name__ == "__main__":
    main()
