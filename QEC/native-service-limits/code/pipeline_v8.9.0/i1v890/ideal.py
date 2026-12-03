"""Ideal (noiseless) execution of a native word on a stabilizer tableau.

* Labelled instrument per group (up:instrument, up:projector): on the Choi state
  of DATA with a reference system (hence on arbitrary DATA-reference inputs),
  every outcome string sigma of the group occurs with probability 2^-g and the
  post-group state equals (Pi_sigma (x) I)|Phi> with all A in |0>.
* Real-record feedback (ct:syndrome-character, ct:actual-reset-boundary): from
  an encoded input with a known nonzero syndrome, the readouts of the current
  cycle drive A_s; afterwards every original check is +1 and A is |0>.
"""
from __future__ import annotations

import itertools

import numpy as np

from .canon import require
from .rules import correction_masks, groups_of, record_id, right_inverse_matrix
from .stabilizer import Tableau


class Runner:
    """Carriers occupy tableau qubits 0..N-1; reference qubits follow."""

    def __init__(self, inst, injection, member, n_ref):
        self.inst, self.member = inst, member
        self.N = inst.N
        self.data = list(injection.carriers)
        self.tab = Tableau(inst.N + n_ref)
        self.records = {}
        self.probability = 1.0

    def bell_data_reference(self):
        for d, c in enumerate(self.data):
            self.tab.h(c)
            self.tab.cnot(c, self.N + d)

    def check_pauli(self, typ, supp, sign=0):
        px = np.zeros(self.tab.n, dtype=np.uint8)
        pz = np.zeros(self.tab.n, dtype=np.uint8)
        for d in supp:
            (px if typ == "X" else pz)[self.data[d]] = 1
        return px, pz, sign

    def project_all_checks(self, outcomes=None):
        """Direct projective measurement of every original check (forced outcomes, default +1)."""
        prob = 1.0
        for typ, lst in (("X", self.member.x_checks), ("Z", self.member.z_checks)):
            for idx, (_, supp) in enumerate(lst):
                want = 0 if outcomes is None else outcomes.get((typ, idx), 0)
                px, pz, _ = self.check_pauli(typ, supp)
                _, p = self.tab.measure(px, pz, forced=want)
                prob *= p
        return prob

    def apply_pauli_error(self, error):
        for d, p in error.items():
            self.tab.pauli(self.data[d], p)

    def apply(self, op, forced=None, masks=None):
        kind, operands, deco = op[2], op[3], op[5]
        if kind == "INT":
            self.tab.cz(*operands)
            return
        if kind != "ACT":
            return
        c = operands[0]
        if deco == "Y_PLUS":
            self.tab.y_plus(c)
        elif deco == "Y_MINUS":
            self.tab.y_minus(c)
        elif deco == "H":
            self.tab.h(c)
        elif deco == "PREP_X":
            self.tab.reset(c, "X")
        elif deco in ("PREP_Z", "RESET_Z"):
            self.tab.reset(c, "Z")
        elif deco in ("MX", "MZ"):
            px, pz = self.tab.single(c, "X" if deco == "MX" else "Z")
            want = None if forced is None else forced.get(op[7])
            outcome, p = self.tab.measure(px, pz, forced=want)
            self.last_flip = self.tab.last_flip
            self.probability *= p
            self.records[op[7]] = outcome
        elif deco == "PAULI":
            m = masks.get((c, op[8])) or masks[c]   # per-cycle (carrier, macro) key, else carrier
            xbit = sum(self.records[r] for r in m["x"]) & 1
            zbit = sum(self.records[r] for r in m["z"]) & 1
            if xbit:
                self.tab.pauli(c, "X")
            if zbit:
                self.tab.pauli(c, "Z")
        else:
            raise ValueError(f"unknown ACT decoration {deco}")

    def run(self, ops, forced=None, masks=None):
        for op in sorted(ops, key=lambda o: o[0] + o[1]):
            self.apply(op, forced, masks)

    def check_values(self):
        out = {}
        for typ, lst in (("X", self.member.x_checks), ("Z", self.member.z_checks)):
            for idx, (_, supp) in enumerate(lst):
                px, pz, _ = self.check_pauli(typ, supp)
                out[(typ, idx)] = self.tab.expectation(px, pz)
        return out

    def aux_zero(self):
        data = set(self.data)
        bad = [c for c in range(self.N) if c not in data and self.tab.expectation(*self.tab.single(c, "Z")) != 1]
        return bad


def carrier_masks(member, injection, R, cycle):
    masks = correction_masks(member, R, cycle)
    return {injection.carriers[d]: m for d, m in masks.items()}


