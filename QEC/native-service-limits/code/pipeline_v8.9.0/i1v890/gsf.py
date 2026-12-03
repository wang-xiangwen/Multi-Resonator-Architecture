"""Generalized stabilizer trajectories: a superposition of Pauli frames over the shared reference (D1, phase 5b).

Exact mode of the Pauli-jump unravelling of L_DA (ct:generator) together with the running-INT Hamiltonian
K_INT = (pi/z)|11><11| (ct:int-generator); native gate meanings as in up:primitives.

A trajectory state is |psi> = sum_k a_k P_k |phi>, with P_k = X^{x_k} Z^{z_k} in XZ form (all phases live in
the amplitudes) and |phi> the shared reference tableau state.  Clifford gates conjugate the frames exactly
(tables derived from the gate matrices).  Terms whose frames lie in the same coset of the stabilizer group
of |phi> are proportional; they are merged exactly using the coset syndrome (anticommutation with the
stabilizer generators) and one expectation value for the relative phase.  After merging, distinct terms are
orthogonal, so norms and branch probabilities are sums of |a_k|^2.

Exact operations:
  * a running INT with Pauli jumps on its operands at interior times: the whole INT is the unitary
    V = U(pi - th_m) P_m ... P_1 U(th_1), U(th) = diag(1,1,1,e^{-i th}); since the reference applies CZ = U(pi)
    at completion, the frames receive W = CZ^dagger V expanded in the Pauli basis, then CZ conjugation;
  * readouts and resets sample the genuine outcome from the actual branch norms (reset = unrecorded
    Z measurement followed by X on outcome 1, an unbiased unravelling of the reset channel);
  * record-controlled corrections use this trajectory's own raw records.
Amplitudes below DROP in modulus squared are discarded as numerical zeros after exact cancellation.
"""
from __future__ import annotations

import itertools

import numpy as np

from .pauli import GATES1, _M

DROP = 1e-26
_X = np.array([[0, 1], [1, 0]], dtype=complex)
_Z = np.diag([1, -1]).astype(complex)
_XZ1 = {(0, 0): np.eye(2, dtype=complex), (1, 0): _X, (0, 1): _Z, (1, 1): _X @ _Z}


def _xz_basis(k):
    out = []
    for bits in itertools.product((0, 1), repeat=2 * k):
        mat = np.array([[1]], dtype=complex)
        for q in range(k):
            mat = np.kron(mat, _XZ1[(bits[2 * q], bits[2 * q + 1])])
        out.append((bits, mat))
    return out


_BASIS1 = _xz_basis(1)
_BASIS2 = _xz_basis(2)


def decompose(matrix):
    """matrix = sum coef * X^x Z^z (1 or 2 qubits); returns [(coef, bits)] with bits = (x0,z0[,x1,z1])."""
    basis = _BASIS1 if matrix.shape[0] == 2 else _BASIS2
    dim = matrix.shape[0]
    out = []
    for bits, B in basis:
        c = np.trace(B.conj().T @ matrix) / dim
        if abs(c) > 1e-15:
            out.append((complex(c), bits))
    return out


def _conj_table(U, k):
    table = {}
    for bits, B in (_BASIS1 if k == 1 else _BASIS2):
        image = U @ B @ U.conj().T
        terms = decompose(image)
        if len(terms) != 1 or abs(abs(terms[0][0]) - 1) > 1e-12:
            raise ValueError("gate does not map an XZ Pauli to an XZ Pauli")
        table[bits] = terms[0]
    return table


_CONJ1 = {name: _conj_table(U, 1) for name, U in GATES1.items()}
_CONJ_CZ = _conj_table(np.diag([1, 1, 1, -1]).astype(complex), 2)
# vectorized lookups: index 2x+z (single) and 8xa+4za+2xb+zb (CZ)
_LUT1 = {name: (np.array([t[(x, z)][0] for x in (0, 1) for z in (0, 1)]),
                np.array([t[(x, z)][1][0] for x in (0, 1) for z in (0, 1)], dtype=np.uint8),
                np.array([t[(x, z)][1][1] for x in (0, 1) for z in (0, 1)], dtype=np.uint8))
         for name, t in _CONJ1.items()}
