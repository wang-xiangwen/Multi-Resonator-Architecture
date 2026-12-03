"""cq backward propagation O_j(t, u) = Phi_0(t, u)^*(g_j) through the ideal native word (ct:backward-support).

A cq observable is a sum of terms (record character, signed Pauli) with complex
coefficients.  Readout adjoints insert the measured Pauli for terms carrying that
record and dephase the others; preparation/reset adjoints keep I/Z (I/X for |+>) and
kill the rest; a record-controlled DATA Pauli multiplies the character by the
records it reads where it anticommutes (ct:one-bit-observable); INTs running at u or
t contribute their exact partial-CZ conjugation.  Supports are quantum carrier sets.
"""
from __future__ import annotations

import itertools
from fractions import Fraction
from functools import lru_cache

import numpy as np

from .pauli import BWD1, CZ_TABLE, LABELS, _M

def _partial(theta, pa, pb):
    U = np.diag([1, 1, 1, np.exp(-1j * theta)])
    O = np.kron(_M[pa], _M[pb])
    O = U.conj().T @ O @ U
    out = []
    for qa, qb in itertools.product(LABELS, LABELS):
        c = np.trace(np.kron(_M[qa], _M[qb]).conj().T @ O) / 4
        if abs(c) > 1e-13:
            out.append((complex(c), qa, qb))
    return out


@lru_cache(maxsize=16)
def _exact_half(pa, pb):
    """The half-CZ phase is -i. Traces are Gaussian integers before division by four."""
    u = np.diag([1, 1, 1, -1j])
    image = u.conj().T @ np.kron(_M[pa], _M[pb]) @ u
    terms = []
    for qa, qb in itertools.product(LABELS, LABELS):
        trace = np.trace(np.kron(_M[qa], _M[qb]).conj().T @ image)
        if trace.imag != 0 or trace.real != int(trace.real):
            raise ArithmeticError("noninteger trace in exact half-CZ table")
        if trace.real:
            terms.append((Fraction(int(trace.real), 4), qa, qb))
    return terms


class CQ:
    def __init__(self, *, exact=False):
        self.exact = exact
        self.terms = {}          # (frozenset records, tuple sorted pauli items) -> coefficient

    @staticmethod
    def of_pauli(ops, *, exact=False):
        cq = CQ(exact=exact)
        cq.terms[(frozenset(), tuple(sorted(ops.items())))] = Fraction(1) if exact else 1.0 + 0j
        return cq

    def _add(self, store, rec, pd, coef):
        key = (frozenset(rec), tuple(sorted((c, p) for c, p in pd.items() if p != "I")))
        store[key] = store.get(key, 0) + coef

    def map_terms(self, fn):
        new = {}
        for (rec, items), coef in self.terms.items():
            for nrec, npd, ncoef in fn(set(rec), dict(items), coef):
                self._add(new, nrec, npd, ncoef)
        self.terms = {k: v for k, v in new.items() if v} if self.exact else {
            k: v for k, v in new.items() if abs(v) > 1e-12}

    def support(self):
        out = set()
        for (_, items) in self.terms:
            out.update(c for c, _ in items)
        return out

    def records(self):
        out = set()
        for (rec, _) in self.terms:
            out |= rec
        return out


