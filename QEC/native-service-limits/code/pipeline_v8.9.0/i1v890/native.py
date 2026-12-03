"""Independent replay of native histories against mod:native (Table I) and the cycle contract.

This module never calls the compiler.  It reads only the op stream, the
installation incidence, the member's check lists, the injection and the
durations.  It checks: durations by kind; start guards against the committed
location map after all completions at a tied endpoint; protected footprints;
occupancy; record writes before reads; all-local, empty mediators at group and
cycle ends; group/readout/reset/final-layer structure; the contact direction of
every check by forward Pauli propagation; the syndrome character of the final
correction; and the exact duration identity ct:cycle-cost.
"""
from __future__ import annotations

import heapq
from itertools import groupby
from operator import itemgetter
from collections import Counter, defaultdict

from . import gf2
from .canon import SpecError, require
from .pauli import SparsePauli
from .rules import correction_masks, duration_formula, groups_of, record_id, right_inverse_matrix

GATE_DECOS = {"Y_MINUS", "Y_PLUS", "H"}


class NativeReplay:
    """Streaming replay: feed layers (or arbitrary op lists) in time order."""

    def __init__(self, inst, durations, max_errors=20):
        self.inst = inst
        self.mu, self.z, self.a = durations.ints
        self.loc = {}          # carrier -> mediator when resident (absent = local)
        self.occ = {}          # mediator -> carrier
        self.busy = {}         # resource -> end time of the protected operation holding it
        self.pending = []      # heap of (end, seq, op) not yet completed
        self._seq = 0
        self.records = {}      # record id -> completion time
        self.counts = Counter()
        self.errors = []
        self.max_errors = max_errors
        self.last_time = 0
        self._expected = {"ACT": self.a, "IN": self.mu, "OUT": self.mu, "INT": self.z}
        self._home = [int(h) for h in inst.home]
        self._other = [int(o) for o in inst.other]

    def _incident(self, c, med):
        return med == self._home[c] or med == self._other[c]

    def _err(self, rule, message, **detail):
        if len(self.errors) < self.max_errors:
            self.errors.append({"rule": rule, "message": message, **detail})

    def _complete_until(self, time):
        """Commit every completion with end <= time (completions first at a tie)."""
        while self.pending and self.pending[0][0] <= time:
            end, _, op = heapq.heappop(self.pending)
            start, dur, kind, operands, med, deco, reads, write, _ = op
            if kind == "IN":
                self.loc[operands[0]] = med
                self.occ[med] = operands[0]
            elif kind == "OUT":
                self.loc.pop(operands[0], None)
                self.occ.pop(med, None)
            if write:
                if write in self.records:
                    self._err("mod:native", "record written twice", record=write)
                self.records[write] = end
            for res in self._footprint(op):
                if self.busy.get(res) == end:
                    del self.busy[res]

    @staticmethod
    def _footprint(op):
        """Protected resources as ints: carrier c >= 0, mediator b encoded as ~b < 0."""
        kind, operands = op[2], op[3]
        if kind == "ACT":
            return operands
        return operands + (~op[4],)

    def feed(self, ops):
        start_time = itemgetter(0)
        for time, batch in groupby(sorted(ops, key=start_time), key=start_time):
            if time < self.last_time:
                self._err("mod:native", "ops fed out of time order", time=time)
            self._complete_until(time)
            for op in batch:
                self._start(op)
            self.last_time = time

    def _start(self, op):
        start, dur, kind, operands, med, deco, reads, write, _ = op
        expected = self._expected.get(kind)
        if expected is None or dur != expected or dur <= 0:
            self._err("mod:native", "duration does not match the primitive", kind=kind, dur=dur, start=start)
        if kind == "ACT":
            c = operands[0]
            if c in self.loc:
                self._err("mod:native", "ACT guard: carrier must be local", carrier=c, start=start)
        elif kind == "IN":
            c = operands[0]
            if c in self.loc or med in self.occ or not self._incident(c, med):
                self._err("mod:native", "IN guard", carrier=c, mediator=med, start=start)
        elif kind == "OUT":
            c = operands[0]
            if self.loc.get(c) != med:
                self._err("mod:native", "OUT guard: carrier must be resident here", carrier=c, start=start)
        elif kind == "INT":
            x, y = operands
            if not (x != y and self._incident(x, med) and self._incident(y, med) and self.loc.get(x) == med
                    and y not in self.loc):
                self._err("mod:native", "INT guard", x=x, y=y, mediator=med, start=start)
        else:
            self._err("mod:native", "unknown primitive", kind=kind)
        for r in reads:
            done = self.records.get(r)
            if done is None or done > start:
                self._err("mod:native", "record read before its readout completed", record=r, start=start)
        for res in self._footprint(op):
            if res in self.busy:
                self._err("mod:native", "protected footprints overlap",
                          **({"carrier": res} if res >= 0 else {"mediator": ~res}), start=start)
            self.busy[res] = start + dur
        self._seq += 1
        heapq.heappush(self.pending, (start + dur, self._seq, op))
        self.counts[kind] += 1

    def settle(self, time):
        self._complete_until(time)
        self.last_time = max(self.last_time, time)

    def all_local_empty(self):
        return not self.loc and not self.occ and not self.busy


