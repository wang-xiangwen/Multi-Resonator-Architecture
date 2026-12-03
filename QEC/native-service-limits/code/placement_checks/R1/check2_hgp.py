"""Check 2: complete HGP of the modified seed (l0 = 16, n = 15892).

Verifies, on the full original X/Z lists of (C1)/hgp:checks:
  * n = ell^2 + h^2, m_X = m_Z = h*ell, check weights <= 6, DATA incidence <= 6
  * CSS commutation; every X/Z pair overlaps in 0 or exactly 2 sites
    (VV(i,j) and CC(a,b)), and overlapping pairs <-> edges of G_Q bijectively
  * GF(2) ranks of H_X, H_Z are full, so k = (ell - h)^2
  * for every overlapping pair: min(wt X, wt Z) <= 5, |U_e| <= 8
  * every original row lies in at most 9 pairs
  * exact maximum closed neighbourhood of the full-union conflict relation (<= 432)
  * G_Q degrees in {4,6,9}; |E(G_Q)| = (51 l0/4)^2; vol identities
  * sigma_2 of the normalized G_Q biadjacency equals sigma_2 of the seed (tensor rule)
"""
import os, sys, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_common import *
import scipy.sparse as sp
from scipy.sparse.linalg import svds


def build(l0=16, seed_offset=0):
    rng = np.random.default_rng(SEED_BASE + 1000 * l0 + seed_offset)
    H0, _ = sample_simple_biregular(l0, rng)
    H, info = tanner_modify(H0)
    return H0, H, info


