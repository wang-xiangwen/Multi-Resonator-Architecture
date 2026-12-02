"""FM1 enumeration and exact SFED classification (R1 independent replay).

FM1 (selected_fault_safety.tex, sf:definition): exactly one of
  * a nonidentity one-carrier Pauli after an ACT, IN or RETURN record,
  * one of the fifteen nonidentity two-carrier Paulis after a QRCZ record,
    on its ordered (held, local) operands,
  * a flip of one individual measurement raw.
A Pauli after MX/MZ acts on the retained measured carrier after the
measurement channel and its write; a raw flip is a separate alternative.

SFED (sf:accepted-cp): on code inputs (with arbitrary reference), a raw
different from r0 is detected; on raw r0 a nonzero residual syndrome is
credited to one subsequent ideal syndrome test; the remaining accepted
map P I^f_{r0}(.) P must equal p_f * id on the code.  Exactly: every
refinement K of label r0 must satisfy P K P = c P.
"""
from fractions import Fraction as Fr
from itertools import product, combinations
import numpy as np

from quantum import simulate, target_pi4, proportional, is_zero, pauli_matrix

PAULIS = ("I", "X", "Y", "Z")


def enumerate_fm1(cal):
    out = []
    for r in cal["records"]:
        k = r["kind"]
        if k in ("ACT", "IN", "RETURN"):
            for p in ("X", "Y", "Z"):
                out.append({"record": r["id"], "kind": k, "type": "PAULI",
                            "paulis": {r["carrier"]: p}})
            if k == "ACT" and r["decoration"] in ("MX", "MZ"):
                out.append({"record": r["id"], "kind": k, "type": "RAWFLIP", "paulis": {}})
        elif k == "QRCZ":
            for ph, pl in product(PAULIS, PAULIS):
                if ph == "I" and pl == "I":
                    continue
                ps = {}
                if ph != "I":
                    ps[r["held"]] = ph
                if pl != "I":
                    ps[r["local"]] = pl
                out.append({"record": r["id"], "kind": k, "type": "PAULI", "paulis": ps,
                            "ordered": [r["held"] + ":" + ph, r["local"] + ":" + pl]})
    return out


def fault_tuple(f):
    if f["type"] == "RAWFLIP":
        return ("RAWFLIP", f["record"])
    return ("PAULI", f["record"], f["paulis"])


def identify_pauli(n, Br, Bi, P4):
    """Find X^mx Z^mz with B proportional to (X^mx Z^mz) P4, ascending support weight."""
    for w in range(0, n + 1):
        for sup in combinations(range(n), w):
            for kinds in product(("X", "Y", "Z"), repeat=w):
                mx = [0] * n
                mz = [0] * n
                for s, kd in zip(sup, kinds):
                    if kd in ("X", "Y"):
                        mx[s] = 1
                    if kd in ("Z", "Y"):
                        mz[s] = 1
                E = pauli_matrix(n, mx, mz)
                ok, _ = proportional(Br, Bi, E @ P4)
                if ok:
                    s = "".join("I" if not (mx[k] or mz[k]) else
                                ("Y" if mx[k] and mz[k] else ("X" if mx[k] else "Z"))
                                for k in range(n))
                    return s, mx, mz
    return None, None, None


def classify(cal, f, P4=None, expect_logical=None):
    n = sum(1 for c in cal["carriers"] if c["role"] == "data")
    if P4 is None:
        P4 = target_pi4(n, 0, 0)
    refs = simulate(cal, fault_tuple(f))
    r0 = (0, 0)
    code_labels = set()
    syn = set()
    r0_nonzero = False
    r0_accept_nonzero = False
    logical = False
    pf = Fr(0)
    logical_witness = None
    for r in refs:
        Ar, Ai = r["re"] @ P4, r["im"] @ P4
        if not (Ar.any() or Ai.any()):
            continue
        code_labels.add(r["label"])
        for sx, sz in product((0, 1), repeat=2):
            S4 = target_pi4(n, sx, sz)
            if (S4 @ Ar).any() or (S4 @ Ai).any():
                syn.add((r["label"], (sx, sz)))
        if r["label"] != r0:
            continue
        r0_nonzero = True
        Br, Bi = P4 @ Ar, P4 @ Ai
        if not (Br.any() or Bi.any()):
            continue
        r0_accept_nonzero = True
        ok, (cr, ci, tpq) = proportional(Br, Bi, P4)
        if ok:
            pf += Fr(cr * cr + ci * ci, 16 * tpq * tpq * (2 ** r["e"]))
        else:
            logical = True
            if logical_witness is None:
                logical_witness = (Br, Bi)
    if logical:
        cls = "LOGICAL"
    elif not r0_nonzero:
        cls = "RAW"
    elif not r0_accept_nonzero:
        cls = "RESIDUAL"
    else:
        cls = "HARMLESS"
    out = {"class": cls, "code_input_labels": sorted("%d%d" % l for l in code_labels),
           "label_syndrome_pairs": sorted("%d%d/%d%d" % (l + s) for l, s in syn),
           "mixed_raw": len(code_labels) > 1,
           "mixed_syndrome_on_r0": len({s for l, s in syn if l == r0}) > 1,
           "accepted_weight_p_f": str(pf) if cls == "HARMLESS" else ("0" if cls != "LOGICAL" else None)}
    if expect_logical is not None:
        # direct test: every accepted r0 refinement is proportional to E*P for the given E
        mx = [1 if ch in "XY" else 0 for ch in expect_logical]
        mz = [1 if ch in "ZY" else 0 for ch in expect_logical]
        E4 = pauli_matrix(n, mx, mz) @ P4
        allm = True
        anym = False
        for r in refs:
            if r["label"] != r0:
                continue
            Br, Bi = P4 @ (r["re"] @ P4), P4 @ (r["im"] @ P4)
            if not (Br.any() or Bi.any()):
                continue
            anym = True
            allm &= proportional(Br, Bi, E4)[0]
        out_expect = bool(allm and anym)
    if logical:
        s, mx, mz = identify_pauli(n, logical_witness[0], logical_witness[1], P4)
        out["accepted_logical"] = s
        if s is not None:
            # nontriviality: E commutes with both checks and E*P4 is not proportional to P4
            commX = sum(mz) % 2 == 0
            commZ = sum(mx) % 2 == 0
            E = pauli_matrix(n, mx, mz)
            nontriv = not proportional(E @ P4, np.zeros_like(P4), P4)[0]
            out["logical_commutes_with_checks"] = bool(commX and commZ)
            out["logical_nontrivial_on_code"] = bool(nontriv)
    if expect_logical is not None:
        out["accepted_map_equals_expected_logical"] = out_expect
    return out
