"""Check 3: the s = 6 planar installation (Appendix B of v8.8.1) and whole-home tiles.

For the square installation L = M = K, h = 1 (s = 6):
  * cubic simple cell graph, B = 2K^2 + 4K cells, N = 3B carriers, 3 homes per cell
  * distinct centres have l_infinity separation >= 1
  * Sigma_home = sum_b (x-span + y-span of {b} u N(b)) = 8B - 12   (K >= 2)   [eq. (B2)]
  * for integer tile side a and every half-integer shift:
      - every tile owns <= a^2 centres (<= 3 a^2 carriers)
      - m_b <= 4
      - mean over shifts of |Q| <= Sigma_home / a ; hence some shift has |Q| <= Sigma_home/a
  * for n with K = ceil(sqrt n), a = floor(sqrt(n)/8):  min_shift M <= 32B/a and <= 1536 sqrt(n)
"""
import sys, json, math
from fractions import Fraction as Fr
import numpy as np


def installation(K):
    cen = {}
    for i in range(1, K + 1):
        for j in range(1, K + 1):
            cen[("u", i, j)] = (Fr(8 * i + 1, 2), Fr(8 * j + 1, 2))
            cen[("v", i, j)] = (Fr(8 * i - 1, 2), Fr(8 * j - 1, 2))
    for i in range(1, K + 1):
        cen[("S", i)] = (Fr(4 * i), Fr(2))
        cen[("N", i)] = (Fr(4 * i), Fr(4 * K + 2))
        cen[("E", i)] = (Fr(4 * K + 2), Fr(4 * i))
        cen[("W", i)] = (Fr(2), Fr(4 * i))
    edges = set()
    def add(p, q):
        assert p != q
        e = frozenset((p, q)); assert e not in edges; edges.add(e)
    for i in range(1, K + 1):
        for j in range(1, K + 1):
            add(("u", i, j), ("v", i, j))
            if i < K: add(("u", i, j), ("v", i + 1, j))
            if j < K: add(("u", i, j), ("v", i, j + 1))
    for i in range(1, K + 1):
        add(("S", i), ("v", i, 1)); add(("W", i), ("v", 1, i))
        add(("N", i), ("u", i, K)); add(("E", i), ("u", K, i))
    cyc = [("S", i) for i in range(1, K + 1)] + [("E", j) for j in range(1, K + 1)] \
        + [("N", i) for i in range(K, 0, -1)] + [("W", j) for j in range(K, 0, -1)]
    for t in range(len(cyc)):
        add(cyc[t], cyc[(t + 1) % len(cyc)])
    nb = {c: [] for c in cen}
    for e in edges:
        p, q = tuple(e); nb[p].append(q); nb[q].append(p)
    return cen, edges, nb


def basic_checks(K):
    cen, edges, nb = installation(K)
    B = len(cen)
    assert B == 2 * K * K + 4 * K
    assert all(len(v) == 3 for v in nb.values())
    assert len(edges) == 3 * B // 2
    # no two centres share an integer-aligned half-open unit square (necessary consequence of
    # l_infinity separation >= 1; the exact minimum separation is computed in linf_sep)
    seen = {}
    for c, (x, y) in cen.items():
        key = (math.floor(x), math.floor(y))
        assert key not in seen, (c, seen.get(key))
        seen[key] = c
    sig = Fr(0)
    for b in cen:
        xs = [cen[b][0]] + [cen[q][0] for q in nb[b]]
        ys = [cen[b][1]] + [cen[q][1] for q in nb[b]]
        sig += (max(xs) - min(xs)) + (max(ys) - min(ys))
    maxlen2 = max((cen[p][0] - cen[q][0]) ** 2 + (cen[p][1] - cen[q][1]) ** 2
                  for p, q in (tuple(e) for e in edges))
    return cen, nb, B, sig, maxlen2


def linf_sep(cen):
    P = np.array([[float(x), float(y)] for x, y in cen.values()])
    order = np.argsort(P[:, 0])
    P = P[order]
    best = 1e9
    for t in range(len(P)):
        u = t + 1
        while u < len(P) and P[u, 0] - P[t, 0] <= 1.0:      # pairs with x-gap > 1 are farther than 1
            d = max(abs(P[u, 0] - P[t, 0]), abs(P[u, 1] - P[t, 1]))
            best = min(best, d); u += 1
    return best                                              # exact minimum l_infinity separation