_LUT_CZ = (np.array([_CONJ_CZ[b][0] for b in itertools.product((0, 1), repeat=4)]),
           np.array([_CONJ_CZ[b][1] for b in itertools.product((0, 1), repeat=4)], dtype=np.uint8))
PAULI_XZ = {"X": (1, 0, 1.0 + 0j), "Z": (0, 1, 1.0 + 0j), "Y": (1, 1, 1j)}      # Y = i X Z


def int_unitary(theta_segments, jumps):
    """U(th_m') P_m ... P_1 U(th_1) on (x, y) as 4x4; jumps = [(theta_at_jump, 'x'|'y', P)]."""
    V = np.eye(4, dtype=complex)
    done = 0.0
    for theta, which, p in jumps:
        V = np.diag([1, 1, 1, np.exp(-1j * (theta - done))]) @ V
        P = _M[p]
        V = (np.kron(P, np.eye(2)) if which == "x" else np.kron(np.eye(2), P)) @ V
        done = theta
    return V, done


class GState:
    """One trajectory: amps (T,), fx, fz (T, nq) uint8."""

    __slots__ = ("amps", "fx", "fz", "int_jumps")

    def __init__(self, fx, fz):
        self.amps = np.ones(1, dtype=complex)
        self.fx = np.asarray(fx, dtype=np.uint8)[None, :].copy()
        self.fz = np.asarray(fz, dtype=np.uint8)[None, :].copy()
        self.int_jumps = {}

    def copy(self):
        g = GState.__new__(GState)
        g.amps, g.fx, g.fz = self.amps.copy(), self.fx.copy(), self.fz.copy()
        g.int_jumps = {k: list(v) for k, v in self.int_jumps.items()}
        return g

    # ------------------------------------------------------------- products
    def left_single(self, q, x, z, phase=1.0):
        """Every term P -> (phase X_q^x Z_q^z) P."""
        sign = np.where((z & self.fx[:, q]).astype(bool), -1.0, 1.0)
        self.amps = self.amps * phase * sign
        self.fx[:, q] ^= x
        self.fz[:, q] ^= z

    def right_single(self, q, x, z, phase=1.0):
        """Every term P -> P (phase X_q^x Z_q^z)."""
        sign = np.where((self.fz[:, q] & x).astype(bool), -1.0, 1.0)
        self.amps = self.amps * phase * sign
        self.fx[:, q] ^= x
        self.fz[:, q] ^= z

    def right_full(self, mask, rx, rz, phase):
        """Selected terms P -> P (phase X^rx Z^rz)."""
        idx = np.nonzero(mask)[0]
        if not len(idx):
            return
        par = (self.fz[idx].astype(np.int64) @ rx.astype(np.int64)) & 1
        self.amps[idx] = self.amps[idx] * phase * np.where(par == 1, -1.0, 1.0)
        self.fx[idx] ^= rx[None, :]
        self.fz[idx] ^= rz[None, :]

    def conj1(self, q, name):
        ph, nx, nz = _LUT1[name]
        idx = 2 * self.fx[:, q] + self.fz[:, q]
        self.amps = self.amps * ph[idx]
        self.fx[:, q] = nx[idx]
        self.fz[:, q] = nz[idx]

    def conj_cz(self, a, b):
        ph, nb = _LUT_CZ
        idx = 8 * self.fx[:, a] + 4 * self.fz[:, a] + 2 * self.fx[:, b] + self.fz[:, b]
        self.amps = self.amps * ph[idx]
        bits = nb[idx]
        self.fx[:, a], self.fz[:, a], self.fx[:, b], self.fz[:, b] = bits[:, 0], bits[:, 1], bits[:, 2], bits[:, 3]

    def expand2(self, a, b, coefs):
        """|psi> -> (sum_Q w_Q Q) |psi> with Q on (a, b) in XZ form: coefs = [(w, (xa, za, xb, zb))]."""
        amps, fx, fz = [], [], []
        for w, (xa, za, xb, zb) in coefs:
            g = GState.__new__(GState)
            g.amps, g.fx, g.fz = self.amps * w, self.fx.copy(), self.fz.copy()
            g.left_single(a, xa, za)
            g.left_single(b, xb, zb)
            amps.append(g.amps)
            fx.append(g.fx)
            fz.append(g.fz)
        self.amps = np.concatenate(amps)
        self.fx = np.concatenate(fx)
        self.fz = np.concatenate(fz)

    def keep(self, mask):
        self.amps, self.fx, self.fz = self.amps[mask], self.fx[mask], self.fz[mask]

    def norm2(self):
        return float(np.sum(np.abs(self.amps) ** 2))


