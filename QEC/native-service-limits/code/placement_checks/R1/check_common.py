"""Shared helpers for the Round-1 finite checks (I1 PRXQ placement lemma).

These checks are sanity/counting checks only.  The analytic proof in PROOF.md
does not depend on them.  Pure-Python + numpy/scipy, deterministic seeds.
"""
import math
import numpy as np

SEED_BASE = 20261112


def sample_simple_biregular(l0, rng, max_tries=2_000_000):
    """Uniform simple (3,8)-biregular bipartite graph by configuration model
    with rejection.  Returns (H0, tries) with H0 of shape (3*l0/8, l0)."""
    assert l0 % 8 == 0
    h0 = 3 * l0 // 8
    var_sock = np.repeat(np.arange(l0), 3)
    chk_sock = np.repeat(np.arange(h0), 8)
    for t in range(1, max_tries + 1):
        cs = chk_sock[rng.permutation(3 * l0)]
        keys = var_sock.astype(np.int64) * h0 + cs
        if np.unique(keys).size == 3 * l0:
            H0 = np.zeros((h0, l0), dtype=np.uint8)
            H0[cs, var_sock] = 1
            return H0, t
    raise RuntimeError("no simple graph sampled")


def gf2_rank_rows(rows_as_int):
    """Rank over GF(2) of a list of Python-int bit rows (destructive copy)."""
    rows = list(rows_as_int)
    piv = {}
    rank = 0
    for r in rows:
        while r:
            hb = r.bit_length() - 1
            p = piv.get(hb)
            if p is None:
                piv[hb] = r
                rank += 1
                break
            r ^= p
    return rank


def mat_to_introws(Hm):
    out = []
    for row in Hm:
        v = 0
        for j in np.nonzero(row)[0]:
            v |= 1 << int(j)
        out.append(v)
    return out


def gf2_kernel_basis(Hm):
    """Basis (list of 0/1 numpy vectors) of ker Hm over GF(2)."""
    Hm = (np.array(Hm, dtype=np.uint8) % 2).copy()
    m, n = Hm.shape
    piv_cols = []
    r = 0
    for c in range(n):
        if r == m:
            break
        p = None
        for i in range(r, m):
            if Hm[i, c]:
                p = i
                break
        if p is None:
            continue
        if p != r:
            Hm[[r, p]] = Hm[[p, r]]
        for i in range(m):
            if i != r and Hm[i, c]:
                Hm[i] ^= Hm[r]
        piv_cols.append(c)
        r += 1
    free = [c for c in range(n) if c not in set(piv_cols)]
    basis = []
    for f in free:
        v = np.zeros(n, dtype=np.uint8)
        v[f] = 1
        for i, pc in enumerate(piv_cols):
            if Hm[i, f]:
                v[pc] = 1
        basis.append(v)
    return basis


PORT_CHECK = [0, 0, 1, 2, 3, 4, 5, 5]   # port p (0..7) hangs at 3-body check PORT_CHECK[p]


def tanner_modify(H0):
    """Split every 8-body check into six 3-body checks (five t variables) and
    insert a copy variable + 2-body equality check on every original edge.

    Column order: x (l0) | y_{c,p} (8 h0) | t_{c,k} (5 h0)
    Row order:    c_{c,k} (6 h0) | e_{c,p} (8 h0)
    Returns H (uint8), plus index helpers.
    """
    h0, l0 = H0.shape
    ell = l0 + 8 * h0 + 5 * h0
    hh = 6 * h0 + 8 * h0
    H = np.zeros((hh, ell), dtype=np.uint8)
    yidx = lambda c, p: l0 + 8 * c + p
    tidx = lambda c, k: l0 + 8 * h0 + 5 * c + k           # k = 0..4  (t_1..t_5)
    cidx = lambda c, k: 6 * c + k                         # k = 0..5  (c_1..c_6)
    eidx = lambda c, p: 6 * h0 + 8 * c + p
    nbrs = []
    for c in range(h0):
        nb = [int(x) for x in np.nonzero(H0[c])[0]]
        assert len(nb) == 8
        nbrs.append(nb)
        for p, x in enumerate(nb):
            H[eidx(c, p), x] = 1
            H[eidx(c, p), yidx(c, p)] = 1
            H[cidx(c, PORT_CHECK[p]), yidx(c, p)] = 1
        for k in range(5):
            H[cidx(c, k), tidx(c, k)] = 1
            H[cidx(c, k + 1), tidx(c, k)] = 1
    return H, dict(l0=l0, h0=h0, ell=ell, h=hh, yidx=yidx, tidx=tidx,
                   cidx=cidx, eidx=eidx, nbrs=nbrs)


def unique_extension(x, info):
    """Extend x in ker H0 to the unique word of ker H (returns full vector)."""
    l0, h0 = info["l0"], info["h0"]
    z = np.zeros(info["ell"], dtype=np.uint8)
    z[:l0] = x
    for c in range(h0):
        nb = info["nbrs"][c]
        y = [int(x[v]) for v in nb]
        for p in range(8):
            z[info["yidx"](c, p)] = y[p]
        t = y[0] ^ y[1]
        z[info["tidx"](c, 0)] = t
        for k in range(1, 5):
            t ^= y[k + 1]
            z[info["tidx"](c, k)] = t
    return z


def second_singular_normalized(Hm):
    """sigma_2 of D_C^{-1/2} H D_V^{-1/2} (dense SVD)."""
    Hf = Hm.astype(float)
    dc = Hf.sum(1)
    dv = Hf.sum(0)
    Nn = Hf / np.sqrt(dc)[:, None] / np.sqrt(dv)[None, :]
    s = np.linalg.svd(Nn, compute_uv=False)
    return float(s[0]), float(s[1])
