"""Manuscript constants (ct:definitions, ct:batches, ct:sufficient-constant, ct:capacity-gate).

Rational constants are exact Fractions.  Transcendental constants use Decimal at
PREC digits and are reported as closed envelopes [lo, hi] whose half-width is
ENVELOPE relative; threshold comparisons use the envelope in the safe direction.
"""
from __future__ import annotations

from decimal import Decimal, localcontext
from fractions import Fraction

PREC = 80
ENVELOPE = Decimal("1e-60")

ETA = Fraction(2, 1636125)            # ct:energy
M0 = 1536                             # ct:definitions
S_F = 4096                            # ct:batches
W_FAMILY = 6                          # ct:code-summary (w)
V_FAMILY = 6                          # ct:code-summary (v)
LAMBDA = Fraction(12, 21815)          # ct:witness L_iota >= lambda n
GAP_T = Fraction(1, 4363)             # seed:spectral
CLOSED_NEIGHBORHOOD = 432             # ct:witness
ROW_MULTIPLICITY = 9                  # ct:witness
PSI_ARGUMENT_AT_CAP = Fraction(1, 50)  # ct:definitions psi_* = psi(1/50)
B0_DENOMINATOR = 785340               # ct:definitions b_0 = psi_*/785340
G0 = Fraction(4, 25)                  # seed:constants
N_CONSTRUCTION = 72 / ETA             # ct:batches  n >= 72/eta  (=58,900,500)
G_MAX = 144 / ETA + 2                 # ct:sufficient-constant


def dec(value):
    value = Fraction(value)
    with localcontext() as ctx:
        ctx.prec = PREC
        return Decimal(value.numerator) / Decimal(value.denominator)


def envelope(value):
    with localcontext() as ctx:
        ctx.prec = PREC
        width = abs(value) * ENVELOPE + Decimal("1e-70")
        return (value - width, value + width)


def h2(x):
    """Binary entropy in bits, Decimal arithmetic at PREC digits."""
    with localcontext() as ctx:
        ctx.prec = PREC
        x = Decimal(x)
        if x <= 0 or x >= 1:
            return Decimal(0)
        ln2 = Decimal(2).ln()
        return -(x * x.ln() + (1 - x) * (1 - x).ln()) / ln2


def psi(s):
    """psi(s) = 1/2 [1 - 2 h2(s/2)]_+ for 0 <= s <= 2, returned as an envelope."""
    with localcontext() as ctx:
        ctx.prec = PREC
        s = dec(s) if not isinstance(s, Decimal) else s
        value = (1 - 2 * h2(s / 2)) / 2
        value = max(value, Decimal(0))
    lo, hi = envelope(value)
    return (max(lo, Decimal(0)), hi)


def derived():
    """Every transcendental constant used in reports, as envelopes."""
    with localcontext() as ctx:
        ctx.prec = PREC
        psi_star = psi(PSI_ARGUMENT_AT_CAP)
        b0 = (psi_star[0] / B0_DENOMINATOR, psi_star[1] / B0_DENOMINATOR)
        c_nec = (Decimal(M0) / b0[1], Decimal(M0) / b0[0])
        tail = ((Decimal(2 * M0) / b0[1]) ** 2, (Decimal(2 * M0) / b0[0]) ** 2)
        root = (Decimal(864) / 5).sqrt()
        k_cyc_mid = dec(G_MAX) * (480 * root + 5) + 1
        k_cyc = envelope(k_cyc_mid)
        c_suff = (dec(ETA) / (12 * S_F * k_cyc[1]), dec(ETA) / (12 * S_F * k_cyc[0]))
    return {
        "psi_star": psi_star, "b0": b0, "C_nec": c_nec, "capacity_tail_n": tail,
        "K_cyc": k_cyc, "c_suff": c_suff,
    }


def report():
    values = derived()
    out = {
        "eta": ETA, "m0": M0, "S_F": S_F, "w_family": W_FAMILY, "v_family": V_FAMILY,
        "lambda": LAMBDA, "gap_T": GAP_T, "closed_neighborhood_bound": CLOSED_NEIGHBORHOOD,
        "row_multiplicity_bound": ROW_MULTIPLICITY, "n_construction": N_CONSTRUCTION,
        "G_max": G_MAX, "decimal_precision_digits": PREC, "envelope_relative": str(ENVELOPE),
    }
    for key, (lo, hi) in values.items():
        out[key] = {"lo": format(lo, ".30e"), "hi": format(hi, ".30e")}
    return out