# ---------------------------------------------------------------- reference queries
def stabilizer_matrices(tab):
    """Transposed stabilizer generator bits as float32 (exact for counts below 2^24), for BLAS products."""
    n = tab.n
    return tab.x[n:].T.astype(np.float32), tab.z[n:].T.astype(np.float32)


def stabilizer_syndromes(tab, fx, fz, stab=None):
    """(T, n) anticommutation bits of each frame with each stabilizer generator, packed into byte keys."""
    sxT, szT = stab if stab is not None else stabilizer_matrices(tab)
    counts = fx.astype(np.float32) @ szT + fz.astype(np.float32) @ sxT
    syn = (counts.astype(np.int64) & 1).astype(np.uint8)
    return [bytes(row) for row in np.packbits(syn, axis=1)]


def expect_xz(tab, x, z, cache=None):
    """<phi| X^x Z^z |phi> = (-i)^{|x and z|} <phi|Herm(x,z)|phi>."""
    key = None
    if cache is not None:
        key = (x.tobytes(), z.tobytes())
        if key in cache:
            return cache[key]
    v = tab.expectation(x, z)
    if v != 0:
        v = v * (-1j) ** (int((x & z).sum()) % 4)
    if cache is not None:
        cache[key] = v
    return v


def dagger_times(x1, z1, x2, z2):
    """(X^x1 Z^z1)^dagger (X^x2 Z^z2) = phase X^(x1^x2) Z^(z1^z2)."""
    e = int((x1 & z1).sum()) + int((z1 & x2).sum())
    return (-1.0) ** (e % 2), x1 ^ x2, z1 ^ z2


def merge(g, tab):
    """Exact merge of proportional terms (same stabilizer coset); drops numerical zeros."""
    if len(g.amps) == 1:
        return
    keys = stabilizer_syndromes(tab, g.fx, g.fz)
    first = {}
    keep = np.ones(len(g.amps), dtype=bool)
    for k, key in enumerate(keys):
        r = first.get(key)
        if r is None:
            first[key] = k
            continue
        ph, x, z = dagger_times(g.fx[r], g.fz[r], g.fx[k], g.fz[k])
        c = ph * expect_xz(tab, x, z)          # P_k|phi> = c P_r|phi>
        if abs(abs(c) - 1) > 1e-9:
            raise ValueError("terms with equal syndrome are not proportional")
        g.amps[r] += g.amps[k] * c
        keep[k] = False
    keep &= np.abs(g.amps) ** 2 > DROP
    g.keep(keep)


def expectation(g, tab, obs_x, obs_z, obs_phase=1.0, cache=None, keys=None, s_obs=None, ref_value=None,
                stab=None):
    """<psi| O |psi> for O = obs_phase X^obs_x Z^obs_z; g must be merged against tab.

    If O commutes with every stabilizer generator (zero syndrome), distinct terms cannot pair, so
    <psi|O|psi> = sum_k |a_k|^2 (-1)^{omega(P_k, O)} <phi|O|phi>; ref_value supplies <phi|O|phi> for the
    Hermitian O when available.
    """
    if keys is None:
        keys = stabilizer_syndromes(tab, g.fx, g.fz, stab)
    if s_obs is None:
        s_obs = stabilizer_syndromes(tab, obs_x[None, :], obs_z[None, :], stab)[0]
    if not any(s_obs):
        if ref_value is None:
            ref_value = expect_xz(tab, obs_x, obs_z, cache) * obs_phase
        if ref_value == 0:
            return 0j
        omega = ((g.fx.astype(np.int64) @ obs_z.astype(np.int64)) + (g.fz.astype(np.int64) @ obs_x.astype(np.int64))) & 1
        return complex(np.sum(np.abs(g.amps) ** 2 * np.where(omega == 1, -1.0, 1.0)) * ref_value)
    s_obs_bits = np.unpackbits(np.frombuffer(s_obs, dtype=np.uint8))
    index = {key: k for k, key in enumerate(keys)}
    total = 0j
    for l, key_l in enumerate(keys):
        target = bytes(np.packbits(np.unpackbits(np.frombuffer(key_l, dtype=np.uint8)) ^ s_obs_bits))
        k = index.get(target)
        if k is None:
            continue
        # <phi| P_k^dag O P_l |phi>
        ph1, x1, z1 = dagger_times(g.fx[k], g.fz[k], obs_x, obs_z)       # P_k^dag X^ox Z^oz (phase)
        # (X^x1 Z^z1) (X^xl Z^zl) = (-1)^{z1.xl} X^(x1^xl) Z^(z1^zl)
        e = int((z1 & g.fx[l]).sum())
        val = expect_xz(tab, x1 ^ g.fx[l], z1 ^ g.fz[l], cache)
        if val != 0:
            total += np.conj(g.amps[k]) * g.amps[l] * obs_phase * ph1 * (-1.0) ** (e % 2) * val
    return total


