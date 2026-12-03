"""Generalized-stabilizer trajectories against dense state vectors (D1 upgrade).

Each random circuit mixes the native gate set, INTs with X/Y/Z jumps at interior times, readouts with
sampled outcomes, resets to |0> or |+> and record-controlled Paulis whose reference counterpart differs.
Every Pauli expectation and every sampled branch probability must agree with the dense simulation.
"""
import itertools
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from i1v890 import gsf  # noqa: E402
from i1v890.pauli import GATES1, _M  # noqa: E402
from i1v890.stabilizer import Tableau  # noqa: E402


def _apply1(psi, U, q, n):
    t = psi.reshape((2,) * n)
    t = np.moveaxis(np.tensordot(U, np.moveaxis(t, q, 0), axes=(1, 0)), 0, q)
    return t.reshape(-1)


def _apply2(psi, U, a, b, n):
    return gsf.apply_two(psi, U, a, b, n)


def _proj(psi, q, basis, m, n):
    P = np.diag([1 - m, m]).astype(complex)
    if basis == "X":
        H = GATES1["H"]
        P = H @ P @ H
    return _apply1(psi, P, q, n)


def test_tableau_fast_phase_matches_loop():
    """The vectorized stabilizer-product phase equals the row-by-row product."""
    rng = np.random.default_rng(1)
    for _ in range(30):
        n = int(rng.integers(3, 10))
        t = Tableau(n)
        for _ in range(40):
            q = int(rng.integers(n))
            k = rng.integers(4)
            if k == 0:
                t.h(q)
            elif k == 1:
                t.s(q)
            elif k == 2:
                a, b = rng.choice(n, 2, replace=False)
                t.cnot(int(a), int(b))
            else:
                t.measure(*t.single(q, "X"))
        for _ in range(10):
            sel = rng.integers(0, 2, size=n).astype(bool)
            if sel.any():
                px = np.bitwise_xor.reduce(t.x[n:][sel], axis=0)
                pz = np.bitwise_xor.reduce(t.z[n:][sel], axis=0)
                assert t._deterministic_value(px, pz) == t._deterministic_value_slow(px, pz)


def test_generalized_stabilizer_matches_dense():
    rng = np.random.default_rng(11)
    worst = 0.0
    for trial in range(60):
        n = int(rng.integers(2, 5))
        psi = np.zeros(2 ** n, dtype=complex)
        psi[0] = 1
        tab = Tableau(n)
        g = gsf.GState(np.zeros(n, np.uint8), np.zeros(n, np.uint8))
        srng = np.random.default_rng(trial)
        records = {}
        for step in range(14):
            kind = rng.integers(6)
            q = int(rng.integers(n))
            if kind == 0:
                name = ["H", "Y_PLUS", "Y_MINUS"][int(rng.integers(3))]
                psi = _apply1(psi, GATES1[name], q, n)
                {"H": tab.h, "Y_PLUS": tab.y_plus, "Y_MINUS": tab.y_minus}[name](q)
                g.conj1(q, name)
            elif kind == 1 and n >= 2:
                a, b = (int(v) for v in rng.choice(n, 2, replace=False))
                jumps = sorted((float(rng.uniform(0, 3)), [a, b][int(rng.integers(2))], "XYZ"[int(rng.integers(3))])
                               for _ in range(int(rng.integers(0, 3))))
                done = 0.0
                for tau, c, p in jumps:
                    th = np.pi * tau / 3
                    psi = _apply2(psi, np.diag([1, 1, 1, np.exp(-1j * (th - done))]), a, b, n)
                    done = th
                    psi = _apply1(psi, _M[p], c, n)
                psi = _apply2(psi, np.diag([1, 1, 1, np.exp(-1j * (np.pi - done))]), a, b, n)
                tab.cz(a, b)
                gsf.int_completion(g, a, b, 0.0, 3.0, jumps, tab)
            elif kind == 2:
                p = "XYZ"[int(rng.integers(3))]
                psi = _apply1(psi, _M[p], q, n)
                x, z, ph = gsf.PAULI_XZ[p]
                g.left_single(q, x, z, ph)
            elif kind == 3:
                basis = "XZ"[int(rng.integers(2))]
                outcome, _ = tab.measure(*tab.single(q, basis))
                m, p = gsf.measure(g, tab, q, basis, outcome, tab.last_flip, srng)
                pd = np.linalg.norm(_proj(psi, q, basis, m, n)) ** 2
                worst = max(worst, abs(pd - p))
                psi = _proj(psi, q, basis, m, n) / np.sqrt(pd)
                records[step] = m
            elif kind == 4:
                basis = "ZX"[int(rng.integers(2))]
                outcome, _ = tab.measure(*tab.single(q, "Z"))
                flip = tab.last_flip
                if outcome:
                    tab.pauli(q, "X")
                if basis == "X":
                    tab.h(q)

                def post(b, m, q=q, r=outcome, basis=basis):
                    b.left_single(q, m, 0)
                    b.right_single(q, r, 0)
                    if basis == "X":
                        b.conj1(q, "H")
                m, p = gsf.measure(g, tab, q, "Z", outcome, flip, srng, post=post)
                pd = np.linalg.norm(_proj(psi, q, "Z", m, n)) ** 2
                worst = max(worst, abs(pd - p))
                psi = _proj(psi, q, "Z", m, n) / np.sqrt(pd)
                if m:
                    psi = _apply1(psi, _M["X"], q, n)
                if basis == "X":
                    psi = _apply1(psi, GATES1["H"], q, n)
            elif kind == 5 and records:
                key = list(records)[int(rng.integers(len(records)))]
                xb, zb = records[key], int(rng.integers(2)) & records[key]
                U = np.eye(2, dtype=complex)
                if xb:
                    U = _M["X"] @ U
                if zb:
                    U = _M["Z"] @ U
                psi = _apply1(psi, U, q, n)
                xr, zr = int(rng.integers(2)), int(rng.integers(2))
                if xr:
                    tab.pauli(q, "X")
                if zr:
                    tab.pauli(q, "Z")
                gsf.correction(g, q, xb, zb, xr, zr)
            for labels in itertools.product("IXYZ", repeat=n):
                O = np.array([[1]], dtype=complex)
                for p in labels:
                    O = np.kron(O, _M[p])
                ox = np.array([p in "XY" for p in labels], np.uint8)
                oz = np.array([p in "ZY" for p in labels], np.uint8)
                val = gsf.expectation(g, tab, ox, oz, (1j) ** int((ox & oz).sum()))
                worst = max(worst, abs(val - np.vdot(psi, O @ psi)))
    assert worst < 1e-12