def run(l0=16):
    H0, H, info = build(l0)
    h, ell = H.shape
    n = ell * ell + h * h
    Nc = [list(map(int, np.nonzero(H[a])[0])) for a in range(h)]      # variables of check a
    Nv = [list(map(int, np.nonzero(H[:, i])[0])) for i in range(ell)]  # checks of variable i
    dC = [len(x) for x in Nc]; dV = [len(x) for x in Nv]
    VV = lambda i, j: i * ell + j
    CC = lambda a, b: ell * ell + a * h + b
    # supports
    suppX = {}
    for a in range(h):
        for j in range(ell):
            suppX[(a, j)] = [VV(i, j) for i in Nc[a]] + [CC(a, b) for b in Nv[j]]
    suppZ = {}
    for i in range(ell):
        for b in range(h):
            suppZ[(i, b)] = [VV(i, j) for j in Nc[b]] + [CC(a, b) for a in Nv[i]]
    wX = max(len(s) for s in suppX.values()); wZ = max(len(s) for s in suppZ.values())
    inc = np.zeros(n, dtype=np.int64)
    for s in suppX.values():
        for q in s: inc[q] += 1
    for s in suppZ.values():
        for q in s: inc[q] += 1
    # site -> rows
    siteX = [[] for _ in range(n)]; siteZ = [[] for _ in range(n)]
    for key, s in suppX.items():
        for q in s: siteX[q].append(key)
    for key, s in suppZ.items():
        for q in s: siteZ[q].append(key)
    # overlaps: enumerate via shared sites
    overlap = {}
    for q in range(n):
        for kx in siteX[q]:
            for kz in siteZ[q]:
                overlap.setdefault((kx, kz), []).append(q)
    sizes = set(len(v) for v in overlap.values())
    assert sizes == {2}, sizes                       # exactly two common sites (CSS commutation)
    # bijection with edges of G_Q
    edges = []
    for a in range(h):
        for i in Nc[a]:
            for b in range(h):
                for j in Nc[b]:
                    edges.append((i, j, a, b))
    assert len(edges) == len(overlap) == (51 * l0 // 4) ** 2
    for (i, j, a, b) in edges:
        assert sorted(overlap[((a, j), (i, b))]) == sorted([VV(i, j), CC(a, b)])
    # weights / unions
    max_min_w = 0; max_union = 0; weight_pairs = {}
    for (i, j, a, b) in edges:
        x = len(suppX[(a, j)]); z = len(suppZ[(i, b)])
        assert x == dC[a] + dV[j] and z == dC[b] + dV[i]
        max_min_w = max(max_min_w, min(x, z))
        u = len(set(suppX[(a, j)]) | set(suppZ[(i, b)]))
        assert u == x + z - 2
        max_union = max(max_union, u)
        weight_pairs[(x, z)] = weight_pairs.get((x, z), 0) + 1
    # row reuse
    reuseX = {}; reuseZ = {}
    for (i, j, a, b) in edges:
        reuseX[(a, j)] = reuseX.get((a, j), 0) + 1
        reuseZ[(i, b)] = reuseZ.get((i, b), 0) + 1
    r_max = max(max(reuseX.values()), max(reuseZ.values()))
    # every original row occurs in at least one pair
    assert len(reuseX) == h * ell and len(reuseZ) == h * ell
    # conflict closed neighbourhoods (cut-independent upper bound: all pairs whose full unions meet)
    eid = {e: k for k, e in enumerate(edges)}
    site_edges = [[] for _ in range(n)]
    unions = []
    for k, (i, j, a, b) in enumerate(edges):
        U = set(suppX[(a, j)]) | set(suppZ[(i, b)])
        unions.append(U)
        for q in U: site_edges[q].append(k)
    max_pairs_per_site = max(len(x) for x in site_edges)
    max_nbhd = 0
    for k, U in enumerate(unions):
        s = set()
        for q in U: s.update(site_edges[q])
        max_nbhd = max(max_nbhd, len(s))
    # degrees of G_Q
    degVV = sorted(set(dV[i] * dV[j] for i in range(ell) for j in range(ell)))
    degCC = sorted(set(dC[a] * dC[b] for a in range(h) for b in range(h)))
    volVV = sum(dV[i] * dV[j] for i in range(ell) for j in range(ell))
    volCC = sum(dC[a] * dC[b] for a in range(h) for b in range(h))
    assert volVV == volCC == len(edges)
    # ranks
    def rank_of(supps):
        rows = []
        for s in supps.values():
            v = 0
            for q in s: v |= 1 << q
            rows.append(v)
        return gf2_rank_rows(rows)
    rX = rank_of(suppX); rZ = rank_of(suppZ)
    k_log = n - rX - rZ
    # tensor spectral rule
    Hf = H.astype(float)
    Ns = Hf / np.sqrt(Hf.sum(1))[:, None] / np.sqrt(Hf.sum(0))[None, :]
    s_seed = np.linalg.svd(Ns, compute_uv=False)
    NQ = sp.kron(sp.csr_matrix(Ns), sp.csr_matrix(Ns), format="csr")   # rows CC(a,b), cols VV(i,j)
    sQ = np.sort(svds(NQ, k=4, return_singular_vectors=False, tol=1e-10))[::-1]
    # degrees of the 0/1 biadjacency H (x) H must reproduce N (x) N
    AQ = sp.kron(sp.csr_matrix(H.astype(float)), sp.csr_matrix(H.astype(float)), format="csr")
    dr = np.asarray(AQ.sum(1)).ravel(); dcol = np.asarray(AQ.sum(0)).ravel()
    NQ2 = sp.diags(1 / np.sqrt(dr)) @ AQ @ sp.diags(1 / np.sqrt(dcol))
    assert abs(NQ - NQ2).max() < 1e-12
    out = dict(l0=l0, ell=ell, h=h, n=n, m_X=h * ell, m_Z=h * ell,
               max_check_weight=max(wX, wZ), max_data_incidence=int(inc.max()),
               min_data_incidence=int(inc.min()),
               pairs=len(edges), E_GQ_formula=(51 * l0 // 4) ** 2,
               overlap_sizes=sorted(sizes), max_of_min_pair_weight=max_min_w,
               max_full_union=max_union, weight_pair_census={str(k): v for k, v in sorted(weight_pairs.items())},
               max_row_reuse=r_max, max_pairs_through_one_site=max_pairs_per_site,
               max_conflict_closed_nbhd=max_nbhd,
               degVV=degVV, degCC=degCC, vol_GQ=2 * len(edges),
               rank_HX=rX, rank_HZ=rZ, k_logical=k_log, k_formula=(ell - h) ** 2,
               sigma_seed_top3=[round(float(x), 8) for x in s_seed[:3]],
               sigma_GQ_top4=[round(float(x), 8) for x in sQ],
               sigma2_GQ_equals_sigma2_seed=bool(abs(sQ[1] - s_seed[1]) < 1e-7))
    assert out["max_check_weight"] <= 6 and out["max_data_incidence"] <= 6
    assert max_min_w <= 5 and max_union <= 8 and r_max <= 9 and max_nbhd <= 432
    assert max_pairs_per_site <= 27 and max_nbhd <= 8 * 27      # optional sharpening Delta <= 216
    assert rX == h * ell and rZ == h * ell and k_log == (ell - h) ** 2
    assert out["sigma2_GQ_equals_sigma2_seed"]
    return out


if __name__ == "__main__":
    l0s = [int(x) for x in sys.argv[1:]] or [16, 24]
    print(json.dumps([run(l0) for l0 in l0s], indent=1))