# ---------------------------------------------------------------- instruments
def measure(g, tab_after, q, basis, ref_outcome, flip, rng, post=None):
    """Genuine outcome of measuring X_q or Z_q.  flip = (rx, rz, r) signed stabilizer when the reference
    outcome was random (reference forced to 0), else None.  post(gstate, m) applies further frame updates
    (reset flips, basis change) before merging against tab_after.  Returns (m, probability)."""
    f = (g.fz[:, q] if basis == "X" else g.fx[:, q]).copy()
    if flip is None and (f == f[0]).all():
        # deterministic reference and every term on the same side: one branch with probability one; the
        # post-update is a Pauli/Clifford map that sends distinct cosets to distinct cosets, so no merge
        m = int(f[0]) ^ int(ref_outcome)
        if post is not None:
            post(g, m)
        return m, 1.0
    branches = []
    for m in (0, 1):
        b = g.copy()
        if flip is None:
            b.keep((f ^ ref_outcome) == m)
        else:
            rx, rz, rs = flip
            phase = (-1.0) ** rs * (1j) ** (int((rx & rz).sum()) % 4)       # R = (-1)^r i^{x.z} X^x Z^z
            b.amps = b.amps / np.sqrt(2.0)
            b.right_full(((f ^ m) == 1), rx, rz, phase)
        if post is not None:
            post(b, m)
        if len(b.amps):
            merge(b, tab_after)
        branches.append(b)
    p = np.array([b.norm2() for b in branches])
    total = p.sum()
    if not np.isfinite(total) or abs(total - 1) > 1e-6:
        raise ValueError(f"branch probabilities do not sum to one: {p}")
    p = p / total
    m = int(rng.random() < p[1])
    chosen = branches[m]
    chosen.amps = chosen.amps / np.sqrt(p[m] * total)
    g.amps, g.fx, g.fz = chosen.amps, chosen.fx, chosen.fz
    return m, float(p[m])


def correction(g, q, xbit_traj, zbit_traj, xbit_ref, zbit_ref):
    """Actual record-controlled Pauli A_traj = Z^z X^x versus the reference's A_ref: P -> A_traj P A_ref^dag."""
    g.left_single(q, xbit_traj, zbit_traj, (-1.0) ** (xbit_traj & zbit_traj))
    g.right_single(q, xbit_ref, zbit_ref, 1.0)


def int_completion(g, x, y, start, z_dur, jumps, tab_after):
    """Exact INT on (x, y) with interior operand jumps: frames receive W = CZ^dagger V, then CZ conjugation."""
    if jumps:
        seq = [(np.pi * (tau - start) / z_dur, "x" if c == x else "y", p) for tau, c, p in jumps]
        V, done = int_unitary(None, seq)
        V = np.diag([1, 1, 1, np.exp(-1j * (np.pi - done))]) @ V
        W = np.diag([1, 1, 1, -1]).astype(complex) @ V           # CZ^dagger = CZ
        g.expand2(x, y, decompose(W))
    g.conj_cz(x, y)
    if jumps:
        merge(g, tab_after)


