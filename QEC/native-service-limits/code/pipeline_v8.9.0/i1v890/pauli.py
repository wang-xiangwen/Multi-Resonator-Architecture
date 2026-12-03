"""Signed sparse Pauli operators and exact conjugation tables for the native gate set.

Tables are derived numerically from the gate matrices at import (no hand-written
sign rules).  Forward conjugation is U P U^dagger; backward (Heisenberg) is
U^dagger P U.
"""
from __future__ import annotations

import itertools

import numpy as np

LABELS = ("I", "X", "Y", "Z")
_M = {"I": np.eye(2, dtype=complex), "X": np.array([[0, 1], [1, 0]], dtype=complex),
      "Y": np.array([[0, -1j], [1j, 0]], dtype=complex), "Z": np.array([[1, 0], [0, -1]], dtype=complex)}


def ry(theta):
    return np.array([[np.cos(theta / 2), -np.sin(theta / 2)], [np.sin(theta / 2), np.cos(theta / 2)]], dtype=complex)


GATES1 = {"H": np.array([[1, 1], [1, -1]], dtype=complex) / np.sqrt(2),
          "Y_PLUS": ry(np.pi / 2), "Y_MINUS": ry(-np.pi / 2)}
CZ = np.diag([1, 1, 1, -1]).astype(complex)


def _identify(matrix, labels_list):
    for labels in labels_list:
        basis = _M[labels[0]] if len(labels) == 1 else np.kron(_M[labels[0]], _M[labels[1]])
        coeff = np.trace(basis.conj().T @ matrix) / basis.shape[0]
        if abs(abs(coeff) - 1) < 1e-12:
            sign = int(round(coeff.real))
            if abs(coeff.imag) > 1e-12 or sign not in (1, -1):
                raise ValueError("non-Hermitian image")
            return sign, labels
    raise ValueError("matrix is not a signed Pauli")


def _tables():
    single = list(itertools.product(LABELS))
    pairs = list(itertools.product(LABELS, LABELS))
    fwd1, bwd1 = {}, {}
    for name, U in GATES1.items():
        fwd1[name] = {p: _identify(U @ _M[p] @ U.conj().T, single) for p in LABELS}
        bwd1[name] = {p: _identify(U.conj().T @ _M[p] @ U, single) for p in LABELS}
    cz = {}
    for a, b in pairs:
        image = CZ @ np.kron(_M[a], _M[b]) @ CZ
        sign, (pa, pb) = _identify(image, pairs)
        cz[(a, b)] = (sign, pa, pb)
    return fwd1, bwd1, cz


FWD1, BWD1, CZ_TABLE = _tables()


class SparsePauli:
    """sign * prod_c P_c with P_c in {X, Y, Z}; identity factors are omitted."""

    __slots__ = ("ops", "sign")

    def __init__(self, ops=None, sign=1):
        self.ops = dict(ops or {})
        self.sign = sign

    def copy(self):
        return SparsePauli(self.ops, self.sign)

    def get(self, c):
        return self.ops.get(c, "I")

    def _set(self, c, p):
        if p == "I":
            self.ops.pop(c, None)
        else:
            self.ops[c] = p

    def gate1(self, c, name, backward=False):
        p = self.ops.get(c)
        if p is None:
            return
        sign, (q,) = (BWD1 if backward else FWD1)[name][p]
        self.sign *= sign
        self._set(c, q)

    def cz(self, a, b):
        pa, pb = self.ops.get(a, "I"), self.ops.get(b, "I")
        if pa == "I" and pb == "I":
            return
        sign, qa, qb = CZ_TABLE[(pa, pb)]
        self.sign *= sign
        self._set(a, qa)
        self._set(b, qb)

    def anticommutes_single(self, c, p):
        mine = self.ops.get(c, "I")
        return mine != "I" and p != "I" and mine != p

    def support(self):
        return set(self.ops)

    def key(self):
        return tuple(sorted(self.ops.items())), self.sign

    def __repr__(self):
        body = "".join(f"{p}{c} " for c, p in sorted(self.ops.items()))
        return f"{'+' if self.sign > 0 else '-'}{body.strip()}"