def _gate_forward(paulis, index_of, op):
    """Apply the ideal meaning of a completed native op to tracked Paulis (forward conjugation)."""
    kind, operands, deco = op[2], op[3], op[5]
    if kind == "ACT" and deco in GATE_DECOS:
        c = operands[0]
        for j in list(index_of.get(c, ())):
            paulis[j].gate1(c, deco)
    elif kind == "INT":
        x, y = operands
        js = set(index_of.get(x, ())) | set(index_of.get(y, ()))
        for j in js:
            paulis[j].cz(x, y)
            for c in (x, y):
                if c in paulis[j].ops:
                    index_of[c].add(j)
                else:
                    index_of[c].discard(j)


class ContactTracker:
    """Forward propagation of (prep Pauli on the ancilla) x g_j through one group's native ops.

    At readout the tracked operator must equal the measured single-carrier Pauli with sign +1:
    this certifies the CSS contact direction and that each check touches exactly its support.
    """

    def __init__(self, typ, checks, prep_carriers, data_carrier):
        self.typ = typ
        self.paulis = {}
        self.index_of = defaultdict(set)
        letter = "X" if typ == "X" else "Z"
        for (index, _, supp), prep in zip(checks, prep_carriers):
            ops = {prep: letter}
            for d in supp:
                ops[data_carrier[d]] = letter
            self.paulis[index] = SparsePauli(ops, 1)
            for c in ops:
                self.index_of[c].add(index)

    def apply(self, ops):
        for op in sorted(ops, key=lambda o: o[0] + o[1]):
            _gate_forward(self.paulis, self.index_of, op)

    def finish(self, readout_carrier):
        letter = "X" if self.typ == "X" else "Z"
        bad = []
        for index, p in self.paulis.items():
            want = {readout_carrier[index]: letter}
            if p.ops != want or p.sign != 1:
                bad.append({"check": index, "got": repr(p)})
        return bad