def tile_stats(cen, nb, a, shifts=None):
    names = list(cen)
    idx = {c: t for t, c in enumerate(names)}
    X2 = np.array([int(2 * cen[c][0]) for c in names])     # doubled coordinates (integers)
    Y2 = np.array([int(2 * cen[c][1]) for c in names])
    NB = np.array([[idx[q] for q in nb[c]] for c in names])
    res = []
    grid = range(0, 2 * a) if shifts is None else shifts
    for sx in grid:                      # shift = sx/2, sy/2
        tx = (X2 - sx) // (2 * a)
        for sy in grid:
            ty = (Y2 - sy) // (2 * a)
            tid = tx * 100003 + ty
            _, counts = np.unique(tid, return_counts=True)
            four = np.stack([tid, tid[NB[:, 0]], tid[NB[:, 1]], tid[NB[:, 2]]], axis=1)
            four.sort(axis=1)
            mb = 1 + (np.diff(four, axis=1) != 0).sum(axis=1)
            Q = int((mb >= 2).sum()); M = int(mb[mb >= 2].sum())
            res.append((sx, sy, int(counts.max()), int(mb.max()), Q, M))
    return res


def run():
    out = {"installation": [], "tiles": [], "family_scale": []}
    for K in list(range(2, 41)) + [64, 127]:
        cen, nb, B, sig, maxlen2 = basic_checks(K)
        sep = linf_sep(cen)
        assert sig == 8 * B - 12, (K, sig, 8 * B - 12)
        assert sep >= 1.0 - 1e-12 and maxlen2 <= 16
        out["installation"].append(dict(K=K, B=B, N=3 * B, Sigma_home=str(sig),
                                        eightB_minus_12=8 * B - 12, min_linf_sep=sep,
                                        max_edge_len_sq=str(maxlen2)))
    for K, a_list in [(8, [1, 2, 3, 5]), (16, [1, 2, 4, 7]), (32, [2, 4, 8]), (40, [3, 5, 9])]:
        cen, nb, B, sig, _ = basic_checks(K)
        for a in a_list:
            st = tile_stats(cen, nb, a)
            maxc = max(s[2] for s in st); maxmb = max(s[3] for s in st)
            meanQ = Fr(sum(s[4] for s in st), len(st))
            minQ = min(s[4] for s in st); minM = min(s[5] for s in st); maxM = max(s[5] for s in st)
            assert maxc <= a * a and maxmb <= 4
            assert meanQ <= sig / a, (K, a, meanQ, sig / a)
            assert minQ <= sig / a and minM < Fr(32 * B, a)
            out["tiles"].append(dict(K=K, a=a, shifts=len(st), max_centres_per_tile=maxc, a2=a * a,
                                     max_m_b=maxmb, mean_Q=float(meanQ), Sigma_over_a=float(sig / a),
                                     min_Q=minQ, min_M=minM, max_M=maxM, bound_32B_over_a=float(Fr(32 * B, a))))
    # sizes following the family: n = 3973 l0^2 / 64
    for l0 in [16, 24, 32, 48]:
        n = 3973 * l0 * l0 // 64
        K = math.isqrt(n - 1) + 1
        a = math.isqrt(n) // 8
        assert K * K >= n > (K - 1) ** 2 and a == int(math.floor(math.sqrt(n) / 8))
        cen, nb, B, sig, _ = basic_checks(K)
        st = tile_stats(cen, nb, a)
        best = min(st, key=lambda s: (s[5], s[0], s[1]))
        first_ok = next(s for s in st if s[4] <= sig / a)
        assert B <= 3 * n and a >= math.sqrt(n) / 16
        assert first_ok[5] < 32 * B / a <= 1536 * math.sqrt(n)
        out["family_scale"].append(dict(l0=l0, n=n, K=K, B_hw=B, N=3 * B, a_tile=a,
                                        max_carriers_per_tile=3 * max(s[2] for s in st), cap_3a2=3 * a * a,
                                        Sigma_over_a=float(sig / a),
                                        first_shift_with_Q_le_Sigma_over_a=dict(shift=(first_ok[0] / 2, first_ok[1] / 2), Q=first_ok[4], M=first_ok[5]),
                                        best_shift=dict(shift=(best[0] / 2, best[1] / 2), Q=best[4], M=best[5]),
                                        max_M_over_shifts=max(s[5] for s in st),
                                        M_over_sqrt_n_first=first_ok[5] / math.sqrt(n),
                                        bound_32B_over_a=32 * B / a, m0_sqrt_n=1536 * math.sqrt(n)))
    return out


if __name__ == "__main__":
    print(json.dumps(run(), indent=1))
