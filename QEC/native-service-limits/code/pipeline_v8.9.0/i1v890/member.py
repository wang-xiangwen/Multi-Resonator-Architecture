"""Code members: good (3,8) seed, gadget replacement, ordinary self-HGP.

Sources: seed:family (good graph: full row rank, sigma_2(H0) <= (1-g0) sqrt 24,
d(ker H0) > alpha l0), seed:gadget (equation seed:gadget), hgp:checks and
seed:hgp-syndromes (VV coordinates first, then CC; X rows (u,j), Z rows (i,v)).
Labeling (decision D3): "r3" = per-check interleaved (default), "r1" = the
Round-1 order x | y | t and c | e, kept only for field-by-field comparison.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from . import gf2
from .canon import SpecError, identity, require
from .constants import G0

MEMBER_SCHEMA = "i1-v8.9.0-member-v1"
SEED_SCHEMA = "i1-v8.9.0-seed-v1"
PORT_CHECK = (0, 0, 1, 2, 3, 4, 5, 5)  # y_{c,p} sits in ternary check c_{1+PORT_CHECK[p]}


def _det(matrix):
    """Exact determinant of a small Fraction matrix (Bareiss-free Gaussian elimination)."""
    m = [list(map(Fraction, row)) for row in matrix]
    size = len(m)
    det = Fraction(1)
    for col in range(size):
        pivot = next((r for r in range(col, size) if m[r][col] != 0), None)
        if pivot is None:
            return Fraction(0)
        if pivot != col:
            m[col], m[pivot] = m[pivot], m[col]
            det = -det
        det *= m[col][col]
        for r in range(col + 1, size):
            factor = m[r][col] / m[col][col]
            if factor:
                for c in range(col, size):
                    m[r][c] -= factor * m[col][c]
    return det


def seed_certificate(rows, l0):
    """Explicit good-graph certificate for a frozen (3,8) seed (decision D2)."""
    require(l0 % 8 == 0 and l0 > 0, "seed:family", "l0 must be a positive multiple of 8", l0=l0)
    h0 = 3 * l0 // 8
    rows = [tuple(sorted(int(c) for c in row)) for row in rows]
    require(len(rows) == h0, "seed:family", "seed must have 3 l0/8 rows", rows=len(rows), h0=h0)
    for r, row in enumerate(rows):
        require(len(row) == 8 and len(set(row)) == 8, "seed:family", "each check has 8 distinct neighbours", row=r)
        require(all(0 <= c < l0 for c in row), "seed:family", "column index out of range", row=r)
    degrees = [0] * l0
    for row in rows:
        for c in row:
            degrees[c] += 1
    require(all(d == 3 for d in degrees), "seed:family", "every variable has degree 3", degrees=degrees)
    ints = gf2.rows_to_ints(rows)
    rank = gf2.rank(ints)
    require(rank == h0, "seed:family", "seed must have full row rank over GF(2)", rank=rank, h0=h0)
    basis = gf2.kernel_basis(ints, l0)
    if len(basis) <= 20:
        d_min, words = gf2.min_weight(basis)
    else:
        d_min, words = None, None
    # alpha = 1/(4 A0^2), A0 = 8 e^{5/2}  =>  alpha = 1/(256 e^5) < 1/(256 * 2.71828^5)
    e_lower = Fraction(271828, 100000)
    alpha_upper = 1 / (256 * e_lower ** 5)
    distance_ok = d_min is not None and Fraction(d_min) > alpha_upper * l0
    # spectral: sigma_2(H0)^2 <= (1-g0)^2 * 24 = 10584/625 on the complement of the all-ones vector
    gram = [[sum(1 for c in rows[a] if c in set(rows[b])) for b in range(h0)] for a in range(h0)]
    top_ok = all(sum(gram[a]) == 24 for a in range(h0))
    bound = (1 - G0) ** 2 * 24
    require(bound == Fraction(10584, 625), "seed:family", "spectral threshold arithmetic")
    numerator, denominator = bound.numerator, bound.denominator
    a_mat = [[(numerator if a == b else 0) - denominator * gram[a][b] for b in range(h0)] for a in range(h0)]
    # B = [e_1 - e_h0, ..., e_{h0-1} - e_h0]
    last = h0 - 1
    c_mat = [[a_mat[i][j] - a_mat[i][last] - a_mat[last][j] + a_mat[last][last] for j in range(last)]
             for i in range(last)]
    minors = [_det([row[:k] for row in c_mat[:k]]) for k in range(1, last + 1)]
    spectral_ok = top_ok and all(m > 0 for m in minors)
    cert = {
        "l0": l0, "h0": h0, "rows": [list(r) for r in rows], "row_weights": [len(r) for r in rows],
        "column_degrees": degrees, "gf2_rank": rank, "kernel_dimension": len(basis),
        "kernel_nonzero_words_enumerated": words, "kernel_min_weight": d_min,
        "alpha_l0_upper": alpha_upper * l0, "distance_condition": distance_ok,
        "gram_row_sums_all_24": top_ok, "spectral_test": "B^T(10584 I - 625 H0 H0^T)B positive definite",
        "leading_principal_minors": [str(m) for m in minors], "spectral_condition": spectral_ok,
    }
    require(distance_ok, "seed:family", "kernel distance condition fails", d_min=d_min)
    require(spectral_ok, "seed:family", "spectral certificate fails", minors=[str(m) for m in minors])
    cert["sha256"] = identity(SEED_SCHEMA, {"l0": l0, "rows": cert["rows"]})
    return cert


def gadget_expand(rows, l0, labeling="r3"):
    """Replacement graph T (seed:gadget).  Returns (Hs rows, ell, h, col labels, row labels)."""
    h0 = 3 * l0 // 8
    nbrs = [sorted(int(c) for c in row) for row in rows]
    if labeling == "r3":
        cols = [("x", i) for i in range(l0)]
        rlabels, rsets = [], []
        for c in range(h0):
            ys = [("y", c, p) for p in range(8)]
            ts = [("t", c, k) for k in range(5)]
            cols += ys + ts
            for p in range(8):
                rlabels.append(("e", c, p))
                rsets.append([("x", nbrs[c][p]), ys[p]])
            rlabels.append(("c", c, 0))
            rsets.append([ys[0], ys[1], ts[0]])
            for k in range(1, 5):
                rlabels.append(("c", c, k))
                rsets.append([ts[k - 1], ys[k + 1], ts[k]])
            rlabels.append(("c", c, 5))
            rsets.append([ts[4], ys[6], ys[7]])
    elif labeling == "r1":
        cols = [("x", i) for i in range(l0)]
        cols += [("y", c, p) for c in range(h0) for p in range(8)]
        cols += [("t", c, k) for c in range(h0) for k in range(5)]
        rlabels = [("c", c, k) for c in range(h0) for k in range(6)] + [("e", c, p) for c in range(h0) for p in range(8)]
        members = {lab: [] for lab in rlabels}
        for c in range(h0):
            for p in range(8):
                members[("e", c, p)] += [("x", nbrs[c][p]), ("y", c, p)]
                members[("c", c, PORT_CHECK[p])].append(("y", c, p))
            for k in range(5):
                members[("c", c, k)].append(("t", c, k))
                members[("c", c, k + 1)].append(("t", c, k))
        rsets = [members[lab] for lab in rlabels]
    else:
        raise SpecError("D3", "unknown labeling", labeling=labeling)
    index = {lab: k for k, lab in enumerate(cols)}
    hs = [tuple(sorted(index[x] for x in row)) for row in rsets]
    ell, h = len(cols), len(hs)
    require(8 * ell == 47 * l0 and 8 * h == 42 * l0, "seed:gadget", "replacement sizes", ell=ell, h=h)
    return hs, ell, h, cols, rlabels


def check_gadget_graph(hs, ell, l0):
    """Degree, edge-count and full-rank facts stated after seed:gadget."""
    col_deg = [0] * ell
    for row in hs:
        for c in row:
            col_deg[c] += 1
    row_deg = [len(r) for r in hs]
    require(set(col_deg) <= {2, 3} and set(row_deg) <= {2, 3}, "seed:gadget", "degrees two and three")
    for r, row in enumerate(hs):
        for c in row:
            require(row_deg[r] == 2 or col_deg[c] == 2, "seed:gadget", "every edge has a degree-two endpoint",
                    row=r, col=c)
    edges = sum(row_deg)
    require(4 * edges == 51 * l0, "seed:gadget", "|E(T)| = 51 l0/4", edges=edges)
    rank = gf2.rank(gf2.rows_to_ints(hs))
    require(rank == len(hs), "seed:gadget", "H_s has full row rank", rank=rank, h=len(hs))
    return {"edges": edges, "row_degrees": sorted(set(row_deg)), "column_degrees": sorted(set(col_deg)),
            "rank": rank}


@dataclass(frozen=True)
class Member:
    name: str
    kind: str                 # "gadget" or "toy"
    labeling: str
    hs: tuple                 # rows of H_s (tuples of column indices)
    ell: int
    h: int
    l0: int | None
    seed_rows: tuple | None
    x_checks: tuple           # ((u, j), support tuple of data indices)
    z_checks: tuple           # ((i, v), support tuple)
    sha256: str

    @property
    def n(self):
        return self.ell * self.ell + self.h * self.h

    @property
    def k(self):
        return (self.ell - self.h) ** 2

    @property
    def m(self):
        return len(self.x_checks) + len(self.z_checks)

    def vv(self, i, j):
        return i * self.ell + j

    def cc(self, u, v):
        return self.ell * self.ell + u * self.h + v

    def data_label(self, d):
        if d < self.ell * self.ell:
            return ("VV",) + divmod(d, self.ell)
        return ("CC",) + divmod(d - self.ell * self.ell, self.h)

    def checks(self):
        """All original checks in list order: X rows (u,j) lex, then Z rows (i,v) lex."""
        return [("X",) + c for c in self.x_checks] + [("Z",) + c for c in self.z_checks]

    def as_json(self):
        return {"name": self.name, "kind": self.kind, "labeling": self.labeling, "ell": self.ell, "h": self.h,
                "l0": self.l0, "n": self.n, "k": self.k, "m": self.m, "hs": [list(r) for r in self.hs],
                "seed_rows": None if self.seed_rows is None else [list(r) for r in self.seed_rows],
                "sha256": self.sha256}


def self_hgp(hs, ell):
    h = len(hs)
    colnb = [[] for _ in range(ell)]
    for u, row in enumerate(hs):
        for i in row:
            colnb[i].append(u)
    vv = lambda i, j: i * ell + j
    cc = lambda u, v: ell * ell + u * h + v
    x_checks = tuple(((u, j), tuple(sorted([vv(i, j) for i in hs[u]] + [cc(u, v) for v in colnb[j]])))
                     for u in range(h) for j in range(ell))
    z_checks = tuple(((i, v), tuple(sorted([vv(i, j) for j in hs[v]] + [cc(u, v) for u in colnb[i]])))
                     for i in range(ell) for v in range(h))
    return x_checks, z_checks


def make_member(name, hs, ell, *, kind, labeling="given", l0=None, seed_rows=None):
    hs = tuple(tuple(sorted(int(c) for c in row)) for row in hs)
    require(all(len(r) > 0 for r in hs), "hgp:checks", "empty seed row")
    require(all(0 <= c < ell for r in hs for c in r), "hgp:checks", "column out of range")
    rank = gf2.rank(gf2.rows_to_ints(hs))
    require(rank == len(hs), "ct:syndrome-character", "H_s must have full row rank for the right inverse",
            rank=rank, h=len(hs))
    x_checks, z_checks = self_hgp(hs, ell)
    body = {"kind": kind, "labeling": labeling, "ell": ell, "hs": [list(r) for r in hs], "l0": l0,
            "seed_rows": None if seed_rows is None else [list(r) for r in seed_rows]}
    return Member(name, kind, labeling, hs, ell, len(hs), l0,
                  None if seed_rows is None else tuple(tuple(r) for r in seed_rows),
                  x_checks, z_checks, identity(MEMBER_SCHEMA, body))


def gadget_member(name, seed_rows, l0, labeling="r3"):
    seed_certificate(seed_rows, l0)
    hs, ell, h, _, _ = gadget_expand(seed_rows, l0, labeling)
    check_gadget_graph(hs, ell, l0)
    return make_member(name, hs, ell, kind="gadget", labeling=labeling, l0=l0,
                       seed_rows=[sorted(r) for r in seed_rows])


def member_facts(member):
    """w, v, ranks, k and the code-summary identities (ct:code-summary)."""
    weights = [len(s) for _, s in member.x_checks + member.z_checks]
    incidence = [0] * member.n
    for _, s in member.x_checks + member.z_checks:
        for d in s:
            incidence[d] += 1
    hx = gf2.rows_to_ints([s for _, s in member.x_checks])
    hz = gf2.rows_to_ints([s for _, s in member.z_checks])
    # CSS commutation H_X H_Z^T = 0 (hgp:checks)
    commute = all(gf2.popcount(a & b) % 2 == 0 for a in hx for b in hz) if member.n <= 200 else None
    facts = {"n": member.n, "k": member.k, "m_X": len(hx), "m_Z": len(hz), "w": max(weights),
             "v": max(incidence), "rank_H_X": gf2.rank(hx), "rank_H_Z": gf2.rank(hz),
             "css_commutation_checked": commute}
    require(facts["rank_H_X"] == member.h * member.ell and facts["rank_H_Z"] == member.h * member.ell,
            "seed:hgp-syndromes", "original check matrices have rank h*ell", **facts)
    if member.l0 is not None:
        require(64 * member.n == 3973 * member.l0 ** 2, "ct:code-summary", "n = 3973 l0^2/64")
        require(64 * member.k == 25 * member.l0 ** 2, "ct:code-summary", "k = 25 l0^2/64")
        require(facts["w"] <= 6 and facts["v"] <= 6, "ct:code-summary", "w, v <= 6")
    return facts
