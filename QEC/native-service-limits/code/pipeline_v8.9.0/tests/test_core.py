"""Regression tests.  Each test names the manuscript rule or contract it protects."""
import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pytest

PKG = Path(__file__).resolve().parents[1]
PROJECT = PKG.parents[1]
sys.path.insert(0, str(PKG))

from i1v890 import (compiler, crossval, gf2, ideal, injection as ij, installation as ins, member as mm,  # noqa: E402
                    native, pauli, residency, support)
from i1v890.canon import SpecError  # noqa: E402
from i1v890.rules import Durations  # noqa: E402
from i1v890.stabilizer import Tableau  # noqa: E402

H0 = json.loads((PKG / "inputs" / "m16_seed.json").read_text())["H0_rows"]


@pytest.fixture(scope="module")
def t34():
    member = mm.make_member("T34", [[1, 4], [0, 3], [2, 4]], 5, kind="toy")
    inst = ins.installation_for(member.n)
    inj = ij.canonical_injection(member, inst)
    dur = Durations.of(5, 3, 2)
    res = compiler.compile_cycle(member, inst, inj, dur, 3)
    return member, inst, inj, dur, res


def test_gf2_right_inverse_and_min_weight():
    """ct:syndrome-character needs H_s R = I_h; seed:family distance by enumeration."""
    rows = gf2.rows_to_ints([[1, 4], [0, 3], [2, 4]])
    cols = gf2.right_inverse(rows)
    for u, row in enumerate(rows):
        for w, col in enumerate(cols):
            assert gf2.popcount(row & col) % 2 == int(u == w)
    basis = gf2.kernel_basis(gf2.rows_to_ints(H0), 16)
    assert len(basis) == 10
    assert gf2.min_weight(basis) == (2, 1023)


def _dense_state(n, ops):
    psi = np.zeros(2 ** n, dtype=complex)
    psi[0] = 1
    for name, qs in ops:
        if name == "CZ":
            a, b = qs
            for idx in range(2 ** n):
                if (idx >> (n - 1 - a)) & 1 and (idx >> (n - 1 - b)) & 1:
                    psi[idx] *= -1
            continue
        U = pauli.GATES1[name]
        q = qs[0]
        t = psi.reshape((2,) * n)
        t = np.moveaxis(np.tensordot(U, np.moveaxis(t, q, 0), axes=(1, 0)), 0, q)
        psi = t.reshape(-1)
    return psi


def test_tableau_matches_dense_on_native_gates():
    """up:primitives: Y_+/Y_-/H and the INT completion CZ act as their matrices."""
    rng = np.random.default_rng(3)
    n = 3
    for trial in range(30):
        ops = []
        for _ in range(12):
            if rng.random() < 0.4:
                a, b = rng.choice(n, 2, replace=False)
                ops.append(("CZ", (int(a), int(b))))
            else:
                ops.append((str(rng.choice(["H", "Y_PLUS", "Y_MINUS"])), (int(rng.integers(n)),)))
        tab = Tableau(n)
        for name, qs in ops:
            {"CZ": lambda q: tab.cz(*q), "H": lambda q: tab.h(q[0]), "Y_PLUS": lambda q: tab.y_plus(q[0]),
             "Y_MINUS": lambda q: tab.y_minus(q[0])}[name](qs)
        psi = _dense_state(n, ops)
        for labels in itertools.product("IXYZ", repeat=n):
            O = np.array([[1]], dtype=complex)
            for p in labels:
                O = np.kron(O, pauli._M[p])
            exact = (psi.conj() @ O @ psi).real
            px = np.array([p in "XY" for p in labels], dtype=np.uint8)
            pz = np.array([p in "ZY" for p in labels], dtype=np.uint8)
            assert abs(tab.expectation(px, pz) - exact) < 1e-9


def test_m16_seed_certificate():
    """seed:family good-graph certificate for the frozen M16 seed (D2)."""
    cert = mm.seed_certificate(H0, 16)
    assert cert["gf2_rank"] == 6 and cert["kernel_nonzero_words_enumerated"] == 1023
    assert cert["kernel_min_weight"] == 2 and cert["spectral_condition"]
    assert len(cert["leading_principal_minors"]) == 5


def test_l0_8_seed_is_not_good():
    """K_{3,8} at l0 = 8 has rank 1: not a good seed, no right inverse."""
    with pytest.raises(SpecError):
        mm.gadget_member("l0=8", [list(range(8))] * 3, 8)


def test_installation_matches_r1_and_r3_builders():
    """mod:installation and up:slots agree with the independent R1 and R3 builders."""
    sys.path.insert(0, str(PROJECT / "code" / "placement_checks" / "R1"))
    sys.path.insert(0, str(PROJECT / "code" / "placement_checks" / "R3"))
    from check3_geometry import installation as r1_installation
    from check_r3_common import build_installation as r3_build
    for K in range(2, 7):
        inst = ins.build_installation(K)
        _, r1_edges, _ = r1_installation(K)
        mine = {frozenset((inst.names[a], inst.names[b])) for a in range(inst.B) for b in inst.neighbors[a]}
        assert mine == {frozenset(e) for e in r1_edges}
        r3 = r3_build(K)
        for site in inst.sites:
            for which in ("top", "bot"):
                ours = inst.top[site] if which == "top" else inst.bottom[site]
                home, other = inst.names[inst.home[ours]], inst.names[inst.other[ours]]
                assert r3["home"][r3[which][site]] == (home, other)


def test_injection_negatives(t34):
    """ct:code-summary: injections are injective maps into existing carriers."""
    member, inst, inj, _, _ = t34
    good = list(inj.carriers)
    for bad in (good[:-1] + [good[0]], good[:-1] + [inst.N + 1], good[:-1]):
        with pytest.raises(SpecError):
            ij.make_injection(member, inst, bad, {})


