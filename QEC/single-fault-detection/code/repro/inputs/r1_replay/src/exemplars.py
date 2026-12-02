"""Lower-bound branch exemplars and first-drop demonstrations (n = 4).

Purpose.  The all-history lower bound of Lemma pp:one-mode-lower is an
analytic statement; finite runs cannot prove it.  This script makes its
constructive step concrete: for every contact branch with q in {2n, 2n+1}
it builds an explicit legal, ideal-exact one-mode history and checks, by
exact simulation, that (a) the history is not SFED and (b) the specific
fault prescribed by the proof for that branch (record + Pauli) leaves the
raws unchanged, zero residual syndrome and the predicted nontrivial
accepted logical.  It also builds histories that the proof says cannot be
exact (hidden first rank drop, traced third-helper guest, Z-axis owner
read, information left only on a traced owner) and checks that they are
not exact.  The sampled repeated-contact families vary the intervening
local Clifford words, which is where the proof's recipe (owner ray
M_B Z^eps and the matching data Pauli Q) depends on the actual words.

usage: python3 -I exemplars.py OUT.json
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import itertools
import json
import random
import sys
from fractions import Fraction as Fr

import numpy as np

import native
import quantum
import faults

PROF = {"a_u": "1/2", "p_x": "1/2", "a_r": "1/2", "b": "3/2", "iota": "1", "rho": "1",
        "zero_replacement": "1/2"}
N = 4
DATA = ["d%d" % j for j in range(1, N + 1)]

# ---------------------------------------------------------------- local words
WM = {"H": np.array([[1, 1], [1, -1]]) / np.sqrt(2), "S": np.diag([1, 1j]),
      "X": np.array([[0, 1], [1, 0]]), "Z": np.diag([1, -1]),
      "Y+": np.array([[1, -1], [1, 1]]) / np.sqrt(2), "Y-": np.array([[1, 1], [-1, 1]]) / np.sqrt(2)}
PX = {"I": np.eye(2), "X": WM["X"], "Z": WM["Z"], "Y": np.array([[0, -1j], [1j, 0]])}


def wmat(word):
    M = np.eye(2, dtype=complex)
    for g in word:
        M = WM[g] @ M
    return M


def prop(A, B):
    return abs(abs(np.trace(A.conj().T @ B)) / 2 - 1) < 1e-9


def pauli_of(M):
    for k, P in PX.items():
        if prop(M, P):
            return k
    return None


WORDS = [()]
for L in range(1, 4):
    WORDS += list(itertools.product(("H", "S", "X", "Z"), repeat=L))
WORDS = [w for w in WORDS if not any(w[i] == w[i + 1] and w[i] in ("H", "X", "Z") for i in range(len(w) - 1))]


def site_solutions(kind, rng, k=1):
    """Random local words realising frame I, A-ratio Z, B-ratio X at one datum.

    kind 'single' : U2 Z^t U1 Z^s U0
    kind 'repA'   : U2 Z^t U1 Z^s C Z^s U0       (repeated A contact)
    kind 'repB'   : U2 Z^t C Z^t U1 Z^s U0       (repeated B contact)"""
    sols = []
    tries = 0
    while len(sols) < k and tries < 200000:
        tries += 1
        U0, U1, U2, C = (rng.choice(WORDS) for _ in range(4))
        m0, m1, m2, mc = wmat(U0), wmat(U1), wmat(U2), wmat(C)
        Z = PX["Z"]
        if kind == "single":
            W = m2 @ m1 @ m0
            ra = m2 @ m1 @ Z @ m1.conj().T @ m2.conj().T
            rb = m2 @ Z @ m2.conj().T
            C = ()
        elif kind == "repA":
            W = m2 @ m1 @ mc @ m0
            ra = m2 @ m1 @ (Z @ mc @ Z @ mc.conj().T) @ m1.conj().T @ m2.conj().T
            rb = m2 @ Z @ m2.conj().T
        else:
            W = m2 @ mc @ m1 @ m0
            ra = m2 @ mc @ m1 @ Z @ m1.conj().T @ mc.conj().T @ m2.conj().T
            rb = m2 @ (Z @ mc @ Z @ mc.conj().T) @ m2.conj().T
        if prop(W, np.eye(2)) and prop(ra, Z) and prop(rb, PX["X"]):
            sols.append({"U0": list(U0), "C": list(C), "U1": list(U1), "U2": list(U2)})
    return sols


# ---------------------------------------------------------------- serial calendars
def serial_calendar(name, ops, helpers, binding):
    """ops: ('ACT',c,deco[,raw]) | ('IN',c) | ('RET',c) | ('CZ',held,local); serial dates."""
    dur = {k: Fr(v) for k, v in PROF.items()}
    recs = []
    t = Fr(0)
    for i, op in enumerate(ops):
        rid = "R%02d" % (i + 1)
        if op[0] == "ACT":
            d = op[2]
            dd = dur["a_u"] if d in native.UNITARY_DECOS else (
                dur["p_x"] if d == "PREP_X" else (dur["a_r"] if d in ("MX", "MZ") else dur["zero_replacement"]))
            r = {"id": rid, "kind": "ACT", "carrier": op[1], "decoration": d, "occurrence": "g_" + rid}
            if len(op) > 3:
                r["raw_write"] = op[3]
        elif op[0] == "IN":
            dd = dur["iota"]
            r = {"id": rid, "kind": "IN", "carrier": op[1], "mode": "r"}
        elif op[0] == "RET":
            dd = dur["rho"]
            r = {"id": rid, "kind": "RETURN", "carrier": op[1], "mode": "r"}
        else:
            dd = dur["b"]
            r = {"id": rid, "kind": "QRCZ", "held": op[1], "local": op[2], "mode": "r",
                 "occurrence": "g_" + rid}
        r["start"], r["end"] = str(t), str(t + dd)
        t += dd
        recs.append(r)
    carriers = ([{"id": d, "role": "data", "anchor": "anc_" + d} for d in DATA]
                + [{"id": h, "role": "helper", "anchor": "anc_" + h} for h in helpers])
    cal = {"schema": "r1-literal-calendar-v1", "profile_id": "SERIAL_EXEMPLAR", "unit": "reference",
           "n": N, "variant": name, "durations": PROF, "carriers": carriers,
           "modes": [{"id": "r", "capacity": 1}], "incidence": [[c["id"], "r"] for c in carriers],
           "raws": [{"id": "raw_x"}, {"id": "raw_z"}], "binding": binding, "records": recs}
    comp = [r for r in recs if r["kind"] in ("ACT", "QRCZ")]
    for r in comp:
        r["predecessors"] = []
    for c in [x["id"] for x in carriers]:
        ch = [r for r in comp if c in ((r["held"], r["local"]) if r["kind"] == "QRCZ" else (r["carrier"],))]
        for a, b in zip(ch, ch[1:]):
            b["predecessors"].append(a["occurrence"])
    return cal


def find_binding(cal):
    """Search the 8 fixed raw->label bindings (permutation, XORs); return exact one or None."""
    for perm in (("raw_x", "raw_z"), ("raw_z", "raw_x")):
        for ex, ez in itertools.product((0, 1), repeat=2):
            cal["binding"] = {"x": {"raw": perm[0], "xor": ex}, "z": {"raw": perm[1], "xor": ez}}
            refs = quantum.simulate(cal)
            if quantum.ideal_instrument_check(cal, refs, full_choi=False)["pass"]:
                return dict(cal["binding"])
    return None


def words(site, which):
    return [("ACT", site, g) for g in which]


def contact_record(cal, held, local, k):
    """id of the k-th (1-based) QRCZ owned by `held` on data `local` (or any if local None)."""
    hits = [r for r in cal["records"] if r["kind"] == "QRCZ" and r["held"] == held
            and (local is None or r["local"] == local)]
    return hits[k - 1]["id"]


def data_contact_record(cal, held, episode_index, k):
    """id of the k-th DATA contact of `held` in its episode_index-th episode."""
    ins = [r for r in cal["records"] if r["kind"] == "IN" and r["carrier"] == held]
    rets = [r for r in cal["records"] if r["kind"] == "RETURN" and r["carrier"] == held]
    s, e = Fr(ins[episode_index]["end"]), Fr(rets[episode_index]["start"])
    hits = [r for r in cal["records"] if r["kind"] == "QRCZ" and r["held"] == held
            and r["local"].startswith("d") and s <= Fr(r["start"]) < e]
    return hits[k - 1]["id"]


# ---------------------------------------------------------------- builders
def episode(owner, targets, data_words_before=None, hh=None):
    ops = [("IN", owner)]
    for tg in targets:
        ops.append(("CZ", owner, tg))
    ops.append(("RET", owner))
    return ops


def build_branch(spec, sol):
    """spec keys: owners ('distinct'|'reused'), A_targets, B_targets (lists, may contain HH
    guest names), guest_prep (word on the guest before the HH), a_read ('early'|'late'),
    a_after_read (words on A owner after its read), between (words for reused owner)."""
    a = "hA"
    b = "hA" if spec["owners"] == "reused" else "hB"
    helpers = [a] + ([b] if b != a else []) + spec.get("third", [])
    ops = []
    # guest / third-helper preparation (before anything else)
    for g, w in spec.get("guest_prep", {}).items():
        ops += [("ACT", g, x) for x in w]
    ops.append(("ACT", a, "PREP_X"))
    if b != a and not spec.get("b_prep_late"):
        ops.append(("ACT", b, "PREP_X"))
    # data pre-words
    for d in DATA:
        ops += words(d, sol[d]["U0"])
    # A episode, with repeated-A intervening word C inserted between the two contacts
    ops.append(("IN", a))
    seen = {}
    for tg in spec["A_targets"]:
        if tg in DATA and seen.get(tg) and sol[tg]["kindA"] == "repA":
            ops += words(tg, sol[tg]["C"])     # local ACT on a datum while A is resident: legal
        ops.append(("CZ", a, tg))
        seen[tg] = True
    ops.append(("RET", a))
    if spec["owners"] == "reused":
        ops += [("ACT", a, x) for x in spec.get("a_pre", [])]
        ops.append(("ACT", a, "MX", "raw_z"))
        ops += [("ACT", a, x) for x in spec.get("between", ["PREP_X"])]
    elif spec.get("a_read", "early") == "early":
        ops += [("ACT", a, x) for x in spec.get("a_pre", [])]
        ops.append(("ACT", a, "MX", "raw_z"))
        ops += [("ACT", a, x) for x in spec.get("a_after_read", [])]
    if b != a and spec.get("b_prep_late"):
        ops.append(("ACT", b, "PREP_X"))
    for d in DATA:
        ops += words(d, sol[d]["U1"])
    ops.append(("IN", b))
    seen = {}
    for tg in spec["B_targets"]:
        if tg in DATA and seen.get(tg) and sol[tg]["kindB"] == "repB":
            ops += words(tg, sol[tg]["C"])
        ops.append(("CZ", b, tg))
        seen[tg] = True
    ops.append(("RET", b))
    for d in DATA:
        ops += words(d, sol[d]["U2"])
    ops += [("ACT", b, x) for x in spec.get("b_pre", [])]
    ops.append(("ACT", b, "MX", "raw_x"))
    if spec["owners"] != "reused" and spec.get("a_read") == "late":
        ops += [("ACT", a, x) for x in spec.get("a_pre", [])]
        ops.append(("ACT", a, "MX", "raw_z"))
    for g, w in spec.get("third_post", {}).items():
        ops += [("ACT", g, x) for x in w]
    binding = {"x": {"raw": "raw_x", "xor": 0}, "z": {"raw": "raw_z", "xor": 0}}
    return serial_calendar(spec["name"], ops, helpers, binding)


def local_suffix(cal, site, after_record):
    """Matrix of the unitary data word on `site` after record `after_record` (time order)."""
    recs = sorted(cal["records"], key=lambda r: (Fr(r["end"]), r["id"]))
    idx = [r["id"] for r in recs].index(after_record)
    M = np.eye(2, dtype=complex)
    for r in recs[idx + 1:]:
        if r["kind"] == "ACT" and r["carrier"] == site:
            M = WM[r["decoration"]] @ M
        if r["kind"] == "QRCZ" and site in (r["held"], r["local"]):
            raise ValueError("suffix crosses a contact")
    return M


def matching_Q(cal, site, after_record, target_final):
    """Pauli Q at the cut on `site` whose image through the actual suffix is target_final."""
    U = local_suffix(cal, site, after_record)
    for k in ("X", "Y", "Z"):
        if prop(U @ PX[k] @ U.conj().T, PX[target_final]):
            return k
    raise ValueError


def owner_axis(cal, owner, raw):
    """Effective read axis M_E: the read projector's axis pulled back through the owner's
    actual unitary ACT word between its last RETURN before the read and the read."""
    rs = sorted(cal["records"], key=lambda r: (Fr(r["end"]), r["id"]))
    ridx = next(i for i, r in enumerate(rs) if r.get("raw_write") == raw)
    read = rs[ridx]
    j = max(i for i, r in enumerate(rs[:ridx]) if r["kind"] == "RETURN" and r["carrier"] == owner)
    U = np.eye(2, dtype=complex)
    for r in rs[j + 1: ridx]:
        if r["kind"] == "ACT" and r["carrier"] == owner:
            if r["decoration"] not in WM:
                raise ValueError("non-unitary before first read")
            U = WM[r["decoration"]] @ U
        if r["kind"] == "QRCZ" and owner in (r["held"], r["local"]):
            raise ValueError("owner contact before its read")
    axis = PX["X"] if read["decoration"] == "MX" else PX["Z"]
    return pauli_of(U.conj().T @ axis @ U)


def designated_fault(cal, spec, sol):
    """Return (fault dict, expected accepted logical string) per the proof's recipe."""
    a = "hA"
    b = "hA" if spec["owners"] == "reused" else "hB"
    rule = spec["fault_rule"]
    MB = owner_axis(cal, b, "raw_x")
    MA = owner_axis(cal, a, "raw_z")
    if rule == "B_TAIL":
        rid = data_contact_record(cal, b, -1, N - 2)
        return ({"record": rid, "kind": "QRCZ", "type": "PAULI", "paulis": {b: MB}},
                "I" * (N - 2) + "XX", "M_B=%s after B's (n-2)-nd data contact" % MB)
    if rule == "A_TAIL":
        rid = data_contact_record(cal, a, 0, N - 2)
        return ({"record": rid, "kind": "QRCZ", "type": "PAULI", "paulis": {a: MA}},
                "I" * (N - 2) + "ZZ", "M_A=%s after A's (n-2)-nd data contact" % MA)
    if rule == "B_REPEAT_LAST_DISTINCT":
        # B targets j_1..j_N, j_{N-1} != j_N : insert M_B (x) Q after contact N-1
        recs = [r for r in cal["records"] if r["kind"] == "QRCZ" and r["held"] == b
                and r["local"].startswith("d")][-(N + 1):]
        cut, last = recs[-2], recs[-1]
        # final Pauli created on j_N by owner X at the last contact: suffix(Z)
        PN = pauli_of(local_suffix(cal, last["local"], last["id"]) @ PX["Z"]
                      @ local_suffix(cal, last["local"], last["id"]).conj().T)
        Q = matching_Q(cal, cut["local"], cut["id"], PN)   # same final Pauli => same bits
        exp = ["I"] * N
        exp[DATA.index(cut["local"])] = PN
        exp[DATA.index(last["local"])] = PN
        return ({"record": cut["id"], "kind": "QRCZ", "type": "PAULI", "paulis": {b: MB, cut["local"]: Q}},
                "".join(exp), "M_B (x) Q after contact N-1, M_B=%s, Q=%s" % (MB, Q))
    if rule == "B_REPEAT_LAST_EQUAL":
        recs = [r for r in cal["records"] if r["kind"] == "QRCZ" and r["held"] == b
                and r["local"].startswith("d")][-(N + 1):]
        cut, mid, last = recs[-3], recs[-2], recs[-1]
        d = last["local"]
        assert mid["local"] == d and cut["local"] != d
        # C_d: actual word on d between its last two contacts
        rs = sorted(cal["records"], key=lambda r: (Fr(r["end"]), r["id"]))
        ids = [r["id"] for r in rs]
        Cd = np.eye(2, dtype=complex)
        for r in rs[ids.index(mid["id"]) + 1: ids.index(last["id"])]:
            if r["kind"] == "ACT" and r["carrier"] == d:
                Cd = WM[r["decoration"]] @ Cd
        Pd = Cd @ PX["Z"] @ Cd.conj().T
        eps = 0 if np.allclose(Pd @ PX["Z"], PX["Z"] @ Pd) else 1
        owner_ray = pauli_of(PX[MB] @ (PX["Z"] if eps else np.eye(2)))   # M_B Z^eps
        Sd = local_suffix(cal, d, last["id"])
        final_d = pauli_of(Sd @ PX["Z"] @ Pd @ Sd.conj().T)   # full local B ratio on d
        Q = matching_Q(cal, cut["local"], cut["id"], final_d)
        exp = ["I"] * N
        exp[DATA.index(cut["local"])] = final_d
        exp[DATA.index(d)] = final_d
        return ({"record": cut["id"], "kind": "QRCZ", "type": "PAULI",
                 "paulis": {b: owner_ray, cut["local"]: Q}},
                "".join(exp), "(M_B Z^eps) (x) Q after contact N-2, M_B=%s, eps=%d, owner ray=%s, Q=%s"
                % (MB, eps, owner_ray, Q))
    raise ValueError(rule)


