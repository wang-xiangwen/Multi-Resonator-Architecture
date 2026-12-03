"""Independent native-gate spot checks on the transition from X to Z groups."""
from collections import Counter
from fractions import Fraction
from pathlib import Path

from . import pipeline, support
from .canon import require, write_json
from .compiler import CycleCompiler
from .member_energy import load_verified_cycle
from .member_support import support_envelope
from .rules import groups_of

RULE = "ct:member-native-support"


def _int_times(ops):
    return sorted({(op[0], op[1]) for op in ops if op[2] == "INT"})


def _between(op_time, fraction):
    start, span = op_time
    return start + fraction * span


def native_window(member, inst, inj, dur, g, native_groups, *, distant=False):
    """Keep the final batch of an X group and the first batch of a Z group."""
    later = next(i for i, row in enumerate(native_groups) if row["type"] == "Z")
    earlier = 0 if distant else later - 1
    left_row, right_row = native_groups[earlier], native_groups[later]
    require(left_row["type"] == "X" and left_row["end"] <= right_row["start"],
            RULE, "expected an X group preceding the selected Z group")
    compiler = CycleCompiler(member, inst, inj, dur, g)

    def actual_layers():
        for group, row in ((earlier, left_row), (later, right_row)):
            for meta, ops in compiler.layers(0, row["start"], only_groups=[group]):
                yield meta, ops
                if meta["layer"] == "reset":
                    break
    last_left_route = None
    layers = []
    left_v = right_v = None
    right_routes = []
    for meta, ops in actual_layers():
        kind = meta["layer"]
        if meta["group"] == earlier and left_v is None:
            if meta.get("batch") != left_row["nu_derived"] - 1:
                continue
            if kind == "route" and ops:
                last_left_route = (meta, [op for op in ops if op[2] in ("ACT", "INT")])
            if kind != "vertical":
                continue
            left_v = meta
            if last_left_route is not None:
                layers.append(last_left_route)
        unitary_and_pulses = [op for op in ops if op[2] in ("ACT", "INT")]
        if unitary_and_pulses:
            layers.append((meta, unitary_and_pulses))
        if meta["group"] == later:
            if kind == "route" and unitary_and_pulses:
                right_routes.append((meta, unitary_and_pulses))
            if kind == "vertical":
                right_v = meta
                break

    require(left_v is not None and right_v is not None and layers
            and left_v["end"] == left_row["end"] - 2 * dur.ints[2]
            and right_v["start"] == right_row["start"] + dur.ints[2] + dur.i(15 * inst.K * dur.delta_sw),
            RULE, "native batch endpoints differ from the replay")
    left_ops = next(ops for meta, ops in layers if meta is left_v)
    right_ops = next(ops for meta, ops in layers if meta is right_v)
    left_ints, right_ints = _int_times(left_ops), _int_times(right_ops)
    require(bool(left_ints and right_ints), RULE, "expected running INTs in the selected batches")
    first = right_ints[0]
    t = _between(first, Fraction(3, 4))
    late = _between(right_ints[-1], Fraction(1, 2))
    left_u = _between(left_ints[-1], Fraction(1, 2))
    probes = [
        {"name": "same_running_int", "t": t, "u": _between(first, Fraction(1, 4)),
         "category": "same_vertical"},
        {"name": "cross_group_partial_ints", "t": late, "u": left_u,
         "category": "earlier_vertical"},
        {"name": "cross_group_readout_and_reset", "t": late, "u": left_v["end"],
         "category": "complete_boundary"},
    ]
    if last_left_route is not None:
        route_ints = _int_times(last_left_route[1])
        probes.append({"name": "cross_group_partial_route", "t": late,
                       "u": _between(route_ints[-1], Fraction(1, 2)), "category": "earlier_route"})
    if right_routes:
        route_ints = _int_times(right_routes[-1][1])
        probes.append({"name": "same_group_partial_route", "t": late,
                       "u": _between(route_ints[-1], Fraction(1, 2)), "category": "earlier_route"})
    return layers, probes, left_ops, right_ops


def checks_to_probe(member, inj, left_ops, right_ops):
    """Choose original rows meeting the terminal batch, plus unaffected controls."""
    data = {carrier: d for d, carrier in enumerate(inj.carriers)}
    left = {data[c] for op in left_ops if op[2] == "INT" for c in op[3] if c in data}
    right = {data[c] for op in right_ops if op[2] == "INT" for c in op[3] if c in data}
    by_type = []
    for typ, rows in (("X", member.x_checks), ("Z", member.z_checks)):
        indexed = [(i, len(right.intersection(s)), len(left.intersection(s))) for i, (_, s) in enumerate(rows)]
        order = sorted(indexed, key=lambda row: (-min(row[1:]), -row[1], -row[2], row[0]))
        selected = [(typ, i) for i, _, _ in order[:3]]
        if any(not a and not b for _, a, b in indexed):
            i = next(i for i, a, b in indexed if not a and not b)
            selected.append((typ, i))
        by_type.extend(selected)
    return list(dict.fromkeys(by_type))