def partial_int_terms(g, x, y, start, z_dur, t, jumps):
    """Temporary state V_t |psi> for evaluation inside a running INT (reference not yet updated)."""
    seq = [(np.pi * (tau - start) / z_dur, "x" if c == x else "y", p) for tau, c, p in jumps if tau < t]
    V, done = int_unitary(None, seq)
    V = np.diag([1, 1, 1, np.exp(-1j * (np.pi * (t - start) / z_dur - done))]) @ V
    h = g.copy()
    h.expand2(x, y, decompose(V))
    return h


# ---------------------------------------------------------------- dense helpers for tiny systems
def dense_reference(tab):
    """State vector of the reference stabilizer state (n <= 8), global phase arbitrary but fixed per call."""
    n = tab.n
    rho = np.eye(2 ** n, dtype=complex)
    for i in range(n):
        x, z, r = tab.x[n + i], tab.z[n + i], int(tab.r[n + i])
        S = np.array([[1]], dtype=complex)
        for q in range(n):
            S = np.kron(S, _XZ1[(int(x[q]), int(z[q]))])
        S = S * ((-1) ** r) * (1j) ** int((x & z).sum())          # Herm(x, z) = i^{x.z} X^x Z^z
        rho = rho @ (np.eye(2 ** n) + S) / 2
    j = int(np.argmax(np.linalg.norm(rho, axis=0)))
    v = rho[:, j]
    return v / np.linalg.norm(v)


def dense_state(g, phi, pauli_cache):
    n = g.fx.shape[1]
    psi = np.zeros_like(phi)
    for a, x, z in zip(g.amps, g.fx, g.fz):
        key = (x.tobytes(), z.tobytes())
        M = pauli_cache.get(key)
        if M is None:
            M = np.array([[1]], dtype=complex)
            for q in range(n):
                M = np.kron(M, _XZ1[(int(x[q]), int(z[q]))])
            pauli_cache[key] = M
        psi = psi + a * (M @ phi)
    return psi


def apply_two(psi, U, a, b, n):
    t = psi.reshape((2,) * n)
    t = np.moveaxis(t, (a, b), (0, 1))
    shape = t.shape
    t = (U @ t.reshape(4, -1)).reshape(shape)
    return np.moveaxis(t, (0, 1), (a, b)).reshape(-1)


def partial_int_unitary(x, y, start, z_dur, t, jumps):
    seq = [(np.pi * (tau - start) / z_dur, "x" if c == x else "y", p) for tau, c, p in jumps if tau < t]
    V, done = int_unitary(None, seq)
    return np.diag([1, 1, 1, np.exp(-1j * (np.pi * (t - start) / z_dur - done))]) @ V


def dense_batch(gstates, ks, phi, pauli_cache=None):
    """State vectors of the listed escalated trajectories (n <= 8), vectorized over all their terms.

    With qubit q at bit n-1-q of the basis index (kron order), (X^x Z^z phi)[i] =
    (-1)^{popcount(z & (i xor x))} phi[i xor x].
    """
    n = int(np.log2(len(phi)))
    amps = np.concatenate([gstates[k].amps for k in ks])
    rows = np.concatenate([np.full(len(gstates[k].amps), i) for i, k in enumerate(ks)])
    FX = np.concatenate([gstates[k].fx for k in ks]).astype(np.int64)
    FZ = np.concatenate([gstates[k].fz for k in ks]).astype(np.int64)
    weights = 1 << (n - 1 - np.arange(n, dtype=np.int64))
    xcode = FX @ weights
    zcode = FZ @ weights
    idx = np.arange(len(phi), dtype=np.int64)[None, :] ^ xcode[:, None]
    sign = 1.0 - 2.0 * (np.bitwise_count(zcode[:, None] & idx) & 1)
    vecs = sign * phi[idx]
    Psi = np.zeros((len(ks), len(phi)), dtype=complex)
    np.add.at(Psi, rows, amps[:, None] * vecs)
    return Psi


def apply_two_batch(Psi, U, a, b, n):
    r = Psi.shape[0]
    t = Psi.reshape((r,) + (2,) * n)
    t = np.moveaxis(t, (1 + a, 1 + b), (1, 2))
    shape = t.shape
    t = np.einsum("ab,rbc->rac", U, t.reshape(r, 4, -1)).reshape(shape)
    return np.moveaxis(t, (1, 2), (1 + a, 1 + b)).reshape(r, -1)