def test_t34_counts_equal_r3_archive(t34):
    """ct:cycle-cost with R3's routing rules: T and native counts equal the R3 archive."""
    member, inst, inj, dur, res = t34
    rep = native.check_cycle(res["ops"], member, inst, inj, dur, 3)
    assert rep["status"] == "PASS"
    assert rep["T_actual_int"] == 147656 and rep["native_ops"] == 80648


def test_validator_rejects_idle_round_deletion(t34):
    """ct:cycle-cost: synchronized idle rounds are charged."""
    member, inst, inj, dur, res = t34
    idle = next(m for m in res["layers"] if m["layer"] == "route" and m["exchanges"] == 0)
    width = idle["end"] - idle["start"]
    ops = [o if o[0] < idle["end"] else (o[0] - width,) + o[1:] for o in res["ops"]]
    rep = native.check_cycle(ops, member, inst, inj, dur, 3)
    assert rep["status"] == "FAIL"


def test_validator_rejects_resident_act(t34):
    """mod:native: no ACT on a resident carrier."""
    member, inst, inj, dur, res = t34
    some_int = next(o for o in res["ops"] if o[2] == "INT")
    ops = res["ops"] + [(some_int[0], dur.ints[2], "ACT", (some_int[3][0],), -1, "Y_PLUS", (), "", -1)]
    rep = native.check_cycle(ops, member, inst, inj, dur, 3)
    assert rep["status"] == "FAIL"


def test_feedback_from_known_syndrome(t34):
    """ct:syndrome-character, ct:actual-reset-boundary with genuine records."""
    member, inst, inj, dur, _ = t34
    res2 = compiler.compile_cycle(member, inst, inj, dur, 3, cycles=2)
    split = res2["cycle_starts"][1]
    cycles = [[o for o in res2["ops"] if o[0] < split], [o for o in res2["ops"] if o[0] >= split]]
    fb = ideal.feedback_test(member, inst, inj, cycles, {member.vv(1, 2): "X", member.cc(0, 1): "Z"})
    assert fb["status"] == "PASS" and fb["cycles"][0]["raw_nonzero"]


def test_windows_exact_in_ideal_profile(t34):
    """D1: the frame engine equals the dense integrator without noise."""
    member, inst, inj, dur, res = t34
    rep = crossval.standard_windows(res["ops"], res["layers"], inst, dur, set(inj.carriers),
                                    [{"name": "ideal", "gamma_D": 0.0, "gamma_A": 0.0}], n_traj=200)
    assert all(w["status"] == "PASS" and w["rare_event_allowance"] == 0 for w in rep["windows"])
    kinds = {c["window"].split()[2]: c["surrogate"]["single_frame_invalid"] for c in rep["controls"]}
    assert kinds == {"X": True, "Y": True, "Z": False}


def test_rare_event_allowance():
    """D1 comparison rule: no allowance without noise (exact equality), 2 p_jump below the rule-of-three
    level 3/N, and 6/N above it."""
    assert crossval.rare_event_allowance([0.0, 0.0], 60, 200) == 0.0
    p_jump = -np.expm1(-3 * 1e-9 * 10)
    assert abs(crossval.rare_event_allowance([1e-9], 10, 1000) - 2 * p_jump) < 1e-22
    assert crossval.rare_event_allowance([0.01, 0.02], 100, 4000) == 6.0 / 4000


def test_jump_controls_exact_in_generalized_stabilizer_mode(t34):
    """D1 upgrade (Pauli-jump unravelling of L_DA inside K_INT): an X or Y jump at z/3 inside a running INT is
    integrated exactly (generalized stabilizer, W = CZ^dag V), with no propagation interval; a Z jump commutes
    with CZ and stays on the frame path."""
    member, inst, inj, dur, res = t34
    rep = crossval.standard_windows(res["ops"], res["layers"], inst, dur, set(inj.carriers), [], exact=True)
    by_kind = {c["window"].split()[2]: c for c in rep["controls"]}
    for kind, c in by_kind.items():
        assert c["status"] == "PASS" and c["max_abs_difference"] < 1e-9 and c["rare_event_allowance"] == 0, kind
        assert c["unresolved_trajectories"] == 0, kind
        assert all(r["engine_lo"] == r["engine_hi"] for r in c["rows"]), kind
    assert by_kind["X"]["escalations"] == by_kind["X"]["n_traj"] and by_kind["Y"]["escalations"] == by_kind["Y"]["n_traj"]
    assert by_kind["Z"]["escalations"] == 0
    assert by_kind["X"]["surrogate"]["single_frame_invalid"] and by_kind["Y"]["surrogate"]["single_frame_invalid"]


def test_residency_controls():
    """ct:episode-capacity with initial and terminal residents."""
    out = residency.boundary_controls()
    assert out["boundary_control"]["status"] == "PASS" and out["tight_capacity_control"]["status"] == "PASS"


def test_single_bit_character(t34):
    """ct:one-bit-observable: g_j pulled through the final pulse is (-1)^{s_j} g_j."""
    member, inst, inj, dur, _ = t34
    from i1v890 import experiments
    res, masks, _ = experiments.build_policy(member, inst, inj, dur, 3, 1, 0)
    rows = support.spot_checks(member, inj, res, masks, dur.ints[1], set(inj.carriers), set(inst.top.values()),
                               set(inst.ports.values()), 3)
    assert all(r.get("single_bit_character", True) and r.get("readout_insertion", True)
               and r.get("constant_one", True) for r in rows)