def compressed_bridge(member, inj, g, earlier, later):
    """Exact adjoint of the skipped complete groups on an unread suffix.

    Each such group resets all AUX and applies the dephasing channels of
    its commuting original checks. A Pauli with an odd anticommutation
    against any skipped check is annihilated. Other Pauli terms survive.
    """
    incident = {typ: [[] for _ in inj.carriers] for typ in ("X", "Z")}
    for typ, rows in groups_of(member, g)[earlier + 1:later]:
        for row, _, support in rows:
            for d in support:
                incident[typ][d].append(row)
    data_index = {carrier: d for d, carrier in enumerate(inj.carriers)}

    def pull(cq):
        require(not cq.records(), RULE, "the compressed bridge requires unread intervening groups")

        def adjoint(rec, paulis, coefficient):
            x_parity, z_parity = set(), set()
            retained = {}
            for carrier, p in paulis.items():
                d = data_index.get(carrier)
                if d is None:
                    if p != "Z":
                        return []
                    continue
                retained[carrier] = p
                if p in ("Z", "Y"):
                    x_parity.symmetric_difference_update(incident["X"][d])
                if p in ("X", "Y"):
                    z_parity.symmetric_difference_update(incident["Z"][d])
            return [] if x_parity or z_parity else [(rec, retained, coefficient)]

        cq.map_terms(adjoint)

    return pull


def evaluate_window(member, inj, dur, envelope, layers, probes, checks, *, bridge=None):
    """Pull original rows through real native ACT/INTs, keeping cq branches."""
    by_type = {"X": member.x_checks, "Z": member.z_checks}
    data = set(inj.carriers)
    samples = []
    early_group = layers[0][0]["group"]
    for probe in probes:
        applicable = envelope["nondominated_support_bounds"][probe["category"]]
        u, t = probe["u"], probe["t"]
        portion = [(meta, ops) for meta, ops in layers if meta["start"] <= t and u <= meta["end"]]
        for typ, check in checks:
            obs = {inj.carriers[d]: typ for d in by_type[typ][check][1]}
            cq = support.CQ.of_pauli(obs, exact=True)
            transport = bridge
            for meta, ops in reversed(portion):
                if transport is not None and meta["group"] == early_group:
                    transport(cq)
                    transport = None
                support.pullback(cq, ops, {}, t, "R", u, "R", dur.ints[1])
                if not cq.terms:
                    break
            carriers = cq.support()
            n_data = len(carriers & data)
            n_aux = len(carriers) - n_data
            require(any(n_data <= row["data"] and n_aux <= row["aux"] for row in applicable),
                    RULE, "native pullback exceeds every class-aware support bound",
                    probe=probe["name"], check=(typ, check), data=n_data, aux=n_aux)
            samples.append({**probe, "check": [typ, check], "quantum_support": len(carriers),
                            "data": n_data, "aux": n_aux, "terms": len(cq.terms),
                            "carrier_labels": sorted(carriers),
                            "record_dependence": sorted(cq.records())})
    return samples


def run(cycle, out, *, distant=False):
    member, inst, inj, dur, g, native, native_groups, hashes = load_verified_cycle(Path(cycle))
    envelope = support_envelope(member, g, native_groups)
    layers, probes, left, right = native_window(member, inst, inj, dur, g, native_groups, distant=distant)
    earlier, later = layers[0][0]["group"], layers[-1][0]["group"]
    skipped = later - earlier - 1
    bridge = compressed_bridge(member, inj, g, earlier, later) if skipped else None
    checks = checks_to_probe(member, inj, left, right)
    samples = evaluate_window(member, inj, dur, envelope, layers, probes, checks, bridge=bridge)
    summary = {
        "schema": "i1-v8.9.0-native-cross-support-v1", "status": "PASS", "member": member.name,
        "scope": "Exact rational Pauli pullbacks through sampled native windows, with exact complete-group "
                 "adjoints for the intervening groups. Times are in units of ticks.",
        "earlier_group": earlier, "later_group": later, "complete_groups_compressed": skipped,
        "source_sha256": hashes, "native_stream_sha256": native["native_stream_sha256"],
        "code_sha256": pipeline.code_fingerprint(),
        "time_scale": dur.scale,
        "native_ACT_and_INT_in_retained_window": sum(len(ops) for _, ops in layers),
        "samples_by_probe": Counter(sample["name"] for sample in samples),
        "maximum_observed_quantum_support": max(sample["quantum_support"] for sample in samples),
        "samples": samples,
    }
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    write_json(out / "receipt.json", summary)
    pipeline.write_manifest(out)
    return summary

