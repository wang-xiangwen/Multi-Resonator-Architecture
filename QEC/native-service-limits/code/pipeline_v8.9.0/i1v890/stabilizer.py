"""Aaronson-Gottesman stabilizer tableau (destabilizers rows 0..n-1, stabilizers n..2n-1).

Row (x, z, r) represents (-1)^r prod_j P_j with P = I, X, Z, Y for (x,z) = 00, 10, 01, 11.
Native gate meanings (up:primitives): Y_+ = R_y(pi/2) = H Z (Z first), Y_- = R_y(-pi/2) = Z H,
CZ = H_b CNOT_ab H_b.  Measurements may be forced to a chosen outcome to enumerate branches;
the returned probability is 1/2 for a random outcome and 0 or 1 for a deterministic one.
"""
from __future__ import annotations

import numpy as np


def _g(x1, z1, x2, z2):
    """Exponent of i in the product of single-qubit Paulis (x1,z1)(x2,z2), vectorized."""
    x1 = x1.astype(np.int8)
    z1 = z1.astype(np.int8)
    x2 = x2.astype(np.int8)
    z2 = z2.astype(np.int8)
    both = x1 & z1
    only_x = x1 & (1 - z1)
    only_z = (1 - x1) & z1
    return (both * (z2 - x2) + only_x * z2 * (2 * x2 - 1) + only_z * x2 * (1 - 2 * z2)).astype(np.int64)


def pauli_product(ax, az, ar, bx, bz, br):
    total = (2 * int(ar) + 2 * int(br) + int(_g(bx, bz, ax, az).sum())) % 4
    if total not in (0, 2):
        raise ValueError("non-Hermitian product")
    return ax ^ bx, az ^ bz, total // 2


