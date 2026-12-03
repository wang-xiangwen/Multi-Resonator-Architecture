"""Shared trusted core: manuscript rules used by both the compiler and the independent validator.

Only rules stated in the manuscript live here (durations, group partition,
record naming, the right-inverse correction and the duration identity).  The
compiler's routing choices are not here, so the validator cannot inherit them.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import lcm

from . import gf2
from .canon import require


@dataclass(frozen=True)
class Durations:
    """a = delta_ACT, mu = delta_MOVE, z = delta_CZ (mod:native); delta = z + 2 mu."""
    mu: Fraction
    z: Fraction
    a: Fraction

    @staticmethod
    def of(mu, z, a):
        d = Durations(Fraction(mu), Fraction(z), Fraction(a))
        require(d.mu > 0 and d.z > 0 and d.a > 0, "mod:native", "positive primitive durations")
        return d

    @property
    def scale(self):
        return lcm(self.mu.denominator, self.z.denominator, self.a.denominator)

    def i(self, value):
        scaled = Fraction(value) * self.scale
        require(scaled.denominator == 1, "mod:native", "duration not representable on the time grid")
        return int(scaled)

    @property
    def ints(self):
        return self.i(self.mu), self.i(self.z), self.i(self.a)

    @property
    def delta(self):
        return self.z + 2 * self.mu

    @property
    def delta_sw(self):
        return 3 * self.delta + 4 * self.a      # up:swap-duration

    @property
    def tau_cnot(self):
        return self.delta + 2 * self.a          # up:cnot-duration

    def as_json(self):
        return {"mu": self.mu, "z": self.z, "a": self.a, "scale": self.scale}


def record_id(cycle, typ, index):
    return f"{cycle}:{typ}:{index}"


def groups_of(member, g):
    """ct:achievable: original X rows then Z rows in consecutive single-type groups of <= g rows."""
    require(g >= 1, "ct:batches", "group size g >= 1")
    out = []
    for typ, checks in (("X", member.x_checks), ("Z", member.z_checks)):
        for start in range(0, len(checks), g):
            out.append((typ, [(start + r, lab, supp) for r, (lab, supp) in enumerate(checks[start:start + g])]))
    return out


def right_inverse_matrix(member):
    """Binary R with H_s R = I_h as nested lists R[i][u] (ct:a2-proof correction)."""
    rows = gf2.rows_to_ints(member.hs)
    cols = gf2.right_inverse(rows)
    require(cols is not None, "ct:syndrome-character", "H_s has no right inverse")
    R = [[(cols[u] >> i) & 1 for u in range(member.h)] for i in range(member.ell)]
    for u, row in enumerate(member.hs):
        for w in range(member.h):
            require(sum(R[i][w] for i in row) % 2 == int(u == w), "ct:syndrome-character", "H_s R = I_h")
    return R


def correction_masks(member, R, cycle):
    """VV only: Z exponent V_Z = R s_X and X exponent V_X = s_Z R^T; CC carries the identity."""
    masks = {}
    ell, h = member.ell, member.h
    for i in range(ell):
        for j in range(ell):
            z_part = [record_id(cycle, "X", u * ell + j) for u in range(h) if R[i][u]]
            x_part = [record_id(cycle, "Z", i * h + v) for v in range(h) if R[j][v]]
            masks[member.vv(i, j)] = {"x": x_part, "z": z_part}
    for u in range(h):
        for v in range(h):
            masks[member.cc(u, v)] = {"x": [], "z": []}
    return masks


def duration_formula(inst, durations, nus):
    """ct:cycle-cost: T = 3aG + a + sum_k nu_k[(15K+2) delta_sw + tau_CNOT]; exact test T <= Tbar."""
    G = len(nus)
    K, N = inst.K, inst.N
    a = durations.a
    slot = (15 * K + 2) * durations.delta_sw + durations.tau_cnot
    T = 3 * a * G + a + sum(nus) * slot
    lhs = T - a - 5 * a * G     # Tbar - a - 5aG = G * 120 sqrt(6N) delta_sw
    tbar_ok = lhs <= 0 or lhs * lhs <= (G * 120 * durations.delta_sw) ** 2 * 6 * N
    tbar_float = G * (120 * (6 * N) ** 0.5 * float(durations.delta_sw) + 5 * float(a)) + float(a)
    return {"T": T, "slot": slot, "G": G, "nus": nus, "T_le_Tbar_exact": tbar_ok, "Tbar_float": tbar_float}
