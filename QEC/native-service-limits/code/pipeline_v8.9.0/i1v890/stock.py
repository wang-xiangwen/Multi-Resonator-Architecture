"""Exact ideal cut entanglement and noisy brackets for a fixed pure CSS input."""
from collections import defaultdict
from fractions import Fraction

from . import gf2
from .canon import require

RULE = "ct:pure-css-cut-stock"


def _indices(bits):
    while bits:
        low = bits & -bits
        yield low.bit_length() - 1
        bits ^= low


def pure_cut_stock(member, carrier_part, data_carriers):
    """Entropy of the uniform pure superposition over row(H_X), cut by cut.

    For a cut A, the entropy is rank(H_X restricted to A) minus the
    dimension of the subspace entirely supported in A. Only systematic
    generators with a pivot in A can enter that subspace. Lift the
    systematic seed rows to obtain those generators without row-reducing
    the large self-HGP matrix.
    """
    h = member.h
    seed = gf2.rows_to_ints(member.hs)
    seed_pivots = gf2.reduce_rows([(row << h) | (1 << j) for j, row in enumerate(seed)])
    require(len(seed_pivots) == h and all(pivot >= h for pivot, _ in seed_pivots),
            RULE, "H_s must have independent original rows")
    combination_mask = (1 << h) - 1
    systematic = {pivot - h: (tuple(_indices(bits >> h)), tuple(_indices(bits & combination_mask)))
                  for pivot, bits in seed_pivots}

    col_checks = [[] for _ in range(member.ell)]
    for row, cols in enumerate(member.hs):
        for j in cols:
            col_checks[j].append(row)
    x_columns = [0] * member.n
    for i, (_, coords) in enumerate(member.x_checks):
        row_bit = 1 << i
        for d in coords:
            x_columns[d] |= row_bit

    def pivot_generator(d):
        i, j = divmod(d, member.ell)
        seed_data, combination = systematic[i]
        vv = (member.vv(k, j) for k in seed_data)
        cc = (member.cc(u, v) for u in combination for v in col_checks[j])
        return sum(1 << coord for coord in vv) + sum(1 << coord for coord in cc)

    cut_data = defaultdict(list)
    for d, c in enumerate(data_carriers):
        cut_data[int(carrier_part[c])].append(d)
    cut_stocks = []
    for cut, coords in sorted(cut_data.items()):
        cap = min(len(coords), member.n - len(coords))
        if not cap:
            continue
        outside = ~sum(1 << d for d in coords)
        pivots = [d for d in coords if d // member.ell in systematic]
        local_dimension = len(pivots) - gf2.rank(pivot_generator(d) & outside for d in pivots)
        entropy = gf2.rank(x_columns[d] for d in coords) - local_dimension
        require(0 <= entropy <= cap, RULE, "invalid entropy for a pure encoded cut", cut=cut)
        cut_stocks.append({"cut": cut, "data": len(coords), "entropy": entropy, "upper": cap})
    return cut_stocks


def binary_entropy_upper(q):
    """Bound h2(p) for every 0 <= p <= q using only rational operations."""
    if q <= 0:
        return Fraction(0)
    if q >= Fraction(1, 4):
        return Fraction(1)
    k = q.denominator.bit_length() - q.numerator.bit_length()
    if q * (1 << k) > 1:
        k -= 1
    return min(1, Fraction(k + 2, 1 << k))


def corrected_stock_interval(ideal, dimension_ceiling, nontrivial_cuts, any_jump_upper, witness_floor):
    """No-jump ensemble bound on record-averaged E_sq at the corrected boundary.

    The hidden jump flag is used only in the proof. Convexity yields the
    upper bound. E_sq(A:B) >= -S(A|B) by strong subadditivity and weak
    monotonicity on each extension. Adding the flag changes the averaged
    conditional entropy by at most its binary entropy. The chosen side is
    the smaller DATA cut because the final pulse resets all AUX.
    """
    p = any_jump_upper
    lower = (1 - p) * ideal - p * dimension_ceiling - nontrivial_cuts * binary_entropy_upper(p)
    upper = (1 - p) * ideal + p * dimension_ceiling
    require(witness_floor <= upper, RULE, "independent entanglement bounds do not overlap")
    return [max(0, witness_floor, lower), upper]

