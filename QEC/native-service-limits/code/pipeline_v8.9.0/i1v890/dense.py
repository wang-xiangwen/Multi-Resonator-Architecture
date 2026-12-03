"""Exact small-window density-matrix integration of the stipulated continuous process (D1).

Between events the generator is L_DA (ct:generator) plus -i[K_INT, .] on every
running INT (ct:int-generator), K_INT = (pi/z)|11><11|.  Pieces on disjoint
carriers commute, so each running INT pair evolves under its exact 16x16
superoperator exponential and every other carrier under its exact Pauli
channel p(u) = (1 - e^{-4 gamma u})/4.  ACT completions apply the ideal
instrument; readouts split genuine record branches (unnormalized); record-
controlled Paulis act per branch.  Fixed jumps are inserted as exact unitaries.
"""
from __future__ import annotations

from collections import defaultdict

import numpy as np
from scipy.linalg import expm

from .pauli import GATES1

PAULI = {"I": np.eye(2, dtype=complex), "X": np.array([[0, 1], [1, 0]], dtype=complex),
         "Y": np.array([[0, -1j], [1j, 0]], dtype=complex), "Z": np.diag([1, -1]).astype(complex)}
P0 = np.diag([1, 0]).astype(complex)
P1 = np.diag([0, 1]).astype(complex)


def _sup1(kraus):
    return sum(np.kron(K, K.conj()) for K in kraus)


def depolarizing_sup(gamma, u):
    p = (1 - np.exp(-4 * gamma * u)) / 4
    return (1 - 3 * p) * np.eye(4, dtype=complex) + p * sum(np.kron(P, P.conj()) for P in
                                                            (PAULI["X"], PAULI["Y"], PAULI["Z"]))


def int_sup(gx, gy, z, u):
    """exp(u (-i[K,.] + L_x + L_y)) on (x, y), row-major vec: vec(A rho B) = (A kron B^T) vec(rho)."""
    K = np.diag([0, 0, 0, np.pi / z]).astype(complex)
    I4 = np.eye(4, dtype=complex)
    L = -1j * (np.kron(K, I4) - np.kron(I4, K.T))
    for gamma, which in ((gx, 0), (gy, 1)):
        for P in ("X", "Y", "Z"):
            op = np.kron(PAULI[P], PAULI["I"]) if which == 0 else np.kron(PAULI["I"], PAULI[P])
            L += gamma * (np.kron(op, op.conj()) - np.eye(16))
    return expm(L * u)


class DenseState:
    """Branches: record tuple -> unnormalized rho over `qubits` (list of carrier labels)."""

    def __init__(self, qubits, rho):
        self.qubits = list(qubits)
        self.index = {c: k for k, c in enumerate(self.qubits)}
        self.q = len(self.qubits)
        self.branches = {(): rho.astype(complex)}

    # ---------------------------------------------------------- tensor ops
    def _apply_sup(self, rho, sup, sites):
        q = self.q
        k = len(sites)
        t = rho.reshape((2,) * (2 * q))
        axes = list(sites) + [q + s for s in sites]
        t = np.moveaxis(t, axes, list(range(2 * k)))
        shape = t.shape
        t = t.reshape(4 ** k, -1)
        # sup is in (rows..., cols...) row-major ordering of the k-qubit operator
        t = sup_perm(sup, k) @ t
        t = t.reshape(shape)
        t = np.moveaxis(t, list(range(2 * k)), axes)
        return t.reshape(2 ** q, 2 ** q)

    def apply_sup(self, sup, carriers):
        sites = [self.index[c] for c in carriers]
        for key in self.branches:
            self.branches[key] = self._apply_sup(self.branches[key], sup, sites)

    def unitary(self, U, carriers):
        self.apply_sup(np.kron(U, U.conj()), carriers)

    def reset(self, c, basis="Z"):
        sup = _sup1([np.array([[1, 0], [0, 0]], dtype=complex), np.array([[0, 1], [0, 0]], dtype=complex)])
        self.apply_sup(sup, [c])
        if basis == "X":
            H = GATES1["H"]
            self.unitary(H, [c])

    def measure(self, c, basis, record):
        H = GATES1["H"]
        new = {}
        for key, rho in self.branches.items():
            for bit, proj in ((0, P0), (1, P1)):
                Pm = H @ proj @ H if basis == "X" else proj
                sup = np.kron(Pm, Pm.conj())
                out = self._apply_sup(rho, sup, [self.index[c]])
                new[key + ((record, bit),)] = out
        self.branches = new

    def controlled_pauli(self, c, xmask, zmask):
        for key in list(self.branches):
            rec = dict(key)
            xb = sum(rec[r] for r in xmask) & 1
            zb = sum(rec[r] for r in zmask) & 1
            U = np.eye(2, dtype=complex)
            if xb:
                U = PAULI["X"] @ U
            if zb:
                U = PAULI["Z"] @ U
            if xb or zb:
                self.branches[key] = self._apply_sup(self.branches[key], np.kron(U, U.conj()), [self.index[c]])

    # ---------------------------------------------------------- readouts
    def expectation(self, pauli_ops, branch=None):
        """Sum over branches (unnormalized) of Tr(O rho_b); pauli_ops: {carrier: 'X'|'Y'|'Z'}."""
        O = np.array([[1]], dtype=complex)
        for c in self.qubits:
            O = np.kron(O, PAULI[pauli_ops.get(c, "I")])
        items = self.branches.items() if branch is None else [(branch, self.branches[branch])]
        return float(sum(np.trace(O @ rho).real for _, rho in items))

    def probabilities(self):
        return {key: float(np.trace(rho).real) for key, rho in self.branches.items()}