class Tableau:
    def __init__(self, n):
        self.n = n
        self.x = np.zeros((2 * n, n), dtype=np.uint8)
        self.z = np.zeros((2 * n, n), dtype=np.uint8)
        self.r = np.zeros(2 * n, dtype=np.uint8)
        idx = np.arange(n)
        self.x[idx, idx] = 1
        self.z[n + idx, idx] = 1

    def copy(self):
        t = Tableau.__new__(Tableau)
        t.n, t.x, t.z, t.r = self.n, self.x.copy(), self.z.copy(), self.r.copy()
        return t

    # ---------------------------------------------------------------- gates
    def h(self, q):
        self.r ^= self.x[:, q] & self.z[:, q]
        xq = self.x[:, q].copy()
        self.x[:, q] = self.z[:, q]
        self.z[:, q] = xq

    def s(self, q):
        self.r ^= self.x[:, q] & self.z[:, q]
        self.z[:, q] ^= self.x[:, q]

    def cnot(self, c, t):
        self.r ^= self.x[:, c] & self.z[:, t] & (self.x[:, t] ^ self.z[:, c] ^ 1)
        self.x[:, t] ^= self.x[:, c]
        self.z[:, c] ^= self.z[:, t]

    def cz(self, a, b):
        self.h(b)
        self.cnot(a, b)
        self.h(b)

    def pauli(self, q, p):
        if p == "X":
            self.r ^= self.z[:, q]
        elif p == "Z":
            self.r ^= self.x[:, q]
        elif p == "Y":
            self.r ^= self.x[:, q] ^ self.z[:, q]

    def y_plus(self, q):
        self.pauli(q, "Z")
        self.h(q)

    def y_minus(self, q):
        self.h(q)
        self.pauli(q, "Z")

    # ------------------------------------------------------------ helpers
    def rowsum(self, h, i):
        self.x[h], self.z[h], r = pauli_product(self.x[h], self.z[h], self.r[h], self.x[i], self.z[i], self.r[i])
        self.r[h] = r

    def anticommuting(self, px, pz):
        """Boolean vector over all 2n rows: row anticommutes with Pauli (px, pz)."""
        sx = np.nonzero(px)[0]
        sz = np.nonzero(pz)[0]
        acc = np.zeros(2 * self.n, dtype=np.uint8)
        if len(sz):
            acc ^= np.bitwise_xor.reduce(self.x[:, sz], axis=1)
        if len(sx):
            acc ^= np.bitwise_xor.reduce(self.z[:, sx], axis=1)
        return acc.astype(bool)

    def _deterministic_value(self, px, pz):
        """Sign bit of prod_{i in A} S_i = (-1)^sign Herm(px, pz), A = destabilizers anticommuting with P.

        Vectorized phase of a product of commuting Hermitian Paulis R_j = (-1)^r_j i^(x_j.z_j) X^x_j Z^z_j:
        i-exponent = sum_j x_j.z_j - x.z + 2 sum_{j<l} z_j.x_l + 2 sum_j r_j (mod 4), x = xor_j x_j, z = xor_j z_j.
        """
        n = self.n
        rows = np.nonzero(self.anticommuting(px, pz)[:n])[0] + n
        if len(rows) == 0:
            if np.asarray(px).any() or np.asarray(pz).any():
                raise ValueError("deterministic evaluation did not reproduce the Pauli")
            return 0
        X = self.x[rows]
        Z = self.z[rows]
        x = np.bitwise_xor.reduce(X, axis=0)
        z = np.bitwise_xor.reduce(Z, axis=0)
        if not (np.array_equal(x, px) and np.array_equal(z, pz)):
            raise ValueError("deterministic evaluation did not reproduce the Pauli")
        prefix = np.bitwise_xor.accumulate(Z, axis=0)
        cross = int((prefix[:-1] & X[1:]).sum()) if len(rows) > 1 else 0
        e = (int((X & Z).sum()) - int((x & z).sum()) + 2 * cross + 2 * int(self.r[rows].sum())) % 4
        if e not in (0, 2):
            raise ValueError("non-Hermitian stabilizer product")
        return e // 2

    def _deterministic_value_slow(self, px, pz):
        n = self.n
        rows = np.nonzero(self.anticommuting(px, pz)[:n])[0]
        sx = np.zeros(n, dtype=np.uint8)
        sz = np.zeros(n, dtype=np.uint8)
        sr = 0
        for i in rows:
            sx, sz, sr = pauli_product(sx, sz, sr, self.x[n + i], self.z[n + i], self.r[n + i])
        if not (np.array_equal(sx, px) and np.array_equal(sz, pz)):
            raise ValueError("deterministic evaluation did not reproduce the Pauli")
        return sr

    # -------------------------------------------------------- measurements
    def measure(self, px, pz, sign=0, forced=None):
        """Measure the Hermitian Pauli (-1)^sign X^px Z^pz.  Returns (outcome bit, probability).

        For a random outcome, self.last_flip holds the pre-measurement stabilizer R anticommuting
        with the measured Pauli: the outcome-1 branch is R applied to the outcome-0 branch.
        """
        px = np.asarray(px, dtype=np.uint8)
        pz = np.asarray(pz, dtype=np.uint8)
        n = self.n
        anti = self.anticommuting(px, pz)
        stab_anti = np.nonzero(anti[n:])[0]
        self.last_flip = None
        if len(stab_anti):
            p = n + int(stab_anti[0])
            # signed stabilizer R with R|phi> = |phi>, anticommuting with the measured Pauli
            self.last_flip = (self.x[p].copy(), self.z[p].copy(), int(self.r[p]))
            for i in np.nonzero(anti)[0]:
                i = int(i)
                if i != p and i != p - n:      # row p-n is overwritten below
                    self.rowsum(i, p)
            self.x[p - n] = self.x[p]
            self.z[p - n] = self.z[p]
            self.r[p - n] = self.r[p]
            outcome = 0 if forced is None else int(forced)
            self.x[p] = px
            self.z[p] = pz
            self.r[p] = (outcome + sign) & 1
            self.last_outcome = outcome
            return outcome, 0.5
        outcome = (self._deterministic_value(px, pz) + sign) & 1
        self.last_outcome = outcome
        if forced is not None and int(forced) != outcome:
            return int(forced), 0.0
        return outcome, 1.0

    def expectation(self, px, pz, sign=0):
        px = np.asarray(px, dtype=np.uint8)
        pz = np.asarray(pz, dtype=np.uint8)
        if self.anticommuting(px, pz)[self.n:].any():
            return 0
        return 1 - 2 * ((self._deterministic_value(px, pz) + sign) & 1)

    def single(self, q, p):
        px = np.zeros(self.n, dtype=np.uint8)
        pz = np.zeros(self.n, dtype=np.uint8)
        if p in ("X", "Y"):
            px[q] = 1
        if p in ("Z", "Y"):
            pz[q] = 1
        return px, pz

    def is_unentangled(self, q):
        return any(self.expectation(*self.single(q, p)) != 0 for p in ("X", "Y", "Z"))

    def reset(self, q, basis="Z"):
        """Reset channel to |0> (or |+>).  Raises if q is entangled: the channel output would be mixed."""
        px, pz = self.single(q, "Z")
        random = bool(self.x[self.n:, q].any())
        if random and not self.is_unentangled(q):
            raise ValueError(f"reset of entangled qubit {q}: not a pure-state channel")
        outcome, _ = self.measure(px, pz, forced=0 if random else None)
        if outcome:
            self.pauli(q, "X")
        if basis == "X":
            self.h(q)

    def stabilizer_rows(self):
        n = self.n
        return [(self.x[n + i].copy(), self.z[n + i].copy(), int(self.r[n + i])) for i in range(n)]

    def same_state_as(self, other):
        """Pure-state equality: every stabilizer generator of `other` stabilizes self with its sign."""
        for px, pz, r in other.stabilizer_rows():
            if self.expectation(px, pz, r) != 1:
                return False
        return True