def build_exact(spec, sol):
    """Try owner pre-read words in {[], [S]} for A and B; return first exact (cal, binding)."""
    last = None
    for apre, bpre in itertools.product(([], ["S"]), repeat=2):
        sp = dict(spec, a_pre=apre, b_pre=bpre)
        cal = build_branch(sp, sol)
        bind = find_binding(cal)
        last = (cal, bind, sp)
        if bind is not None:
            return cal, bind, sp
    return last


def evaluate(cal, spec, sol, full_fm1=True, bind=None):
    rep = native.validate(cal)
    if bind is None:
        bind = find_binding(cal)
    out = {"name": spec["name"], "branch": spec["branch"], "legal": rep["legal"], "m": rep["m"],
           "q": rep["q"], "records": rep["records"], "exact": bind is not None, "binding": bind,
           "ops": [(r["id"], r["kind"], r.get("carrier") or (r.get("held"), r.get("local")),
                    r.get("decoration", ""), r.get("raw_write", "")) for r in cal["records"]]}
    if bind is None:
        return out
    cal["binding"] = bind
    f, expect, recipe = designated_fault(cal, spec, sol)
    c = faults.classify(cal, f, expect_logical=expect)
    out["designated_fault"] = {"recipe": recipe, "record": f["record"], "paulis": f["paulis"],
                               "class": c["class"], "code_input_labels": c["code_input_labels"],
                               "label/syndrome": c["label_syndrome_pairs"],
                               "expected_logical": expect,
                               "accepted_map_equals_expected": c.get("accepted_map_equals_expected_logical")}
    out["designated_fault_pass"] = (c["class"] == "LOGICAL" and c["code_input_labels"] == ["00"]
                                    and c["label_syndrome_pairs"] == ["00/00"]
                                    and c.get("accepted_map_equals_expected_logical") is True)
    if full_fm1:
        cnt = {}
        for g in faults.enumerate_fm1(cal):
            k = faults.classify(cal, g)["class"]
            cnt[k] = cnt.get(k, 0) + 1
        out["fm1_counts"] = cnt
        out["sfed"] = cnt.get("LOGICAL", 0) == 0
    return out