def sup_perm(sup, k):
    """Reorder a k-qubit superoperator from kron(A, B^T) ordering to the tensor-axis ordering.

    kron(A, B^T) acts on vec(rho) with index (row_bits, col_bits) where row_bits are the k qubits'
    row indices in order; after moveaxis the tensor axes are (r_1..r_k, c_1..c_k): the same order.
    """
    return sup


class DenseRun:
    """Integrate a native op list over [0, horizon] with sample callbacks."""

    def __init__(self, qubits, rho0, rates, z, records_masks=None):
        self.state = DenseState(qubits, rho0)
        self.rates = rates
        self.z = z
        self.masks = records_masks or {}

    def run(self, ops, horizon, samples, jumps=()):
        """samples: list of (time, side) with side 'L' (before completions) or 'R' (after).

        jumps: fixed unitary Paulis (time, carrier, pauli) inserted exactly.  Returns sample dict.
        """
        events = set([0, horizon])
        for op in ops:
            events.add(op[0])
            events.add(op[0] + op[1])
        for t, _ in samples:
            events.add(t)
        for t, _, _ in jumps:
            events.add(t)
        times = sorted(e for e in events if 0 <= e <= horizon)
        completions = defaultdict(list)
        for op in ops:
            completions[op[0] + op[1]].append(op)
        jumps_at = defaultdict(list)
        for t, c, p in jumps:
            jumps_at[t].append((c, p))
        results = {}
        wanted = defaultdict(list)
        for t, side in samples:
            wanted[t].append(side)
        current = 0
        for t in times:
            if t > current:
                self._evolve(ops, current, t)
                current = t
            for c, p in jumps_at.get(t, []):
                self.state.unitary(PAULI[p], [c])
            if "L" in wanted.get(t, []):
                results[(t, "L")] = self._snapshot()
            for op in completions.get(t, []):
                self._complete(op)
            if "R" in wanted.get(t, []):
                results[(t, "R")] = self._snapshot()
        return results

    def _snapshot(self):
        return {key: rho.copy() for key, rho in self.state.branches.items()}

    def _evolve(self, ops, t1, t2):
        running = [op for op in ops if op[2] == "INT" and op[0] <= t1 and op[0] + op[1] >= t2]
        u = t2 - t1
        in_pair = set()
        for op in running:
            x, y = op[3]
            self.state.apply_sup(int_sup(self.rates[x], self.rates[y], self.z, u), [x, y])
            in_pair.update((x, y))
        for c in self.state.qubits:
            if c not in in_pair and self.rates.get(c, 0) > 0:
                self.state.apply_sup(depolarizing_sup(self.rates[c], u), [c])

    def _complete(self, op):
        kind, operands, deco = op[2], op[3], op[5]
        if kind != "ACT":
            return                      # IN/OUT are identity; INT acts continuously via K_INT
        c = operands[0]
        if deco in GATES1:
            self.state.unitary(GATES1[deco], [c])
        elif deco == "PREP_X":
            self.state.reset(c, "X")
        elif deco in ("PREP_Z", "RESET_Z"):
            self.state.reset(c, "Z")
        elif deco in ("MX", "MZ"):
            self.state.measure(c, "X" if deco == "MX" else "Z", op[7])
        elif deco == "PAULI":
            m = self.masks.get((c, op[8])) or self.masks[c]
            self.state.controlled_pauli(c, m.get("x", []), m.get("z", []))
        else:
            raise ValueError(deco)


def expectation_of(branches, qubits, pauli_ops):
    O = np.array([[1]], dtype=complex)
    for c in qubits:
        O = np.kron(O, PAULI[pauli_ops.get(c, "I")])
    total = 0.0
    per = {}
    for key, rho in branches.items():
        v = float(np.trace(O @ rho).real)
        per[key] = (float(np.trace(rho).real), v)
        total += v
    return total, per
