"""Arithmetic for the paper's energy-cap and maintenance-window inequalities.

The report evaluates conditions from the analytical theorems. It carries no
noise trajectories and does not compute the record-conditioned potential E(t).
"""
from fractions import Fraction
from math import isqrt

from . import constants
from .canon import require


def _sqrt_bounds(value):
    scale = 10 ** constants.PREC
    scaled = value * scale**2
    lower = isqrt(scaled)
    upper = lower if lower**2 == scaled else lower + 1
    return Fraction(lower, scale), Fraction(upper, scale)


def _interval(lower, upper):
    return {"lower": lower, "upper": upper}


def _horizon(gap_lo, gap_hi, numerator_lo, numerator_hi):
    gap = _interval(gap_lo, gap_hi)
    if gap_hi <= 0:
        return {"status": "NONPOSITIVE_GAP", "gap": gap, "horizon_upper_bound": None}
    if gap_lo <= 0:
        return {"status": "GAP_SIGN_UNRESOLVED", "gap": gap, "horizon_upper_bound": None}
    return {
        "status": "CONDITIONAL_FINITE_HORIZON",
        "gap": gap,
        "horizon_upper_bound": numerator_hi / gap_lo,
        "horizon_bound_value": _interval(numerator_lo / gap_hi, numerator_hi / gap_lo),
    }


def assess(l0, mu, z, act, gamma_data, gamma_aux, *, initial="encoded", certificate=None):
    """Use the good-seed family dimensions, the specified rates and a verified-paper certificate if supplied."""
    require(type(l0) is int and l0 > 0 and l0 % 8 == 0, "seed:family",
            "l0 must be a positive multiple of 8", l0=l0)
    require(initial in ("encoded", "arbitrary"), "ct:stock", "unknown initial-state contract", initial=initial)
    mu, z, act, gamma_data, gamma_aux = map(Fraction, (mu, z, act, gamma_data, gamma_aux))
    require(min(mu, z, act, gamma_data, gamma_aux) > 0, "ct:generator",
            "all operation durations and both noise rates must be positive")

    units = l0 // 8
    ell, h = 47 * units, 42 * units
    n = ell**2 + h**2
    m_x = m_z = ell * h
    m = m_x + m_z
    k = (ell - h)**2
    K = 1 + isqrt(n - 1)
    N = 6 * (K**2 + 2 * K)
    cap = constants.ETA * n
    delta = z + 2 * mu
    stock = n if initial == "encoded" else N

    g = int(cap // 72)
    construction = {"group_size": g, "cap": cap, "cycle_end_budget": cap / 4}
    if g == 0:
        construction["status"] = "OUTSIDE_SIZE_DOMAIN"
    else:
        G = (m_x + g - 1) // g + (m_z + g - 1) // g
        length_lo, length_hi = _sqrt_bounds(6 * N)
        T_lo, T_hi = (G * (120 * length * (3 * delta + 4 * act) + 5 * act) + act
                      for length in (length_lo, length_hi))
        rate_factor = 3 * (gamma_data + gamma_aux) * constants.S_F * m
        r_lo, r_hi = rate_factor * T_lo, rate_factor * T_hi
        if initial != "encoded":
            outcome = "REQUIRES_ENCODED_INPUT"
        elif r_hi <= cap / 4:
            outcome = "SUFFICIENT_ENERGY_BOUND_MET"
        elif r_lo > cap / 4:
            outcome = "SUFFICIENT_ENERGY_BOUND_NOT_MET"
        else:
            outcome = "SUFFICIENT_ENERGY_BOUND_UNRESOLVED"
        construction.update(status=outcome, groups=G, Tbar=_interval(T_lo, T_hi),
                            r_cyc=_interval(r_lo, r_hi), ideal_disturbance=36 * g)

    derived = constants.derived()
    b0_lo, b0_hi = map(Fraction, derived["b0"])
    tail_lo, tail_hi = map(Fraction, derived["capacity_tail_n"])
    root_lo, root_hi = _sqrt_bounds(n)
    if n >= tail_hi:
        capacity_lo, capacity_hi = constants.M0 * root_lo, constants.M0 * root_hi
        uniform = _horizon(
            gamma_data * b0_lo * n - capacity_hi / delta,
            gamma_data * b0_hi * n - capacity_lo / delta,
            stock + 2 * capacity_lo, stock + 2 * capacity_hi,
        )
    else:
        uniform = {
            "status": "OUTSIDE_CAPACITY_TAIL" if n < tail_lo else "CAPACITY_TAIL_UNRESOLVED",
            "horizon_upper_bound": None,
        }
    uniform["capacity_tail_n"] = _interval(tail_lo, tail_hi)

    report = {
        "schema": "i1-v8.9.0-service-bounds-v1",
        "scope": "Conditional on the good-seed family and the paper's model and input hypotheses.",
        "theorem_labels": ["ct:achievable", "ct:renewal", "ct:scale"],
        "arithmetic": "Rational operation and square-root bounds; entropy constants use the package's numerical envelopes.",
        "dimensions": {"l0": l0, "seed_columns": ell, "seed_rows": h, "data_qubits": n,
                       "logical_qubits": k, "x_checks": m_x, "z_checks": m_z,
                       "grid_side": K, "physical_carriers": N},
        "parameters": {"mu": mu, "z": z, "act": act, "delta": delta,
                       "gamma_data": gamma_data, "gamma_aux": gamma_aux, "initial": initial},
        "initial_stock_upper_bound": stock,
        "energy_cap": cap,
        "construction": construction,
        "uniform_converse": uniform,
    }

    if certificate is not None:
        L = certificate.get("L_iota")
        M = certificate.get("M")
        require(certificate.get("n") == n, "ct:certificate", "certificate has a different n",
                expected=n, found=certificate.get("n"))
        require(type(L) is int and L >= constants.LAMBDA * n, "ct:certificate",
                "certificate needs a valid L_iota", L=L)
        require(type(M) is int and M >= 0 and M**2 <= constants.M0**2 * n, "ct:certificate",
                "certificate needs a valid partition capacity M", M=M)
        psi_lo, psi_hi = map(Fraction, constants.psi(9 * cap / L))
        packing_lower = Fraction(L, constants.CLOSED_NEIGHBORHOOD)
        B_lo, B_hi = packing_lower * psi_lo, packing_lower * psi_hi
        D_lo, D_hi = max(0, B_lo - M), max(0, B_hi - M)
        report["placement_converse"] = {
            "certificate_scope": "Uses the supplied certificate summary; run certify or placements to check its injection.",
            "injection_sha256": certificate.get("injection_sha256"),
            "L_iota": L, "M": M, "B_star": _interval(B_lo, B_hi), "D_star": _interval(D_lo, D_hi),
            **_horizon(2 * gamma_data * D_lo - M / delta, 2 * gamma_data * D_hi - M / delta,
                       stock + 2 * M, stock + 2 * M),
        }
    return report