def _apply_backward(cq, op, masks, partial_phase=None):
    kind, operands, deco = op[2], op[3], op[5]
    if kind == "INT":
        x, y = operands

        def fn(rec, pd, coef):
            pa, pb = pd.get(x, "I"), pd.get(y, "I")
            if pa == "I" and pb == "I":
                return [(rec, pd, coef)]
            if partial_phase is None or partial_phase == 1:
                sign, qa, qb = CZ_TABLE[(pa, pb)]
                nd = dict(pd)
                nd[x], nd[y] = qa, qb
                return [(rec, nd, coef * sign)]
            if partial_phase == 0:
                return [(rec, pd, coef)]
            if cq.exact:
                if partial_phase != Fraction(1, 2):
                    raise ValueError(f"exact support probes require a half INT, got {partial_phase}")
                expansion = _exact_half(pa, pb)
            else:
                expansion = _partial(np.pi * partial_phase, pa, pb)
            out = []
            for c2, qa, qb in expansion:
                nd = dict(pd)
                nd[x], nd[y] = qa, qb
                out.append((rec, nd, coef * c2))
            return out
        cq.map_terms(fn)
        return
    if kind != "ACT":
        return
    c = operands[0]

    def fn(rec, pd, coef):
        p = pd.get(c, "I")
        if deco in ("Y_PLUS", "Y_MINUS", "H"):
            if p == "I":
                return [(rec, pd, coef)]
            sign, (q,) = BWD1[deco][p]
            nd = dict(pd)
            nd[c] = q
            return [(rec, nd, coef * sign)]
        if deco in ("PREP_Z", "RESET_Z", "PREP_X"):
            keep = ("I", "Z") if deco != "PREP_X" else ("I", "X")
            if p not in keep:
                return []
            nd = dict(pd)
            nd.pop(c, None)
            return [(rec, nd, coef)]
        if deco in ("MX", "MZ"):
            m = "X" if deco == "MX" else "Z"
            anti = p not in ("I", m)
            r = op[7]
            if anti:
                return []
            if r in rec:
                ph, q = (1, "I") if p == m else (1, m)  # p is either I or m here
                nd = dict(pd)
                nd[c] = q
                return [(rec - {r}, nd, coef * ph)]
            return [(rec, pd, coef)]
        if deco == "PAULI":
            mk = masks.get((c, op[8])) or masks[c]
            nrec = set(rec)
            if p in ("Z", "Y"):
                nrec ^= set(mk.get("x", []))
            if p in ("X", "Y"):
                nrec ^= set(mk.get("z", []))
            return [(nrec, pd, coef)]
        raise ValueError(deco)
    cq.map_terms(fn)


def pullback(cq, ops, masks, t, t_side, u, u_side, z):
    """Pull an existing cq operator through one window of native operations."""
    def after(time, ref, ref_side):
        """Is a completion at `time` strictly after the boundary (ref, ref_side)?"""
        return time > ref or (time == ref and ref_side == "L")

    relevant = []
    for op in ops:
        end = op[0] + op[1]
        completes_in = after(end, u, u_side) and not after(end, t, t_side)
        if op[2] == "INT":
            starts_before_t = op[0] < t
            if completes_in and op[0] >= u:
                relevant.append((end, op, None))
            elif completes_in and op[0] < u:
                relevant.append((end, op, (end - u) / z))            # remaining part after u
            elif not after(end, u, u_side) or not starts_before_t:
                continue
            elif op[0] >= u:
                relevant.append((t, op, (t - op[0]) / z))            # running at t, started after u
            else:
                relevant.append((t, op, (t - u) / z))                # spans both u and t
        elif completes_in:
            relevant.append((end, op, None))
    relevant.sort(key=lambda e: e[0], reverse=True)
    active = cq.support()
    records = cq.records()
    for _, op, phase in relevant:
        if active.isdisjoint(op[3]) and (op[5] not in ("MX", "MZ") or op[7] not in records):
            continue
        _apply_backward(cq, op, masks, phase)
        active = cq.support()
        records = cq.records()
    return cq


def backward(ops, masks, observable, t, t_side, u, u_side, z):
    """Pull an observable from (t, side) back to (u, side) through the ideal word."""
    return pullback(CQ.of_pauli(observable), ops, masks, t, t_side, u, u_side, z)


