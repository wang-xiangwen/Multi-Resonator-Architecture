"""Compare the labelled, weighted Choi branches of each steady slot."""

from fractions import Fraction
from itertools import product

import stim

from steady_check import _ordered_events, legality


RAW_PAIRS = tuple(product((0, 1), repeat=2))


def intra_cuts(w):
    errs = []
    nonlocal_kinds = lambda r_: not (r_['kind'] in ('MX', 'PX') and r_['qubits'][0] in ('A', 'B'))
    for s in range(w.G - 1):
        end_s = max(r_['start'] + r_['dur'] for r_ in w.records if r_['group'] == s and nonlocal_kinds(r_))
        st_n = min(r_['start'] for r_ in w.records if r_['group'] == s + 1 and nonlocal_kinds(r_))
        if st_n < end_s - 1e-9:
            errs.append(f'no common cut between slots {s},{s+1}: {st_n} < {end_s}')
    return errs


def reads_before_reuse(w, rounds=3):
    """every MX of helper h ends before the next non-MX record touching h starts."""
    errs = []
    ev = []
    for k in range(rounds):
        for r_ in w.records:
            ev.append((r_['start'] + k * w.P, r_['start'] + k * w.P + r_['dur'], r_))
    for hname in ('A', 'B'):
        lst = sorted([e for e in ev if hname in e[2]['qubits']], key=lambda t: t[0])
        for a_, b_ in zip(lst, lst[1:]):
            if a_[2]['kind'] == 'MX' and b_[0] < a_[1] - 1e-9:
                errs.append(f'{hname}: read ends {a_[1]} after next use {b_[0]}')
    return errs


def bell_input(width, helpers):
    sim = stim.TableauSimulator()
    ref = width + len(helpers)
    sim.set_num_qubits(ref + width)
    for data in range(width):
        sim.h(ref + data)
        sim.cx(ref + data, data)
    for index, raw in enumerate(helpers, start=width):
        sim.h(index)
        if raw:
            sim.z(index)
    return sim


def actual_branch(calendar, records, previous, raw):
    sim = bell_input(calendar.n, previous)
    probability = Fraction(1)
    for record in records:
        kind = record["kind"]
        qubits = [calendar.qidx(q) for q in record["qubits"]]
        if kind == "CZ":
            sim.cz(*qubits)
        elif kind == "H":
            sim.h(*qubits)
        elif kind == "MX":
            q, = qubits
            bit = raw[q - calendar.n]
            sign = sim.peek_x(q)
            if sign == 0:
                probability /= 2
            elif (sign == -1) != bit:
                return Fraction(0), []
            sim.postselect_x(q, desired_value=bool(bit))
        elif kind not in ("IN", "RET"):
            raise ValueError(f"Unknown record in the ideal slot: {kind}")
    return probability, sim.canonical_stabilizers()


def ideal_branch(width, slot, previous, raw):
    sim = bell_input(width, raw)
    # The Z owner is A in slot 0 and B in slot 1. For each helper the
    # syndrome is its current raw XOR the preceding raw on the same carrier.
    for axis, helper in (("Z", slot), ("X", 1 - slot)):
        check = stim.PauliString(axis * width + "_" * (width + len(raw)))
        sim.postselect_observable(check, desired_value=bool(raw[helper] ^ previous[helper]))
    return Fraction(1, 4), sim.canonical_stabilizers()


def check_choi(calendar):
    errors, _ = legality(calendar, rounds=4)
    errors += intra_cuts(calendar) + reads_before_reuse(calendar)
    if errors:
        raise ValueError(f"Illegal dated calendar: {errors}")
    events = [record for _, _, _, _, record in _ordered_events(calendar, rounds=1)]
    counts = []
    for slot in range(calendar.G):
        records = [r for r in events if r["group"] == slot]
        reads = sorted((r["qubits"][0], r["name"]) for r in records if r["kind"] == "MX")
        if reads != [("A", f"u{slot}"), ("B", f"v{slot}")]:
            raise ValueError(f"Unexpected raw record labels in slot {slot}: {reads}")
        no_hh = [r for r in records if not (r["kind"] == "CZ" and set(r["qubits"]) == {"A", "B"})]
        if len(records) != len(no_hh) + 1:
            raise ValueError(f"Expected one helper-helper CZ in slot {slot}")
        rejected_without_hh = False
        for previous, raw in product(RAW_PAIRS, repeat=2):
            ideal = ideal_branch(calendar.n, slot, previous, raw)
            if actual_branch(calendar, records, previous, raw) != ideal:
                raise ValueError(f"Choi mismatch for slot {slot}, previous={previous}, raw={raw}")
            if not rejected_without_hh:
                rejected_without_hh = actual_branch(calendar, no_hh, previous, raw) != ideal
        if not rejected_without_hh:
            raise ValueError(f"Removing the helper-helper CZ passed in slot {slot}")
        counts.append({"slot": slot, "weighted_labelled_branches": 16, "omitted_hh_rejected": True})
    return counts