def std_sol():
    return {d: {"U0": [], "C": [], "U1": ["H"], "U2": ["H"], "kindA": "single", "kindB": "single"} for d in DATA}


def sol_with(rep_site, kind, w):
    s = std_sol()
    s[rep_site] = dict(w, kindA=("repA" if kind == "repA" else "single"),
                       kindB=("repB" if kind == "repB" else "single"))
    return s


BRANCHES = [
    # q = 2n
    {"name": "q2n_distinct_earlyA", "branch": "q=2n, distinct owners, A read before B episode",
     "owners": "distinct", "A_targets": DATA, "B_targets": DATA, "a_read": "early", "fault_rule": "B_TAIL"},
    {"name": "q2n_distinct_lateA", "branch": "q=2n, distinct owners, A read after last RETURN",
     "owners": "distinct", "A_targets": DATA, "B_targets": DATA, "a_read": "late", "fault_rule": "B_TAIL"},
    {"name": "q2n_reused", "branch": "q=2n, reused owner (public read + hidden PREP_X between episodes)",
     "owners": "reused", "A_targets": DATA, "B_targets": DATA, "fault_rule": "B_TAIL"},
    # repeated datum in A
    {"name": "repA_distinct", "branch": "q=2n+1, repeat in A, distinct owners", "owners": "distinct",
     "A_targets": DATA + ["d4"], "B_targets": DATA, "rep": ("d4", "repA"), "fault_rule": "B_TAIL"},
    {"name": "repA_reused", "branch": "q=2n+1, repeat in A, reused owner", "owners": "reused",
     "A_targets": ["d1", "d2", "d1", "d3", "d4"], "B_targets": DATA, "rep": ("d1", "repA"), "fault_rule": "B_TAIL"},
    # repeated datum in B
    {"name": "repB_last_distinct_distinctowners", "branch": "q=2n+1, repeat in B, j_{N-1}!=j_N, distinct owners",
     "owners": "distinct", "A_targets": DATA, "B_targets": ["d1", "d2", "d1", "d3", "d4"],
     "rep": ("d1", "repB"), "fault_rule": "B_REPEAT_LAST_DISTINCT"},
    {"name": "repB_last_distinct_reused", "branch": "q=2n+1, repeat in B, j_{N-1}!=j_N, reused owner",
     "owners": "reused", "A_targets": DATA, "B_targets": ["d2", "d1", "d2", "d3", "d4"],
     "rep": ("d2", "repB"), "fault_rule": "B_REPEAT_LAST_DISTINCT"},
    {"name": "repB_last_equal_distinct", "branch": "q=2n+1, repeat in B, j_{N-1}=j_N, distinct owners",
     "owners": "distinct", "A_targets": DATA, "B_targets": DATA + ["d4"], "rep": ("d4", "repB"),
     "fault_rule": "B_REPEAT_LAST_EQUAL"},
    {"name": "repB_last_equal_reused", "branch": "q=2n+1, repeat in B, j_{N-1}=j_N, reused owner",
     "owners": "reused", "A_targets": DATA, "B_targets": DATA + ["d4"], "rep": ("d4", "repB"),
     "fault_rule": "B_REPEAT_LAST_EQUAL"},
    # HH in A
    {"name": "HH_A_guest_B_Zeigen", "branch": "q=2n+1, HH in A, guest = future B owner (Z-eigenstate, prepared later)",
     "owners": "distinct", "A_targets": ["d1", "hB", "d2", "d3", "d4"], "B_targets": DATA, "b_prep_late": True,
     "fault_rule": "B_TAIL"},
    {"name": "HH_A_guest_B_one", "branch": "q=2n+1, HH in A, guest = future B owner in |1>, prepared later",
     "owners": "distinct", "A_targets": ["d1", "d2", "hB", "d3", "d4"], "B_targets": DATA, "b_prep_late": True,
     "guest_prep": {"hB": ["X"]}, "fault_rule": "B_TAIL"},
    {"name": "HH_A_third_distinct", "branch": "q=2n+1, HH in A, third-helper guest in |1>, distinct owners",
     "owners": "distinct", "third": ["hC"], "guest_prep": {"hC": ["X"]},
     "A_targets": ["d1", "d2", "hC", "d3", "d4"], "B_targets": DATA, "fault_rule": "B_TAIL"},
    {"name": "HH_A_third_reused", "branch": "q=2n+1, HH in A, third-helper guest in |1>, reused owner",
     "owners": "reused", "third": ["hC"], "guest_prep": {"hC": ["X"]},
     "A_targets": ["d1", "hC", "d2", "d3", "d4"], "B_targets": DATA, "fault_rule": "B_TAIL"},
    # HH in B
    {"name": "HH_B_third_distinct", "branch": "q=2n+1, HH in B, third-helper guest in |1>, distinct owners",
     "owners": "distinct", "third": ["hC"], "guest_prep": {"hC": ["X"]},
     "A_targets": DATA, "B_targets": ["d1", "d2", "d3", "hC", "d4"], "fault_rule": "A_TAIL"},
    {"name": "HH_B_third_reused", "branch": "q=2n+1, HH in B, third-helper guest in |1>, reused owner",
     "owners": "reused", "third": ["hC"], "guest_prep": {"hC": ["X"]},
     "A_targets": DATA, "B_targets": ["d1", "d2", "hC", "d3", "d4"], "fault_rule": "A_TAIL"},
    {"name": "HH_B_guest_A_after_read_reset", "branch": "q=2n+1, HH in B, guest = earlier A owner "
     "(A read, then hidden RESET_Z: rank-one T)", "owners": "distinct", "a_read": "early",
     "a_after_read": ["RESET_Z"], "A_targets": DATA, "B_targets": ["d1", "d2", "hA", "d3", "d4"],
     "fault_rule": "A_TAIL"},
]