def spot_checks(member, injection, res, masks, z, data_set, top_slots, ports, g, *, all_checks=False):
    """Selected checks and (t, u) pairs on cycle 0 of a compiled policy (D1 item 4)."""
    layers = [m for m in res["layers"] if m.get("cycle", 0) == 0]
    final = next(m for m in layers if m["layer"] == "final")
    T = final["end"]
    checks = {"X0": ("X", 0), "X14": ("X", len(member.x_checks) - 1), "Z0": ("Z", 0)}
    if all_checks:
        checks = {f"{typ}{idx}": (typ, idx)
                  for typ, rows in (("X", member.x_checks), ("Z", member.z_checks))
                  for idx in range(len(rows))}
    out = []
    ops = [o for o in res["ops"] if o[0] < T]
    measurements = {o[7]: o[3][0] for o in ops if o[2] == "ACT" and o[5] in ("MX", "MZ")}
    for name, (typ, idx) in checks.items():
        supp = (member.x_checks if typ == "X" else member.z_checks)[idx][1]
        obs = {injection.carriers[d]: typ for d in supp}
        rec = f"0:{typ}:{idx}"
        group = idx // g + (0 if typ == "X" else -(-len(member.x_checks) // g))
        gl = [m for m in layers if m.get("group") == group]
        readout = next(m for m in gl if m["layer"] == "readout")
        prep = next(m for m in gl if m["layer"] == "prep")
        verts = [m for m in gl if m["layer"] == "vertical"]
        mid = None
        for v in verts:
            cand = [o for o in ops if o[2] == "INT" and v["start"] <= o[0] < v["end"]
                    and (o[3][0] in obs or o[3][1] in obs)]
            if cand:
                mid = min(cand, key=lambda o: o[0])
                vlayer = v
                break
        pairs = [
            ("after final correction <- before final pulse", T, "R", final["start"], "R"),
            ("after final correction <- before own readout", T, "R", readout["start"], "R"),
            ("after final correction <- own group start", T, "R", prep["start"], "L"),
            ("after final correction <- cycle start", T, "R", 0, "L"),
            ("own readout, right side <- left side", readout["end"], "R", readout["end"], "L"),
            ("own readout end <- own group start", readout["end"], "R", prep["start"], "L"),
        ]
        if mid is not None:
            pairs += [
                ("inside partial vertical layer (INT at z/3) <- layer start", mid[0] + z / 3, "L", vlayer["start"], "L"),
                ("own readout end <- inside earlier partial vertical layer", readout["end"], "R", mid[0] + z / 3, "L"),
            ]
        for label, t, ts, u, us in pairs:
            cq = backward(ops, masks, obs, t, ts, u, us, z)
            supp_set = cq.support()
            recs = cq.records()
            comp = {"data": len(supp_set & data_set), "top_slots": len(supp_set & top_slots),
                    "ports": len(supp_set & ports), "other": len(supp_set - data_set - top_slots - ports)}
            row = {"check": name, "pair": label, "t": t, "t_side": ts, "u": u, "u_side": us,
                   "terms": len(cq.terms), "quantum_support": len(supp_set), "composition": comp,
                   "record_dependence": sorted(recs)}
            if label.startswith("after final correction <- before final pulse"):
                expect = {(frozenset({rec}), tuple(sorted(obs.items()))): 1}
                row["single_bit_character"] = (len(cq.terms) == 1 and
                                               all(abs(v - 1) < 1e-12 for v in cq.terms.values()) and
                                               set(cq.terms) == set(expect))
            if label.endswith("before own readout"):
                (k, v), = cq.terms.items() if len(cq.terms) == 1 else ((None, None),)
                measured = measurements[rec]
                want = {**obs, measured: typ}
                row["readout_insertion"] = (measured not in data_set and k is not None
                                            and not k[0] and dict(k[1]) == want and abs(v - 1) < 1e-12)
            if label.endswith("own group start") and label.startswith("after final"):
                row["constant_one"] = (len(cq.terms) == 1 and list(cq.terms)[0] == (frozenset(), ())
                                       and abs(list(cq.terms.values())[0] - 1) < 1e-12)
            out.append(row)
    return out