def check_cycle(events, member, inst, injection, durations, g, cycle=0, t0=0, layers=None):
    """Validate one cycle's op list (sorted or not) against the full contract.  Returns a report."""
    ops = sorted(events, key=lambda o: (o[0], o[2] != "ACT"))
    data_carrier = list(injection.carriers)
    data_set = set(data_carrier)
    aux = [c for c in range(inst.N) if c not in data_set]
    groups = groups_of(member, g)
    a = durations.ints[2]
    slot = durations.i((15 * inst.K + 2) * durations.delta_sw + durations.tau_cnot)
    replay = NativeReplay(inst, durations)
    errors = []
    by_start = defaultdict(list)
    for op in ops:
        by_start[op[0]].append(op)
    times = sorted(by_start)
    reads_seen = {}
    t = t0
    nus = []
    pos = 0
    for gi, (typ, checks) in enumerate(groups):
        # preparation layer: ACTs on the first top slots, in group order
        prep = by_start.get(t, [])
        prep_carriers = [inst.top[inst.sites[r]] for r in range(len(checks))]
        want = "PREP_X" if typ == "X" else "PREP_Z"
        if sorted(o[3][0] for o in prep) != sorted(prep_carriers) or any(o[5] != want for o in prep):
            raise SpecError("ct:achievable", "group preparation layer differs from the first top slots", group=gi)
        tracker = ContactTracker(typ, checks, prep_carriers, data_carrier)
        replay.feed(prep)
        replay.settle(t + a)
        # gather everything up to the readout layer: the next layer whose ops are MX/MZ
        body = []
        k = times.index(t) + 1
        readout_time = None
        while k < len(times):
            tt = times[k]
            layer = by_start[tt]
            if any(o[5] in ("MX", "MZ") for o in layer):
                readout_time = tt
                break
            body.extend(layer)
            k += 1
        require(readout_time is not None, "ct:achievable", "group has no readout layer", group=gi)
        for o in body:
            if o[2] == "ACT" and o[5] not in GATE_DECOS:
                raise SpecError("ct:achievable", "only unitary ACTs may run between preparation and readout",
                                group=gi, deco=o[5])
        replay.feed(body)
        replay.settle(readout_time)
        if not replay.all_local_empty():
            errors.append({"rule": "ct:achievable", "message": "group not all-local before readout", "group": gi})
        tracker.apply(body)
        readout = by_start[readout_time]
        letter = "MX" if typ == "X" else "MZ"
        readout_carrier = {}
        for o in readout:
            require(o[5] == letter and o[7], "ct:achievable", "readout layer measures this group's checks", group=gi)
            idx = int(o[7].split(":")[2])
            require(o[7] == record_id(cycle, typ, idx), "ct:achievable", "record label", record=o[7])
            readout_carrier[idx] = o[3][0]
        require(sorted(readout_carrier) == sorted(c[0] for c in checks), "ct:achievable",
                "each check of the group is read exactly once", group=gi)
        bad = tracker.finish(readout_carrier)
        if bad:
            errors.append({"rule": "ct:a2-proof", "message": "contact direction or support mismatch",
                           "group": gi, "first": bad[:3]})
        replay.feed(readout)
        replay.settle(readout_time + a)
        reset = by_start.get(readout_time + a, [])
        if sorted(o[3][0] for o in reset) != aux or any(o[5] != "RESET_Z" for o in reset):
            raise SpecError("ct:achievable", "each group ends with a simultaneous paid reset of all A", group=gi)
        replay.feed(reset)
        end = readout_time + 2 * a
        replay.settle(end)
        if not replay.all_local_empty():
            errors.append({"rule": "ct:achievable", "message": "group end not all-local/empty", "group": gi})
        span = end - t - 3 * a
        if span % slot != 0 or not (1 <= span // slot <= 6):
            errors.append({"rule": "ct:cycle-cost", "message": "group span is not nu_k batch slots plus 3a",
                           "group": gi, "span": span, "slot": slot})
            nus.append(None)
        else:
            nu = span // slot
            degree = max(Counter(d for _, _, s in checks for d in s).values())
            degree = max(degree, max(len(s) for _, _, s in checks))
            if nu < degree:
                errors.append({"rule": "up:routing", "message": "fewer batches than the group degree", "group": gi})
            nus.append(nu)
        t = end
    final = by_start.get(t, [])
    require(sorted(o[3][0] for o in final) == list(range(inst.N)), "ct:achievable",
            "the final layer acts on every carrier simultaneously")
    masks = correction_masks(member, right_inverse_matrix(member), cycle)
    current = {record_id(cycle, typ, idx) for typ, lst in (("X", member.x_checks), ("Z", member.z_checks))
               for idx in range(len(lst))}
    data_index = {c: k for k, c in enumerate(data_carrier)}
    for o in final:
        c = o[3][0]
        if c in data_index:
            require(o[5] == "PAULI", "ct:achievable", "DATA performs its factor of A_s", carrier=c)
            require(set(o[6]) <= current, "ct:achievable", "the correction reads only this cycle's records",
                    carrier=c, reads=sorted(set(o[6]) - current)[:3])
            m = masks[data_index[c]]
            require(set(o[6]) == set(m["x"]) | set(m["z"]), "ct:syndrome-character", "reads match A_s masks")
        else:
            require(o[5] == "RESET_Z", "ct:achievable", "NONDATA resets in the final layer", carrier=c)
    replay.feed(final)
    replay.settle(t + a)
    if not replay.all_local_empty():
        errors.append({"rule": "ct:achievable", "message": "cycle end not all-local/empty"})
    # syndrome character: for every check j the record set flipping g_j is exactly {s_j}
    for typ, lst, pauli in (("X", member.x_checks, "z"), ("Z", member.z_checks, "x")):
        for idx, (_, supp) in enumerate(lst):
            flips = set()
            for d in supp:
                flips.symmetric_difference_update(masks[d][pauli])
            if flips != {record_id(cycle, typ, idx)}:
                errors.append({"rule": "ct:syndrome-character", "check": [typ, idx], "flips": sorted(flips)[:4]})
    errors.extend(replay.errors)
    formula = duration_formula(inst, durations, nus) if None not in nus else None
    T_actual = t + a - t0
    report = {"status": "PASS" if not errors else "FAIL", "errors": errors[:40], "counts": dict(replay.counts),
              "native_ops": sum(replay.counts.values()), "groups": len(groups), "nus": nus,
              "T_actual_int": T_actual}
    if formula is not None:
        report.update({"T_formula": formula["T"], "T_formula_int": durations.i(formula["T"]),
                       "T_le_Tbar_exact": formula["T_le_Tbar_exact"], "Tbar_float": formula["Tbar_float"]})
        if durations.i(formula["T"]) != T_actual:
            report["status"] = "FAIL"
            report["errors"].append({"rule": "ct:cycle-cost", "message": "T differs from the duration identity"})
        if not formula["T_le_Tbar_exact"]:
            report["status"] = "FAIL"
            report["errors"].append({"rule": "ct:duration", "message": "T exceeds Tbar"})
    return report