def group_windows(layers):
    """(group index, type, start, readout start, end) from compiler layer metadata of one cycle."""
    out = {}
    for meta in layers:
        if meta["layer"] == "prep":
            out[meta["group"]] = {"type": meta["type"], "start": meta["start"]}
        elif meta["layer"] == "readout":
            out[meta["group"]]["readout"] = meta["start"]
        elif meta["layer"] == "reset":
            out[meta["group"]]["end"] = meta["end"]
    return [dict(group=k, **v) for k, v in sorted(out.items())]


def verify_group_instruments(member, inst, injection, ops, layers, g):
    """Enumerate every outcome string of every group on the Choi input."""
    groups = groups_of(member, g)
    windows = group_windows([m for m in layers if m.get("cycle", 0) == 0])
    require(len(windows) == len(groups), "up:instrument", "one window per group")
    by_window = [[] for _ in windows]
    for op in ops:
        for w, win in enumerate(windows):
            if win["start"] <= op[0] < win["end"]:
                by_window[w].append(op)
                break
    results = []
    for (typ, checks), win, gops in zip(groups, windows, by_window):
        pre = [o for o in gops if o[0] < win["readout"]]
        post = [o for o in gops if o[0] >= win["readout"]]
        base = Runner(inst, injection, member, member.n)
        base.bell_data_reference()
        reference = base.tab.copy()
        base.run(pre)
        branches = []
        all_ok = True
        for bits in itertools.product((0, 1), repeat=len(checks)):
            runner = Runner.__new__(Runner)
            runner.__dict__.update(base.__dict__)
            runner.tab = base.tab.copy()
            runner.records = {}
            runner.probability = 1.0
            forced = {record_id(0, typ, idx): b for (idx, _, _), b in zip(checks, bits)}
            runner.run(post, forced)
            expected = Runner(inst, injection, member, member.n)
            expected.tab = reference.copy()
            for (idx, _, supp), b in zip(checks, bits):
                px, pz, _ = expected.check_pauli(typ, supp)
                expected.tab.measure(px, pz, forced=b)
            same = runner.tab.same_state_as(expected.tab)
            prob_ok = abs(runner.probability - 2.0 ** -len(checks)) < 1e-15
            all_ok &= same and prob_ok
            branches.append({"signature": "".join(map(str, bits)), "probability": runner.probability,
                             "state_equals_projected_choi": same})
        results.append({"group": win["group"], "type": typ, "checks": [c[0] for c in checks],
                        "branches": branches, "pass": all_ok})
    return {"status": "PASS" if all(r["pass"] for r in results) else "FAIL", "groups": results,
            "input": "Choi state of all DATA with a reference system; A in |0>",
            "expected": "(Pi_sigma x I)|Phi>, A in |0>, probability 2^-g per signature"}


def feedback_test(member, inst, injection, cycle_ops_list, error):
    """Run consecutive cycles from an encoded input with a known Pauli error on DATA."""
    R = right_inverse_matrix(member)
    runner = Runner(inst, injection, member, member.n)
    runner.bell_data_reference()
    runner.project_all_checks()
    runner.apply_pauli_error(error)
    expected = {}
    for typ, lst in (("X", member.x_checks), ("Z", member.z_checks)):
        for idx, (_, supp) in enumerate(lst):
            flips = ("Z", "Y") if typ == "X" else ("X", "Y")
            expected[(typ, idx)] = sum(1 for d in supp if error.get(d) in flips) % 2
    report = {"error": {str(k): v for k, v in error.items()}, "cycles": []}
    for cycle, ops in enumerate(cycle_ops_list):
        masks = carrier_masks(member, injection, R, cycle)
        runner.records = {}
        runner.probability = 1.0
        runner.run(ops, masks=masks)
        raw = {k: v for k, v in runner.records.items() if k.startswith(f"{cycle}:")}
        values = runner.check_values()
        aux_bad = runner.aux_zero()
        want = expected if cycle == 0 else {k: 0 for k in expected}
        raw_ok = all(raw[record_id(cycle, t, i)] == want[(t, i)] for (t, i) in want)
        report["cycles"].append({
            "cycle": cycle, "raw_nonzero": sorted(k for k, v in raw.items() if v),
            "raw_matches_known_syndrome": raw_ok, "deterministic_readouts": runner.probability == 1.0,
            "all_checks_plus_one_after": all(v == 1 for v in values.values()),
            "aux_zero_and_decoupled_after": not aux_bad,
            "correction_reads_cycle": cycle,
        })
    report["status"] = "PASS" if all(c["raw_matches_known_syndrome"] and c["all_checks_plus_one_after"]
                                     and c["aux_zero_and_decoupled_after"] and c["deterministic_readouts"]
                                     for c in report["cycles"]) and any(
        c["raw_nonzero"] for c in report["cycles"][:1]) else "FAIL"
    return report
