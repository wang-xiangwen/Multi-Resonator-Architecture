"""Exact ideal energy at pulses and half-INTs of the first matching layer."""
from collections import Counter
from fractions import Fraction
from itertools import combinations, product
from pathlib import Path

from . import pipeline, support
from .canon import require, write_json
from .compiler import CycleCompiler
from .constants import ETA
from .gf2 import rows_to_ints
from .member_energy import ideal_segments, load_verified_cycle
from .member_support import integrated_support_areas, support_envelope, weighted_support

RULE = "ct:first-vertical-energy"


def pure_css_expectation(member):
    """Return expectation on the pure uniform superposition over row(H_X)."""
    pivots = {}
    incident = [0] * member.n
    rows = [coords for _, coords in member.x_checks]
    for i, coords in enumerate(rows):
        for d in coords:
            incident[d] |= 1 << i
    for row in rows_to_ints(rows):
        while row:
            lead = row.bit_length() - 1
            if lead not in pivots:
                pivots[lead] = row
                break
            row ^= pivots[lead]

    def expect(paulis):
        x = z_syndrome = ys = 0
        for d, p in paulis.items():
            if p in ("X", "Y"):
                x ^= 1 << d
            if p in ("Z", "Y"):
                z_syndrome ^= incident[d]
            ys += p == "Y"
        if z_syndrome:
            return 0
        while x:
            row = pivots.get(x.bit_length() - 1)
            if row is None:
                return 0
            x ^= row
        require(ys % 2 == 0, RULE, "nonzero CSS expectation must have even Y parity")
        return (-1)**(ys // 2)

    return expect


def _normalized_macro(ops, start, data):
    carriers = set(c for op in ops for c in op[3])
    require(len(carriers) == 3 and len(carriers & data) == 1, RULE, "a vertical macro needs one DATA and two AUX")
    first_int = next(op for op in ops if op[2] == "INT")
    d, port = first_int[3]
    require(d in data, RULE, "X macro must start with the DATA-to-port exchange")
    top, = carriers - {d, port}
    label = {d: 0, port: 1, top: 2}
    return [(op[0]-start, op[1], op[2], tuple(label[c] for c in op[3]), -1, op[5], (), "", 0)
            for op in ops if op[2] in ("ACT", "INT")]


def _projection(cq):
    values = {}
    for (records, paulis), coeff in cq.terms.items():
        require(not records, RULE, "first vertical layer may not read classical records")
        term = dict(paulis)
        # Input port is |0>, tracked X-syndrome ancilla is |+>.
        if term.get(1, "I") not in ("I", "Z") or term.get(2, "I") not in ("I", "X"):
            continue
        data = term.get(0, "I")
        values[data] = values.get(data, 0) + coeff
    return [(p, v) for p, v in values.items() if v]


def ideal_points(member, inst, inj, dur, g):
    """Calculate first-layer V0 without constructing the full native cycle."""
    compiler = CycleCompiler(member, inst, inj, dur, g)
    for meta, ops in compiler.layers(0, 0, only_groups=[0]):
        if meta["layer"] == "vertical":
            break
    require(meta["type"] == "X" and meta["batch"] == 0, RULE, "expected the first X vertical layer")
    start = meta["start"]
    macros = {}
    for op in ops:
        macros.setdefault(op[8], []).append(op)
    by_data = {c: d for d, c in enumerate(inj.carriers)}
    data = set(by_data)
    template = _normalized_macro(next(iter(macros.values())), start, data)
    touched = set()
    for part in macros.values():
        require(_normalized_macro(part, start, data) == template, RULE, "vertical macros are not synchronized copies")
        touched.update(by_data[c] for op in part for c in op[3] if c in data)

    checks = [(p, coords) for p, rows in (("X", member.x_checks), ("Z", member.z_checks))
              for _, coords in rows if not touched.isdisjoint(coords)]
    expect = pure_css_expectation(member)
    points = {(0, "R"), (meta["end"]-start, "R")}
    for tick, span, kind, *_ in template:
        if kind == "ACT":
            points.update(((tick+span, "L"), (tick+span, "R")))
        else:
            points.update(((tick, "R"), (tick+Fraction(span,2), "R"), (tick+span, "R")))
    output = []
    for tick, side in sorted(points):
        maps = {}
        for pauli in ("X", "Z"):
            cq = support.CQ.of_pauli({0: pauli}, exact=True)
            support.pullback(cq, template, {}, tick, side, 0, "R", dur.ints[1])
            maps[pauli] = _projection(cq)
        energy = Fraction(0)
        for pauli, coords in checks:
            ops = [(d, pauli) for d in coords if d not in touched]
            local_maps = [maps[pauli] for d in coords if d in touched]
            targets = [d for d in coords if d in touched]
            value = Fraction(0)
            for combination in product(*local_maps):
                coefficient = Fraction(1)
                observable = dict(ops)
                for d, (p, c) in zip(targets, combination):
                    coefficient *= c
                    if p != "I":
                        observable[d] = p
                value += coefficient * expect(observable)
            energy += (1-value)/2
        require(0 <= energy <= len(checks), RULE, "ideal check energy outside the affected range")
        output.append({"tick": start+tick, "side": side, "ideal_energy": energy})
    first_int = next(op for op in template if op[2] == "INT")
    local_start, width = first_int[:2]
    preparation = [op[3:6:2] for op in template if op[2] == "ACT" and op[0] + op[1] <= local_start]
    require(preparation == [((1,), "Y_MINUS")] and first_int[3] == (0, 1),
            RULE, "first INT must couple DATA to its independent rotated zero port")
    overlaps = Counter()
    checked_mixed_terms = 0
    for pauli, coords in checks:
        if pauli != "X":
            continue
        overlap = sorted(touched.intersection(coords))
        overlaps[len(overlap)] += 1
        for size in range(1, len(overlap)+1):
            for subset in combinations(overlap, size):
                require(expect({d: ("Y" if d in subset else "X") for d in coords}) == 0,
                        RULE, "first INT expected a vanishing mixed X/Y term")
                checked_mixed_terms += 1
    midpoint = next(p["ideal_energy"] for p in output
                    if p["tick"] == start + local_start + Fraction(width, 2) and p["side"] == "R")
    require(midpoint == sum(Fraction(c, 2)*(1-Fraction(1, 2)**k) for k, c in overlaps.items()),
            RULE, "independent first-INT midpoint formulas disagree")
    return meta, len(touched), len(checks), output, (start+local_start, width, overlaps, checked_mixed_terms)


def run(cycle, out):
    member, inst, inj, dur, g, native, native_groups, hashes = load_verified_cycle(Path(cycle))
    meta, touched, affected, rows, first_int_shape = ideal_points(member, inst, inj, dur, g)
    first = next(s for s in ideal_segments(member, inst, dur, g, native_groups) if s.kind == "vertical")
    require((meta["start"], meta["end"]) == (first.start, first.end)
            and touched == native_groups[0]["verticals_per_batch"][0]
            and rows[-1]["ideal_energy"] == Fraction(first.ideal_end_twice, 2),
            RULE, "first vertical timing or endpoint energy disagrees with the verified cycle")
    areas, _ = integrated_support_areas(member, inst, dur, g, native_groups)
    envelope = support_envelope(member, g, native_groups)
    report = {
        "schema": "i1-v8.9.0-first-vertical-energy-v1", "status": "PASS", "member": member.name,
        "scope": "Exact ideal points for the pure uniform row(H_X) input on the first vertical layer, "
                 "plus rigorous noisy point enclosures.",
        "code_sha256": pipeline.code_fingerprint(), "native_receipt_sha256": hashes["receipt.json"],
        "native_stream_sha256": native["native_stream_sha256"],
        "start_tick": meta["start"], "end_tick": meta["end"], "time_scale": dur.scale,
        "affected_data": touched, "affected_original_checks": affected,
        "energy_cap": ETA*member.n,
    }
    for row in rows:
        t, e = row["tick"], row["ideal_energy"]
        row["profiles"] = []
        for rate in (Fraction(1, 10**18), Fraction(1, 10**16), Fraction(1, 10**14)):
            aux = 2*rate
            p = min(1,3*(rate*member.n+aux*(inst.N-member.n))*t/dur.scale)
            d, a = areas[meta["end"]]
            error = 3*(rate*d+aux*a + affected*weighted_support(envelope,rate,aux)*t)/dur.scale
            lower = max((1-p)*e,e-error)
            upper = min((1-p)*e+p*member.m,e+error)
            require(lower <= upper, RULE, "noisy point enclosures do not overlap")
            row["profiles"].append({"gamma_data": rate, "gamma_aux": aux, "energy": [lower, upper]})
    int_start, int_width, overlaps, n_terms = first_int_shape
    early = []
    for rate in (Fraction(1,10**18), Fraction(1,10**16), Fraction(1,10**14)):
        for denominator in (64,48,32,16):
            fraction = Fraction(1, denominator)
            # sin(pi*f/2) >= sin(3*f/2) >= 3*f/2 - (3*f/2)^3/6.
            y = 3*fraction/2
            loss = (y-y**3/6)**2
            ideal_lower = sum(Fraction(count, 2)*(1-(1-loss)**k) for k,count in overlaps.items())
            t = int_start + fraction*int_width
            p = min(1,3*rate*(member.n+2*(inst.N-member.n))*t/dur.scale)
            lower = (1-p)*ideal_lower
            if lower > report["energy_cap"]:
                early.append({"gamma_data": rate, "gamma_aux": 2*rate, "fraction_of_INT": fraction,
                              "tick": t, "energy_lower_bound": lower})
                break
    report["first_running_int"] = {
        "start_tick": int_start, "duration_ticks": int_width, "overlap_counts": overlaps,
        "vanishing_mixed_XY_terms": n_terms,
        "ideal_formula": "1/2 sum_k overlap_counts[k] (1 - cos(pi*f/2)^(2*k)) for 0 <= f <= 1",
        "certified_early_cap_violations": early,
    }
    report["points"] = rows
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    write_json(out / "receipt.json", report)
    pipeline.write_manifest(out)
    return report

