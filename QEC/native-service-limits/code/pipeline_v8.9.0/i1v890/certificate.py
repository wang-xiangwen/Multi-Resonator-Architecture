"""All-placement cut certificate for one injection (Lemma ct:witness, place:certificate B-C).

Candidates are split edges VV(i,j)-CC(u,v) of G_Q (H_s[u,i] H_s[v,j] = 1) whose
endpoints lie in different parts; the pair X(u,j), Z(i,v) is assigned to the cut
of the VV endpoint.  Every candidate is checked literally from the supports.
The weighted certificate uses the random-order greedy packing: a candidate that
precedes its whole closed conflict neighbourhood is kept, so the expected
packing size is exactly sum_e 1/|N[e]| >= L/432.  A deterministic packing is an
extra finite witness.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from decimal import Decimal, localcontext
from fractions import Fraction

import numpy as np

from .canon import require
from .constants import CLOSED_NEIGHBORHOOD, ETA, LAMBDA, PREC, ROW_MULTIPLICITY, derived, psi

CANDIDATE_FIELDS = ["u", "i", "v", "j", "vv", "cc", "cut", "x_in", "x_out", "z_in", "z_out",
                    "short_member", "short_side", "short_weight", "union", "closed_neighborhood"]


def _supports(member):
    x_supp = {lab: s for lab, s in member.x_checks}
    z_supp = {lab: s for lab, s in member.z_checks}
    return x_supp, z_supp


def spectral_gap_numeric(member):
    """gap(G_Q) = gap(T) = 1 - sigma_2(normalized H_s) (place:certificate); numerical, report only."""
    H = np.zeros((member.h, member.ell))
    for u, row in enumerate(member.hs):
        H[u, list(row)] = 1.0
    dr = H.sum(1)
    dc = H.sum(0)
    normalized = H / np.sqrt(dr)[:, None] / np.sqrt(dc)[None, :]
    s = np.linalg.svd(normalized, compute_uv=False)
    return float(1 - s[1])


def certify(member, inst, part, inj, *, packing_seeds=(20261116, 20261117, 20261118, 20261119)):
    n = member.n
    ell, h = member.ell, member.h
    data_part = part.carrier_part[np.asarray(inj.carriers, dtype=np.int64)]
    x_supp, z_supp = _supports(member)
    t_edges = [(u, i) for u in range(h) for i in member.hs[u]]
    e_gq = len(t_edges) ** 2
    candidates = []
    x_mult, z_mult = Counter(), Counter()
    for (u, i) in t_edges:
        for (v, j) in t_edges:
            vv, cc = member.vv(i, j), member.cc(u, v)
            cut = int(data_part[vv])
            if int(data_part[cc]) == cut:
                continue
            xs, zs = x_supp[(u, j)], z_supp[(i, v)]
            common = set(xs) & set(zs)
            require(common == {vv, cc}, "place:certificate", "common support of X(u,j), Z(i,v) is {VV(i,j), CC(u,v)}",
                    u=u, i=i, v=v, j=j, common=sorted(common))
            x_in = sum(1 for q in xs if data_part[q] == cut)
            z_in = sum(1 for q in zs if data_part[q] == cut)
            weights = {("X", "in"): x_in, ("X", "out"): len(xs) - x_in, ("Z", "in"): z_in, ("Z", "out"): len(zs) - z_in}
            # odd overlap on both sides: exactly one common site on each side
            require(sum(1 for q in common if data_part[q] == cut) == 1, "ct:witness",
                    "restrictions anticommute on both cut sides", u=u, i=i, v=v, j=j)
            require(min(weights.values()) >= 1, "ct:witness", "complete nonempty restrictions", u=u, i=i, v=v, j=j)
            (member_side, weight) = min(weights.items(), key=lambda kv: (kv[1], kv[0]))
            require(weight in (1, 2), "ct:witness", "a complete short restriction of weight one or two",
                    u=u, i=i, v=v, j=j, weights={f"{a}{b}": w for (a, b), w in weights.items()})
            union = tuple(sorted(set(xs) | set(zs)))
            require(len(union) <= 8, "place:certificate", "|U_e| <= 8", size=len(union))
            x_mult[(u, j)] += 1
            z_mult[(i, v)] += 1
            candidates.append([u, i, v, j, vv, cc, cut, weights[("X", "in")], weights[("X", "out")],
                               weights[("Z", "in")], weights[("Z", "out")], member_side[0], member_side[1],
                               weight, union, None])
    L = len(candidates)
    max_row_mult = max(list(x_mult.values()) + list(z_mult.values()) + [0])
    require(max_row_mult <= ROW_MULTIPLICITY, "ct:witness", "each original row occurs in at most nine candidates",
            max=max_row_mult)
    by_cut = defaultdict(list)
    for k, cand in enumerate(candidates):
        by_cut[cand[6]].append(k)
    size_counts = Counter()
    max_nbhd = 0
    for cut, members in by_cut.items():
        at = defaultdict(list)
        for k in members:
            for q in candidates[k][14]:
                at[q].append(k)
        for k in members:
            nb = set()
            for q in candidates[k][14]:
                nb.update(at[q])
            size = len(nb)
            candidates[k][15] = size
            size_counts[size] += 1
            max_nbhd = max(max_nbhd, size)
    require(max_nbhd <= CLOSED_NEIGHBORHOOD, "ct:witness", "closed conflict neighbourhood <= 432", max=max_nbhd)
    expected_packing = sum((Fraction(c, s) for s, c in size_counts.items()), Fraction(0))
    require(expected_packing * CLOSED_NEIGHBORHOOD >= L, "ct:weighted-packing",
            "random-order inclusion: sum 1/|N[e]| >= L/432")

    def greedy(order_for_cut):
        total = 0
        for cut in sorted(by_cut):
            used = set()
            for k in order_for_cut(cut, by_cut[cut]):
                union = candidates[k][14]
                if used.isdisjoint(union):
                    used.update(union)
                    total += 1
        return total

    deterministic = greedy(lambda cut, ks: ks)
    random_packings = []
    for seed in packing_seeds:
        rng = np.random.Generator(np.random.PCG64(seed))
        sizes = greedy(lambda cut, ks, rng=rng: [ks[t] for t in rng.permutation(len(ks))])
        random_packings.append({"seed": seed, "size": sizes})
    require(deterministic * CLOSED_NEIGHBORHOOD >= L, "ct:witness", "deterministic greedy packing >= L/432",
            packing=deterministic, L=L)

    consts = derived()
    with localcontext() as ctx:
        ctx.prec = PREC
        cap = ETA * n
        arg = 9 * cap / L if L else None
        if L:
            psi_lo, psi_hi = psi(arg)
            b_lo = Decimal(L) / CLOSED_NEIGHBORHOOD * psi_lo
            b_hi = Decimal(L) / CLOSED_NEIGHBORHOOD * psi_hi
        else:
            b_lo = b_hi = Decimal(0)
        b0n = (consts["b0"][0] * n, consts["b0"][1] * n)
        d_lo = max(b_lo - part.M, Decimal(0))
        d_hi = max(b_hi - part.M, Decimal(0))
    require(L >= LAMBDA * n, "ct:witness", "L_iota >= (12/21815) n", L=L, bound=LAMBDA * n)
    require(arg is not None and arg <= Fraction(1, 50), "ct:certificate", "9 C_*/L_iota <= 1/50", arg=arg)
    require(b_lo >= b0n[1], "ct:certificate", "B_*(iota) >= b0 n", B_lo=str(b_lo), b0n_hi=str(b0n[1]))

    # R1-compatible spectral fields (numerical, report only)
    mu = spectral_gap_numeric(member)
    dc = np.zeros(ell)
    dr = np.zeros(h)
    for u, row in enumerate(member.hs):
        dr[u] = len(row)
        for i in row:
            dc[i] += 1
    deg = np.concatenate([np.outer(dc, dc).ravel(), np.outer(dr, dr).ravel()])
    vol_g = float(deg.sum())
    vol_p = np.bincount(data_part, weights=deg, minlength=part.parts)
    cut_count = np.zeros(part.parts)
    for cand in candidates:
        cut_count[cand[6]] += 1
        cut_count[data_part[cand[5]]] += 1
    ratios = [cut_count[p] / (mu * vol_p[p] * (vol_g - vol_p[p]) / vol_g) for p in np.nonzero(vol_p)[0]]
    histogram = Counter(c[13] for c in candidates)
    summary = {
        "n": n, "E_GQ": e_gq, "L_iota": L, "L_over_n": Fraction(L, n), "lambda_n": LAMBDA * n,
        "candidates_literally_verified": L, "short_restriction_histogram": dict(sorted(histogram.items())),
        "max_row_multiplicity": max_row_mult, "max_closed_conflict_neighbourhood": max_nbhd,
        "closed_neighbourhood_size_counts": dict(sorted(size_counts.items())),
        "expected_random_packing_exact": expected_packing, "L_over_432": Fraction(L, CLOSED_NEIGHBORHOOD),
        "deterministic_packing": deterministic, "random_packings": random_packings,
        "M": part.M, "Q_size": int(len(part.Q)),
        "B_star": {"lo": format(b_lo, ".20e"), "hi": format(b_hi, ".20e")},
        "b0_n": {"lo": format(b0n[0], ".20e"), "hi": format(b0n[1], ".20e")},
        "D_star": {"lo": format(d_lo, ".20e"), "hi": format(d_hi, ".20e")},
        "D_star_is_zero": d_hi == 0, "parts_occupied": int(len(np.unique(data_part))),
        "spectral_gap_numeric": mu, "min_part_expansion_ratio": float(min(ratios)) if ratios else None,
        "max_part_volume_fraction": float(vol_p.max() / vol_g),
        "injection_sha256": inj.sha256, "partition_sha256": part.sha256,
    }
    return summary, candidates


def r1_compatible(summary):
    """The Round-1 check4 field names and roundings, for field-by-field comparison."""
    from .constants import derived as _derived
    from math import log2
    L, n = summary["L_iota"], summary["n"]

    def h2f(x):
        return 0.0 if x <= 0 or x >= 1 else -x * log2(x) - (1 - x) * log2(1 - x)

    def psif(s):
        return max(0.0, 0.5 * (1 - 2 * h2f(s / 2)))

    g0 = 0.16
    mu_t = g0 / (660 + 238 * g0)
    lam = 12 * mu_t / 5
    eta = lam / (50 * 9)
    b0 = lam * psif(1 / 50) / 432
    b_star = (L / 432) * psif(9 * eta * n / L)
    hist = {str(k): v for k, v in summary["short_restriction_histogram"].items()}
    return {
        "crossing_pairs_L": L, "L_over_n": round(L / n, 4), "fraction_of_GQ_edges": round(L / summary["E_GQ"], 4),
        "certified_lower_bound_lambda_n": round(lam * n, 3), "pairs_literally_verified": L,
        "short_side_weight_histogram": hist, "parts_occupied": summary["parts_occupied"],
        "greedy_packing_total": summary["deterministic_packing"], "L_over_Delta": round(L / 432, 2),
        "B_star_formula": round(b_star, 4), "b0_n": round(b0 * n, 6), "B_star_ge_b0n": bool(b_star >= b0 * n),
        "max_tile_volume_fraction": round(summary["max_part_volume_fraction"], 5),
        "min_tile_expansion_ratio_vs_spectral_bound": round(summary["min_part_expansion_ratio"], 2),
        "actual_gap_bound_mu_1mtheta_E": round(summary["spectral_gap_numeric"]
                                               * (1 - summary["max_part_volume_fraction"]) * summary["E_GQ"], 2),
    }