# Histories the proof says are NOT exact (first-drop / reader / trace tests)
NONEXACT = [
    {"name": "reused_hidden_reset_only", "claim": "reused owner whose first rank drop between episodes is a hidden "
     "replacement (no public read) cannot be exact", "build": "reused_hidden"},
    {"name": "third_guest_plus_traced", "claim": "an HH guest carrying the A sector (|+>) and only traced makes the "
     "history inexact", "build": "third_plus"},
    {"name": "B_read_Z_axis", "claim": "a Z-axis effective read on the last owner omits a sector", "build": "B_MZ"},
    {"name": "A_info_only_on_traced_owner", "claim": "both raws on B, A owner only traced: A's sector is not exported",
     "build": "A_traced"},
]


def build_nonexact(kind):
    s = std_sol()
    a, b = "hA", "hB"
    ops = [("ACT", a, "PREP_X"), ("ACT", b, "PREP_X"), ("IN", a)] + [("CZ", a, d) for d in DATA] + [("RET", a)]
    helpers = [a, b]
    if kind == "reused_hidden":
        ops = [("ACT", a, "PREP_X"), ("IN", a)] + [("CZ", a, d) for d in DATA] + [("RET", a), ("ACT", a, "PREP_X")]
        ops += [("ACT", d, "H") for d in DATA] + [("IN", a)] + [("CZ", a, d) for d in DATA] + [("RET", a)]
        ops += [("ACT", d, "H") for d in DATA] + [("ACT", a, "MX", "raw_x")]
        # second raw: an extra read of the same pointer (still only two raws)
        ops += [("ACT", a, "H"), ("ACT", a, "MX", "raw_z")]
        helpers = [a]
    elif kind == "third_plus":
        ops = [("ACT", "hC", "PREP_X")] + ops[:3] + [("CZ", a, "d1"), ("CZ", a, "hC")] + \
              [("CZ", a, d) for d in DATA[1:]] + [("RET", a), ("ACT", a, "MX", "raw_z")]
        ops += [("ACT", d, "H") for d in DATA] + [("IN", b)] + [("CZ", b, d) for d in DATA] + [("RET", b)]
        ops += [("ACT", d, "H") for d in DATA] + [("ACT", b, "MX", "raw_x")]
        helpers = [a, b, "hC"]
    elif kind == "B_MZ":
        ops += [("ACT", a, "MX", "raw_z")] + [("ACT", d, "H") for d in DATA] + [("IN", b)]
        ops += [("CZ", b, d) for d in DATA] + [("RET", b)] + [("ACT", d, "H") for d in DATA]
        ops += [("ACT", b, "MZ", "raw_x")]
    elif kind == "A_traced":
        ops += [("ACT", d, "H") for d in DATA] + [("IN", b)]
        ops += [("CZ", b, d) for d in DATA] + [("RET", b)] + [("ACT", d, "H") for d in DATA]
        ops += [("ACT", b, "MX", "raw_x"), ("ACT", b, "H"), ("ACT", b, "MX", "raw_z")]
    binding = {"x": {"raw": "raw_x", "xor": 0}, "z": {"raw": "raw_z", "xor": 0}}
    return serial_calendar(kind, ops, helpers, binding)


