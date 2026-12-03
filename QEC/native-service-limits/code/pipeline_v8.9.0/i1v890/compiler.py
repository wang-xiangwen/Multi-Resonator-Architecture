"""The charged native cycle word at iota_star (ct:achievable, ct:a2-proof, up:proofs).

Per group: a preparation ACT layer on the first top slots, nu matching batches
(each: 3K synchronized odd-even routing rounds of complete coarse exchanges with
idle rounds kept, then one layer of complete vertical macros), a readout layer,
and a paid reset of all A = C minus D.  After the last group one final paid layer:
each DATA carrier applies its factor of A_s (controlled by this cycle's records),
every other carrier resets.  Times are integers in units 1/scale.
"""
from __future__ import annotations

from .canon import require
from .routing import konig_colour, route_permutation
from .rules import (Durations, correction_masks, duration_formula, groups_of, record_id,
                    right_inverse_matrix)

EVENT_SCHEMA = "i1-v8.9.0-native-events-v1"
ACT_DECORATIONS = ("Y_MINUS", "Y_PLUS", "H", "PREP_X", "PREP_Z", "MX", "MZ", "RESET_Z", "PAULI")


class CycleCompiler:
    """Emits the native word layer by layer.  Ops: (start, dur, kind, operands, mediator, deco, reads, write, macro)."""

    def __init__(self, member, inst, injection, durations, g):
        self.member, self.inst, self.dur, self.g = member, inst, durations, g
        n = member.n
        require(list(injection.carriers) == [inst.bottom[inst.sites[k]] for k in range(n)], "ct:code-summary",
                "the cycle word is compiled at iota_star only")
        self.data_carrier = list(injection.carriers)
        self.site_of_data = {k: inst.sites[k] for k in range(n)}
        self.data_set = set(self.data_carrier)
        self.aux = [c for c in range(inst.N) if c not in self.data_set]
        self.mu, self.z, self.a = durations.ints
        self.dsw = durations.i(durations.delta_sw)
        self.tcn = durations.i(durations.tau_cnot)
        self.R = right_inverse_matrix(member)
        self.groups = groups_of(member, g)
        self.macro = 0
        self.med = {}

    def m(self, kind, site):
        key = (kind,) + tuple(site)
        if key not in self.med:
            self.med[key] = self.inst.mediator(key)
        return self.med[key]

    # ------------------------------------------------------------ words
    def _swap(self, ops, t, x, y, r):
        """Seven-row closed SWAP (Lemma up:swap)."""
        mu, z, a, mac = self.mu, self.z, self.a, self.macro
        ops.append((t, a, "ACT", (y,), -1, "Y_MINUS", (), "", mac)); t += a
        ops += [(t, mu, "IN", (x,), r, "", (), "", mac), (t + mu, z, "INT", (x, y), r, "", (), "", mac),
                (t + mu + z, mu, "OUT", (x,), r, "", (), "", mac)]; t += 2 * mu + z
        ops += [(t, a, "ACT", (y,), -1, "Y_PLUS", (), "", mac), (t, a, "ACT", (x,), -1, "Y_MINUS", (), "", mac)]; t += a
        ops += [(t, mu, "IN", (y,), r, "", (), "", mac), (t + mu, z, "INT", (y, x), r, "", (), "", mac),
                (t + mu + z, mu, "OUT", (y,), r, "", (), "", mac)]; t += 2 * mu + z
        ops += [(t, a, "ACT", (x,), -1, "Y_PLUS", (), "", mac), (t, a, "ACT", (y,), -1, "Y_MINUS", (), "", mac)]; t += a
        ops += [(t, mu, "IN", (x,), r, "", (), "", mac), (t + mu, z, "INT", (x, y), r, "", (), "", mac),
                (t + mu + z, mu, "OUT", (x,), r, "", (), "", mac)]; t += 2 * mu + z
        ops.append((t, a, "ACT", (y,), -1, "Y_PLUS", (), "", mac)); t += a
        return t

    def _cnot(self, ops, t, ctrl, tgt, r):
        """H_t, IN(c), INT(c,t), OUT(c), H_t (up:primitives)."""
        mu, z, a, mac = self.mu, self.z, self.a, self.macro
        ops.append((t, a, "ACT", (tgt,), -1, "H", (), "", mac)); t += a
        ops += [(t, mu, "IN", (ctrl,), r, "", (), "", mac), (t + mu, z, "INT", (ctrl, tgt), r, "", (), "", mac),
                (t + mu + z, mu, "OUT", (ctrl,), r, "", (), "", mac)]; t += 2 * mu + z
        ops.append((t, a, "ACT", (tgt,), -1, "H", (), "", mac)); t += a
        return t

    # ----------------------------------------------------------- layers
    def layers(self, cycle, t0, only_groups=None):
        """Yield (meta, ops) for every layer of one cycle starting at integer time t0."""
        inst, member = self.inst, self.member
        K, sites, top, ports, bridges = inst.K, inst.sites, inst.top, inst.ports, inst.bridges
        a = self.a
        t = t0
        content = {c: ("T", c) for c in range(inst.N)}
        own = dict(content)
        for k, c in enumerate(self.data_carrier):
            content[c] = ("D", k)
            own[c] = ("D", k)
        group_list = list(enumerate(self.groups))
        if only_groups is not None:
            group_list = [group_list[k] for k in only_groups]
        for gi, (typ, rows) in group_list:
            gstart = t
            pos = {}
            ops = []
            for r, (index, _, _) in enumerate(rows):
                s = sites[r]
                pos[("A", index)] = s
                content[top[s]] = ("A", index)
                ops.append((t, a, "ACT", (top[s],), -1, "PREP_X" if typ == "X" else "PREP_Z", (), "", self.macro))
            self.macro += 1
            yield {"layer": "prep", "group": gi, "type": typ, "start": t, "end": t + a}, ops
            t += a
            edges = [(index, d) for index, _, supp in rows for d in supp]
            colour, degree = konig_colour(edges)
            require(degree <= 6, "ct:a2-proof", "group Tanner graph has maximum degree at most six")
            nu = 1 + max(colour.values())
            for beta in range(nu):
                batch = [(index, d) for (index, d), c in colour.items() if c == beta]
                dest, used = {}, set()
                for index, d in batch:
                    src, tgt = pos[("A", index)], self.site_of_data[d]
                    require(tgt not in used, "ct:a2-proof", "a matching places distinct ancillas")
                    dest[src] = tgt
                    used.add(tgt)
                for s in sites:
                    if s not in dest and s not in used:
                        dest[s] = s
                        used.add(s)
                rem_src = [s for s in sites if s not in dest]
                rem_tgt = [s for s in sites if s not in used]
                for s1, s2 in zip(rem_src, rem_tgt):
                    dest[s1] = s2
                rounds = route_permutation(K, dest)
                require(len(rounds) == 3 * K, "ct:a2-proof", "three blocks of K odd-even rounds")
                for rn, rd in enumerate(rounds):
                    ops = []
                    for (A, Bs) in rd:
                        x, y, pB, ce = top[A], top[Bs], ports[Bs], bridges[(A, Bs)]
                        uA, uB, vB = self.m("u", A), self.m("u", Bs), self.m("v", Bs)
                        tt = t
                        for (p_, q_, r_) in ((y, pB, uB), (x, ce, uA), (ce, pB, vB), (x, ce, uA), (y, pB, uB)):
                            tt = self._swap(ops, tt, p_, q_, r_)
                            content[p_], content[q_] = content[q_], content[p_]
                        require(tt == t + 5 * self.dsw, "up:coarse-exchange", "coarse exchange lasts 5 delta_sw")
                        require(content[pB] == own[pB] and content[ce] == own[ce], "up:coarse-exchange",
                                "ports restored")
                        self.macro += 1
                    yield {"layer": "route", "group": gi, "type": typ, "batch": beta, "round": rn,
                           "start": t, "end": t + 5 * self.dsw, "exchanges": len(rd)}, ops
                    t += 5 * self.dsw
                pos = {content[top[s]]: s for s in sites if content[top[s]][0] == "A"}
                ops = []
                for index, d in batch:
                    s = self.site_of_data[d]
                    x, dd, p = top[s], self.data_carrier[d], ports[s]
                    require(content[x] == ("A", index), "ct:a2-proof", "ancilla arrived above its data partner")
                    us, vs = self.m("u", s), self.m("v", s)
                    tt = self._swap(ops, t, dd, p, vs)
                    tt = self._cnot(ops, tt, x, p, us) if typ == "X" else self._cnot(ops, tt, p, x, us)
                    tt = self._swap(ops, tt, dd, p, vs)
                    require(tt == t + 2 * self.dsw + self.tcn, "up:vertical", "vertical macro duration")
                    self.macro += 1
                yield {"layer": "vertical", "group": gi, "type": typ, "batch": beta, "start": t,
                       "end": t + 2 * self.dsw + self.tcn, "macros": len(batch)}, ops
                t += 2 * self.dsw + self.tcn
            ops = []
            for (tag, index), s in sorted(pos.items(), key=lambda kv: kv[0][1]):
                ops.append((t, a, "ACT", (top[s],), -1, "MX" if typ == "X" else "MZ", (),
                            record_id(cycle, typ, index), self.macro))
            self.macro += 1
            yield {"layer": "readout", "group": gi, "type": typ, "start": t, "end": t + a}, ops
            t += a
            ops = [(t, a, "ACT", (c,), -1, "RESET_Z", (), "", self.macro) for c in self.aux]
            self.macro += 1
            yield {"layer": "reset", "group": gi, "type": typ, "start": t, "end": t + a, "nu": nu,
                   "group_start": gstart}, ops
            t += a
            for c in self.aux:
                content[c] = own[c]
        masks = correction_masks(member, self.R, cycle)
        data_index = {c: k for k, c in enumerate(self.data_carrier)}
        ops = []
        for c in range(inst.N):
            if c in data_index:
                d = data_index[c]
                reads = tuple(sorted(set(masks[d]["x"]) | set(masks[d]["z"])))
                ops.append((t, a, "ACT", (c,), -1, "PAULI", reads, "", self.macro))
            else:
                ops.append((t, a, "ACT", (c,), -1, "RESET_Z", (), "", self.macro))
        self.macro += 1
        yield {"layer": "final", "start": t, "end": t + a, "masks": masks}, ops


def compile_cycle(member, inst, injection, durations, g, cycles=1, horizon=None, keep_ops=True):
    """Materialize cycles back to back from time zero, then idle to the horizon (ct:achievable)."""
    comp = CycleCompiler(member, inst, injection, durations, g)
    layers, ops, masks = [], [], {}
    t = 0
    starts = []
    for cycle in range(cycles):
        starts.append(t)
        for meta, layer_ops in comp.layers(cycle, t):
            meta = dict(meta)
            if meta["layer"] == "final":
                masks[cycle] = meta.pop("masks")
            meta["cycle"] = cycle
            layers.append(meta)
            if keep_ops:
                ops.extend(layer_ops)
            t = meta["end"]
    T_cycle = (t // cycles) if cycles else None
    return {"compiler": comp, "layers": layers, "ops": ops, "masks": masks, "cycle_starts": starts,
            "end": t, "T_int": T_cycle}
