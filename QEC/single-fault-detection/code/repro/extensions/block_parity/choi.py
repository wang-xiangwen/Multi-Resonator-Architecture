"""Signed, postselected stabilizer replay on physical and encoded Bell inputs."""

from fractions import Fraction
from itertools import product

import stim


class ChoiCheck:
    def __init__(self, cal):
        self.data = [c["id"] for c in cal["carriers"] if c["role"] == "data"]
        helpers = [c["id"] for c in cal["carriers"] if c["role"] == "helper"]
        w = len(self.data)
        self.w, self.total = w, 2*w + len(helpers)
        n = w // 2
        assert self.data == [f"{b}{i}" for b in "AB" for i in range(1, n+1)]
        self.wire = {c: i for i, c in enumerate(self.data)}
        self.wire.update({c: 2*w + i for i, c in enumerate(helpers)})
        self.checks = [stim.PauliString(s) for s in (
            "X"*n + "_"*n, "Z"*n + "_"*n, "_"*n + "X"*n, "_"*n + "Z"*n,
            ("ZZ" + "_"*(n-2))*2)]
        self.ref_parity = stim.PauliString(w) + self.checks[-1]
        self.records = sorted(cal["records"], key=lambda r: (Fraction(r["end"]), r["id"]))
        self.decoder = [cal["decoding"][key] for key in ("xA", "zA", "xB", "zB", "l")]
        self.code_targets = [self.target((0, 0, 0, 0, p)) for p in (0, 1)]

    def bell(self, total):
        state = stim.TableauSimulator()
        state.set_num_qubits(total)
        for q in range(self.w):
            state.h(q)
            state.cx(q, q+self.w)
        return state

    def target(self, labels):
        state = self.bell(2*self.w)
        for check, bit in zip(self.checks, labels):
            state.postselect_observable(check, desired_value=bool(bit))
        return state.canonical_stabilizers()

    def decode(self, raw):
        return tuple((sum(raw[k] for k in d["raws"]) + d["xor"]) % 2 for d in self.decoder)

    def simulate(self, encoded, fault=None):
        state = self.bell(self.total)
        if encoded:
            for check in self.checks[:4]:
                state.postselect_observable(check, desired_value=False)
        branches = [(state, Fraction(1), {})]
        for r in self.records:
            at_fault = fault is not None and fault[0] == r["id"]
            new = []
            for state, weight, raw in branches:
                paths = [(state, weight, raw)]
                if r["kind"] == "QRCZ":
                    state.cz(self.wire[r["held"]], self.wire[r["local"]])
                elif r["kind"] == "ACT":
                    gate, q = r["decoration"], self.wire[r["carrier"]]
                    if gate == "PREP_X":
                        # All literal witnesses only prepare fresh |0> helpers.
                        assert state.peek_z(q) == 1
                        state.h(q)
                    elif gate == "H":
                        state.h(q)
                    elif gate == "MX":
                        paths = []
                        sign = state.peek_x(q)
                        flip = at_fault and fault[1] is None
                        for bit in (0, 1):
                            p = Fraction(1 + (-1)**bit * sign, 2)
                            if p:
                                projected = state.copy()
                                projected.postselect_x(q, desired_value=bool(bit))
                                paths.append((projected, weight*p, raw | {r["raw_write"]: bit ^ flip}))
                    else:
                        raise ValueError(f"unexpected ACT {gate}")
                elif r["kind"] not in ("IN", "RETURN"):
                    raise ValueError(r["kind"])
                for branch, p, public in paths:
                    if at_fault and fault[1]:
                        for c, axis in fault[1].items():
                            getattr(branch, axis.lower())(self.wire[c])
                    new.append((branch, p, public))
            branches = new
        assert sum(p for _, p, _ in branches) == 1
        return branches

    def physical_branches(self):
        found = {}
        for state, p, raw in self.simulate(False):
            label = self.decode(raw)
            assert label not in found and p == Fraction(1, 32)
            assert all(state.peek_observable_expectation(g) == 1 for g in self.target(label))
            found[label] = dict(raw=raw, weight=str(p), target_stabilizers=2*self.w)
        assert len(found) == 32
        return {"".join(map(str, k)): v for k, v in sorted(found.items())}

    def faults(self):
        for r in self.records:
            sites = (r["held"], r["local"]) if r["kind"] == "QRCZ" else (r["carrier"],)
            for axes in product("IXYZ", repeat=len(sites)):
                terms = {s: a for s, a in zip(sites, axes) if a != "I"}
                if terms:
                    yield r["id"], terms
            if r.get("raw_write"):
                yield r["id"], None

    def encoded_fault(self, fault, nominal):
        by_parity = {}
        for state, p, raw in self.simulate(True, fault):
            sign = state.peek_observable_expectation(self.ref_parity)
            assert sign in (-1, 1) and p == Fraction(1, 2)
            ell = int(sign < 0)
            assert ell not in by_parity
            label = self.decode(raw)
            flips = tuple(sorted(u for u in raw if nominal[ell][u] != raw[u]))
            synd = [state.peek_observable_expectation(g) for g in self.checks[:4]]
            assert all(v in (-1, 1) for v in synd)
            if any(label[:4]):
                result = "RAW"
            elif -1 in synd:
                result = "RESIDUAL"
            elif label[-1] != ell:
                result = "PARITY"
            elif all(state.peek_observable_expectation(g) == 1 for g in self.code_targets[ell]):
                result = "HARMLESS"
            else:
                result = "LOGICAL"
            by_parity[ell] = (result, flips)
        assert set(by_parity) == {0, 1} and by_parity[0] == by_parity[1]
        return by_parity[0]