def main(out_path, samples=6, seed=20261112):
    rng = random.Random(seed)
    results = {"seed": seed, "branch_exemplars": [], "repeat_samples": [], "nonexact": []}
    for spec in BRANCHES:
        if "rep" in spec:
            site, kind = spec["rep"]
            w = site_solutions(kind, random.Random(1), 1)[0]
            sol = sol_with(site, kind, w)
        else:
            sol = std_sol()
        cal, bind, spec2 = build_exact(spec, sol)
        r = evaluate(cal, spec2, sol, full_fm1=True, bind=bind)
        r["owner_pre_read_words"] = {"A": spec2.get("a_pre"), "B": spec2.get("b_pre")}
        r["local_words"] = {d: {k: sol[d][k] for k in ("U0", "C", "U1", "U2")} for d in DATA}
        results["branch_exemplars"].append(r)
        print("%-34s legal=%s exact=%s q=%s design_fault=%s fm1=%s" % (
            spec["name"], r["legal"], r["exact"], r["q"], r.get("designated_fault_pass"), r.get("fm1_counts")),
            flush=True)
    # randomized intervening words for the repeated-contact branches
    for spec in [s for s in BRANCHES if "rep" in s]:
        site, kind = spec["rep"]
        ws = site_solutions(kind, rng, samples)
        for w in ws:
            sol = sol_with(site, kind, w)
            cal, bind, spec2 = build_exact(spec, sol)
            r = evaluate(cal, spec2, sol, full_fm1=False, bind=bind)
            results["repeat_samples"].append({"name": spec["name"], "words": w, "exact": r["exact"],
                                              "designated_fault_pass": r.get("designated_fault_pass"),
                                              "recipe": r.get("designated_fault", {}).get("recipe")})
        ok = [x for x in results["repeat_samples"] if x["name"] == spec["name"]]
        print("samples %-30s %d exact=%d recipe_pass=%d" % (spec["name"], len(ok),
              sum(x["exact"] for x in ok), sum(bool(x["designated_fault_pass"]) for x in ok)), flush=True)
    for ne in NONEXACT:
        cal = build_nonexact(ne["build"])
        rep = native.validate(cal)
        bind = find_binding(cal)
        results["nonexact"].append({"name": ne["name"], "claim": ne["claim"], "legal": rep["legal"],
                                    "exact_under_any_fixed_binding": bind is not None,
                                    "pass": rep["legal"] and bind is None})
        print("nonexact %-28s legal=%s exact=%s" % (ne["name"], rep["legal"], bind is not None), flush=True)
    results["all_branch_exemplars_exact_unsafe_and_recipe_pass"] = all(
        r["legal"] and r["exact"] and r.get("designated_fault_pass") and not r.get("sfed")
        for r in results["branch_exemplars"])
    results["all_repeat_samples_recipe_pass"] = all(
        x["exact"] and x["designated_fault_pass"] for x in results["repeat_samples"])
    results["all_nonexact_confirmed"] = all(x["pass"] for x in results["nonexact"])
    json.dump(results, open(out_path, "w"), indent=1, default=str)
    print("BRANCHES_OK", results["all_branch_exemplars_exact_unsafe_and_recipe_pass"],
          "SAMPLES_OK", results["all_repeat_samples_recipe_pass"],
          "NONEXACT_OK", results["all_nonexact_confirmed"])


if __name__ == "__main__":
    main(sys.argv[1])
