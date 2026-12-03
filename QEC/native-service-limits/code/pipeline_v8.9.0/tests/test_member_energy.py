from collections import Counter
from fractions import Fraction
from math import exp

from i1v890 import ideal, injection, installation, pipeline
from i1v890.compiler import CycleCompiler
from i1v890.member_energy import Segment, energy_bounds, entanglement_floor, ideal_segments
from i1v890.pauli import SparsePauli


def test_member_energy_agrees_with_native_t34_tableau():
    member, _ = pipeline.load_t34()
    inst = installation.installation_for(member.n)
    inj = injection.canonical_injection(member, inst)
    durations = pipeline.durations_of(("3/4", 1, "5/4"))
    g = 3
    compiler = CycleCompiler(member, inst, inj, durations, g)
    plan = compiler.groups
    masks = ideal.carrier_masks(member, inj, compiler.R, 0)
    runner = ideal.Runner(inst, inj, member, 0)
    runner.project_all_checks()
    rows = []
    observed = {}
    raw_batches = {}
    pending = []
    chosen = {0, next(i for i, (typ, _) in enumerate(plan) if typ == "Z")}

    def record(time, side="L"):
        observed[time, side] = sum(1 - value for value in runner.check_values().values())

    record(0)
    for meta, ops in compiler.layers(0, 0):
        name = meta["layer"]
        if name == "prep":
            group = meta["group"]
            typ, checks = plan[group]
            rows.append({"group": group, "type": typ, "rows": len(checks), "start": meta["start"],
                         "pass": True, "verticals_per_batch": []})
        if name in ("vertical", "final"):
            record(meta["start"])
        if name in ("route", "vertical") and meta["group"] in chosen:
            pending.extend(sorted((op for op in ops if op[2] in ("ACT", "INT")),
                                  key=lambda op: op[0] + op[1]))
            if name == "vertical":
                raw_batches.setdefault(meta["group"], []).append(pending)
                pending = []
        runner.run(ops, masks=masks)
        if name == "vertical":
            record(meta["end"])
            rows[-1]["verticals_per_batch"].append(len({o[8] for o in ops}))
        if name == "reset":
            rows[-1]["end"] = meta["end"]
            rows[-1]["nu_derived"] = len(rows[-1]["verticals_per_batch"])
            record(meta["end"])
        if name == "final":
            record(meta["end"], "R")

    segments = list(ideal_segments(member, inst, durations, g, rows))
    for segment in segments:
        if segment.kind == "correction_completion":
            assert segment.ideal_end_twice == observed[segment.end, "R"]
        elif segment.kind == "vertical":
            assert segment.ideal_start_twice == observed[segment.start, "L"]
            assert segment.ideal_end_twice == observed[segment.end, "L"]
    for segment in segments:
        if segment.kind != "vertical" or segment.group not in chosen:
            continue
        batches = raw_batches[segment.group]
        raw_max = 0
        for first in range(segment.batch + 1):
            suffix = [op for batch in batches[first:segment.batch + 1] for op in batch]
            for typ, rows in (("X", member.x_checks), ("Z", member.z_checks)):
                for _, support in rows:
                    pauli = SparsePauli({inj.carriers[d]: typ for d in support})
                    for op in reversed(suffix):
                        if op[2] == "INT":
                            pauli.cz(*op[3])
                        else:
                            pauli.gate1(op[3][0], op[5], backward=True)
                    raw_max = max(raw_max, len(pauli.ops))
        assert segment.backward_support_max == raw_max
    assert max(x.ideal_end_twice for x in segments) > 0
    assert all(a.end == b.start for a, b in zip(segments, segments[1:]))
    assert segments[0].start == 0 and segments[-1].end == max(t for t, _ in observed)


def test_quiet_noisy_interval_bounds_exact_exponential_at_each_limit():
    # One weight-1 check has ideal expectation zero; two weight-2 checks are +1.
    segment = Segment(0, 4, "data_quiet", 0, 0, 1, 1, 1, 1, Counter({1: 1}))
    rate = Fraction(1, 10)
    r = energy_bounds(segment, Counter({1: 1, 2: 2}), rate, jump_per_tick=3 * rate, scale=2)
    assert r["start"] == [Fraction(1, 2)] * 2
    exact = 1.5 - exp(-1.6)
    assert r["end"][0] <= exact <= r["end"][1]
    assert r["throughout"][0] <= r["start"][0] <= r["end"][0]
    assert r["end"][1] <= r["throughout"][1]



def test_record_averaged_entanglement_floor_is_outward_and_monotone():
    assert entanglement_floor(0, 100, 9) == 50
    dyadic_energy = Fraction(200, 9 * 1024)
    floor = entanglement_floor(dyadic_energy, 100, 9)
    assert floor == 100 * (Fraction(1, 2) - Fraction(12, 1024))
    assert entanglement_floor(dyadic_energy / 2, 100, 9) >= floor
    assert entanglement_floor(100, 100, 9) == 0
