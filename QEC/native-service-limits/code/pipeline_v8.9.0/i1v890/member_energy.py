"""Rigorous check-energy intervals on a verified finite native cycle.

Complete ideal vertical macros are the named syndrome CNOTs, and completed
routing is a permutation of AUX labels (up:vertical, up:instrument). At a
batch boundary an opposite CSS check has zero expectation iff at least one
ancilla has odd overlap with its partial set of contacts. Otherwise it is
the original check on the encoded input and its expectation is +1.
"""
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
from pathlib import Path

from . import certificate, injection, installation, partition, pipeline
from .canon import file_sha256, read_json, require, write_json
from .constants import ETA, ROW_MULTIPLICITY
from .fullcycle import STREAM_SCHEMA
from .idle_energy import quiet_bounds
from .member_support import contact_batches, integrated_support_areas, support_envelope, weighted_support
from .stock import binary_entropy_upper, corrected_stock_interval, pure_cut_stock
from .rules import groups_of, record_id

RULE = "ct:member-energy"


@dataclass(frozen=True)
class Segment:
    start: int
    end: int
    kind: str
    group: int | None
    batch: int | None
    ideal_lower_twice: int
    ideal_upper_twice: int
    ideal_start_twice: int
    ideal_end_twice: int
    zero_expectation_weights: Counter | None = None
    backward_support_max: int | None = None
    backward_boundary_pairs: int = 0
    affected_checks: int = 0


def _quiet(start, end, group, batch, odd_weights):
    twice_energy = sum(odd_weights.values())
    return Segment(start, end, "data_quiet", group, batch, twice_energy, twice_energy,
                   twice_energy, twice_energy, odd_weights)


def ideal_segments(member, inst, durations, g, native_groups):
    """Recover the ideal segment energies from checked batch counts and timings."""
    checks = {"X": member.x_checks, "Z": member.z_checks}
    incident = {typ: [[] for _ in range(member.n)] for typ in checks}
    weights = {typ: [len(support) for _, support in rows] for typ, rows in checks.items()}
    for typ, rows in checks.items():
        for i, (_, support) in enumerate(rows):
            for d in support:
                incident[typ][d].append(i)

    max_weight = max(max(row_weights) for row_weights in weights.values())
    groups = groups_of(member, g)
    require(len(native_groups) == len(groups), RULE, "a complete group table is required")
    a = durations.ints[2]
    route_time = durations.i(15 * inst.K * durations.delta_sw)
    vertical_time = durations.i(2 * durations.delta_sw + durations.tau_cnot)
    cursor = 0

    for group, ((typ, rows), native) in enumerate(zip(groups, native_groups)):
        batches = contact_batches(rows)
        require(native["group"] == group and native["type"] == typ and native["rows"] == len(rows)
                and native["start"] == cursor and native["pass"]
                and native["nu_derived"] == len(batches)
                and native["verticals_per_batch"] == [len(b) for b in batches],
                RULE, "group receipt does not match the compiled batch plan", group=group)

        other = "Z" if typ == "X" else "X"
        odd_ancillas = {}
        snapshots = [odd_ancillas.copy()]
        odd_weights = Counter()
        first_row = rows[0][0]
        gap_start = cursor
        cursor += a  # helper preparation is quiet on DATA
        for beta, batch in enumerate(batches):
            start = cursor + route_time
            end = start + vertical_time
            yield _quiet(gap_start, start, group, beta, odd_weights)
            touched = {t: {i for _, d in batch for i in incident[t][d]} for t in checks}
            before = len(odd_ancillas)
            unaffected = before - sum(i in odd_ancillas for i in touched[other])

            # The mask identifies exactly which tracked ancillas appear in the pullback.
            for measured, d in batch:
                bit = 1 << (measured - first_row)
                for i in incident[other][d]:
                    mask = odd_ancillas.get(i, 0) ^ bit
                    if mask:
                        odd_ancillas[i] = mask
                    else:
                        odd_ancillas.pop(i, None)
            odd_weights = Counter(weights[other][i] for i in odd_ancillas)
            support_max = max_weight
            for earlier in snapshots:
                for i in earlier.keys() | odd_ancillas.keys():
                    relative_mask = earlier.get(i, 0) ^ odd_ancillas.get(i, 0)
                    support_max = max(support_max, weights[other][i] + relative_mask.bit_count())
            affected = sum(map(len, touched.values()))
            yield Segment(start, end, "vertical", group, beta, unaffected, unaffected + 2 * affected,
                          before, len(odd_ancillas), backward_support_max=support_max,
                          backward_boundary_pairs=len(snapshots), affected_checks=affected)
            snapshots.append(odd_ancillas.copy())
            cursor = gap_start = end
        require(not odd_ancillas, RULE, "completed group did not preserve the code sector", group=group)
        cursor += 2 * a  # helper readout and reset
        require(native["end"] == cursor, RULE, "group end does not match the native timeline", group=group)
        yield _quiet(gap_start, cursor, group, None, odd_weights)

    yield _quiet(cursor, cursor + a, None, None, Counter())
    yield Segment(cursor + a, cursor + a, "correction_completion", None, None, 0, 0, 0, 0)


def energy_bounds(segment, weights, data_rate, jump_per_tick, scale):
    """Return all-time and endpoint intervals for the exact noisy dynamics.

    Couple the actual evolution to its no-jump branch, whose weight is at
    least 1 - min(1, Lambda). During a DATA-quiet segment each check's
    expectation decays exactly by exp(-4 gamma_D w dt). The remaining
    fraction of the incoming ensemble may have any check expectation in
    [-1,1]. Rational outward bounds on the exponentials suffice.
    """
    m = sum(weights.values())
    ideal_min = Fraction(segment.ideal_lower_twice, 2)
    ideal_max = Fraction(segment.ideal_upper_twice, 2)
    start_energy = Fraction(segment.ideal_start_twice, 2)
    end_energy = Fraction(segment.ideal_end_twice, 2)
    p_start = min(1, jump_per_tick * segment.start)
    p_end = min(1, jump_per_tick * segment.end)

    if segment.kind == "data_quiet":
        dt = Fraction(segment.end - segment.start, scale)
        lo, hi = quiet_bounds(weights - segment.zero_expectation_weights, data_rate, dt)
        all_lo, _ = quiet_bounds(weights, data_rate, dt)
        end_lo = (1 - p_start) * (start_energy + lo) + p_start * all_lo
        end_hi = min(m, (1 - p_start) * (start_energy + hi) + p_start * (m - all_lo))
        return {
            "throughout": [(1 - p_start) * start_energy,
                           min(m, (1 - p_start) * (start_energy + hi) + p_start * m)],
            "start": [(1 - p_start) * start_energy, (1 - p_start) * start_energy + p_start * m],
            "end": [end_lo, end_hi],
        }

    def offset(lo, hi, p):
        return [(1 - p) * lo, (1 - p) * hi + p * m]

    return {"throughout": offset(ideal_min, ideal_max, p_end),
            "start": offset(start_energy, start_energy, p_start),
            "end": offset(end_energy, end_energy, p_end)}


def intersect_local_support(intervals, segment, loss_per_tick, integrated_errors=None):
    """Intersect the coupling interval with the finite-support Duhamel interval."""
    references = {
        "throughout": (segment.ideal_lower_twice, segment.ideal_upper_twice, segment.end),
        "start": (segment.ideal_start_twice, segment.ideal_start_twice, segment.start),
        "end": (segment.ideal_end_twice, segment.ideal_end_twice, segment.end),
    }
    result = {}
    for location, (lo2, hi2, tick) in references.items():
        error = loss_per_tick * tick
        if integrated_errors is not None:
            error = min(error, integrated_errors[location])
        a, b = intervals[location]
        lo = max(a, Fraction(lo2, 2) - error)
        hi = min(b, Fraction(hi2, 2) + error)
        require(lo <= hi, RULE, "independent energy enclosures do not overlap", phase=segment.kind)
        result[location] = [lo, hi]
    return result


def load_verified_cycle(run):
    names = ("receipt.json", "groups.json.gz", "records.json.gz")
    manifest = dict(line.split(maxsplit=1)[::-1]
                    for line in (run / "MANIFEST.sha256").read_text(encoding="utf-8").splitlines() if line.strip())
    hashes = {name: file_sha256(run / name) for name in names}
    require(all(manifest.get(name) == digest for name, digest in hashes.items()),
            RULE, "native cycle manifest does not match its evidence files")
    report, groups, records = (read_json(run / name) for name in names)
    spec = report["spec"]
    require(spec["name"] in ("M16", "M24"), RULE, "expected a frozen M16 or M24 replay")
    member, _ = pipeline.load_member(spec["name"])
    inst = installation.installation_for(member.n)
    inj = injection.canonical_injection(member, inst)
    durations = pipeline.durations_of(spec["durations"])
    final = report["final_layer"]
    require(report["status"] == "PASS" and report["summary"]["all_groups_pass"] and final["pass"]
            and report["native_stream_schema"] == STREAM_SCHEMA
            and report["member_sha256"] == member.sha256 and report["installation_sha256"] == inst.sha256
            and report["injection_sha256"] == inj.sha256
            and report["T_equals_formula"] and report["T_le_Tbar_exact"]
            and len(groups) == report["summary"]["groups_run"] == report["summary"]["groups_total"],
            RULE, "the native receipt must be complete, passing and bound to this member")

    compiler_modules = ("compiler", "routing", "rules", "member", "installation", "injection")
    for module in compiler_modules:
        source = f"i1v890/{module}.py"
        require(report["code_sha256"].get(source) == file_sha256(pipeline.PKG / source),
                RULE, "current compiler dependencies do not match the archived replay", module=module)
    cycle_digest = sha256(("".join(row["sha256"] for row in groups) + final["sha256"]).encode()).hexdigest()
    require(report["native_stream_sha256"] == cycle_digest and groups[-1]["end"] == final["start"]
            and final["end"] == report["T_int"] == final["start"] + durations.ints[2],
            RULE, "native stream identity or final timing mismatch")
    expected = {}
    for row, (typ, original) in zip(groups, groups_of(member, spec["g"])):
        expected.update({record_id(0, typ, idx): row["end"] - durations.ints[2] for idx, _, _ in original})
    require(records == expected and len(records) == member.m == final["records_written"],
            RULE, "actual readout ids or completion times differ from the group plan")
    return member, inst, inj, durations, spec["g"], report, groups, hashes


def entanglement_floor(energy_upper, pairs, row_multiplicity):
    """Lower bound on the actual record-averaged sum of cut squashed entanglements.

    Apply ld:orbit-loss to a fixed disjoint packing with p=1/4, where
    chi_r=1, and drop the nonnegative post-channel potential. Jensen
    bounds the remaining sum by pairs * psi(row_multiplicity * V / pairs).
    For q <= 2^-k <= 1/4, h2(q) <= (k+2)/2^k, using ln(2)>1/2.
    """
    q = Fraction(row_multiplicity * energy_upper, 2 * pairs)
    return pairs * max(0, Fraction(1, 2) - binary_entropy_upper(q))


def assess(run, rates, aux_over_data, out, *, local_support=False):
    """Save bounds over a full native cycle for each specified noise profile."""
    run, out = Path(run), Path(out)
    rates = tuple(dict.fromkeys(Fraction(rate) for rate in rates))
    aux_over_data = Fraction(aux_over_data)
    require(rates and min(rates) >= 0 and aux_over_data > 0, RULE,
            "supply nonnegative DATA rates and a positive AUX-to-DATA ratio")
    member, inst, inj, dur, g, native, groups, source_hashes = load_verified_cycle(run)
    part, _ = partition.build_partition(inst, member.n)
    require(part.sha256 == native["partition_sha256"], RULE, "cut partition does not match the native replay")
    placement = certificate.certify(member, inst, part, inj, packing_seeds=())[0]
    pairs = placement["deterministic_packing"]
    multiplicity = placement["max_row_multiplicity"]
    require(pairs > 0 and 0 < multiplicity <= ROW_MULTIPLICITY, RULE, "invalid witness packing")
    weights = Counter(len(support) for _, support in member.x_checks + member.z_checks)
    segments = list(ideal_segments(member, inst, dur, g, groups))
    envelope = support_envelope(member, g, groups) if local_support else None
    cut_stocks = []
    pure_stock = None
    if local_support:
        cut_stocks = pure_cut_stock(member, part.carrier_part, inj.carriers)
        pure_stock = {
            "input": "Pure uniform superposition over row(H_X), with independent zero AUX.",
            "nontrivial_cuts": len(cut_stocks),
            "exact_initial_entanglement": sum(row["entropy"] for row in cut_stocks),
            "sum_cut_data_dimension_caps": sum(row["upper"] for row in cut_stocks),
        }
    if local_support:
        areas, after_correction = integrated_support_areas(member, inst, dur, g, groups)
        envelope["integrated_stable_budget_at_T_left"] = {
            "data_ticks": areas[native["T_int"]][0], "aux_ticks": areas[native["T_int"]][1]}
        envelope["integrated_after_correction_budget"] = {
            "data_ticks": after_correction[0], "aux_ticks": after_correction[1]}
    cap = ETA * member.n
    timeline = [{
        "phase": s.kind, "group": s.group, "batch": s.batch, "start_tick": s.start, "end_tick": s.end,
        "ideal_throughout": [Fraction(s.ideal_lower_twice, 2), Fraction(s.ideal_upper_twice, 2)],
        "ideal_start": Fraction(s.ideal_start_twice, 2), "ideal_end": Fraction(s.ideal_end_twice, 2),
        "backward_support_max": s.backward_support_max,
        "backward_boundary_pairs": s.backward_boundary_pairs, "affected_checks": s.affected_checks,
    } for s in segments]
    profiles = []
    summaries = []
    for rate in rates:
        aux_rate = aux_over_data * rate
        jump_per_tick = 3 * (member.n * rate + (inst.N - member.n) * aux_rate) / dur.scale
        baseline = [energy_bounds(s, weights, rate, jump_per_tick, dur.scale) for s in segments]
        bounds = baseline
        loss_per_tick = None
        if envelope is not None:
            per_check_tick = 3 * weighted_support(envelope, rate, aux_rate) / dur.scale
            loss_per_tick = member.m * per_check_tick
            stable = {tick: 3 * (rate * data + aux_rate * aux) / dur.scale
                      for tick, (data, aux) in areas.items()}
            corrected_error = 3 * (rate * after_correction[0] + aux_rate * after_correction[1]) / dur.scale
            bounds = []
            for s, interval in zip(segments, baseline):
                if s.kind == "correction_completion":
                    errors = dict.fromkeys(("throughout", "start", "end"), corrected_error)
                else:
                    # At a partial terminal layer, unaffected checks retain
                    # the stable budget. Add a uniform bound only for checks
                    # that meet one of the layer's vertical footprints.
                    extra = s.affected_checks * per_check_tick * s.end
                    errors = {"throughout": stable[s.end] + extra, "start": stable[s.start], "end": stable[s.end]}
                bounds.append(intersect_local_support(interval, s, loss_per_tick, errors))
        bad = [i for i, interval in enumerate(bounds) if interval["throughout"][0] > cap]
        quiet_bounds_only = [interval for s, interval in zip(segments, bounds) if s.kind == "data_quiet"]
        first = None if not bad else {**timeline[bad[0]], "energy_lower_bound": bounds[bad[0]]["throughout"][0]}
        floor_after = entanglement_floor(bounds[-1]["end"][1], pairs, multiplicity)
        summary = {
            "gamma_data": rate, "gamma_aux": aux_rate, "first_certified_over_cap_interval": first,
            "intervals_entirely_over_cap": len(bad),
            "largest_quiet_endpoint_interval_width": max(x["end"][1] - x["end"][0] for x in quiet_bounds_only),
            "max_endpoint_lower_bound": max(max(x["start"][0], x["end"][0]) for x in bounds),
            "end_before_correction": bounds[-2]["end"], "end_after_correction": bounds[-1]["end"],
            "end_after_correction_no_jump_bound": baseline[-1]["end"],
            "duhamel_loss_per_tick": loss_per_tick,
            "end_after_correction_uniform_support_upper": (
                min(baseline[-1]["end"][1], loss_per_tick * native["T_int"])
                if loss_per_tick is not None else None),
            "conditional_entanglement_at_zero": [entanglement_floor(0, pairs, multiplicity), inst.N],
            "conditional_entanglement_after_correction": [floor_after, inst.N],
        }
        if pure_stock is not None:
            summary["pure_css_conditional_entanglement_after_correction"] = corrected_stock_interval(
                pure_stock["exact_initial_entanglement"], pure_stock["sum_cut_data_dimension_caps"],
                pure_stock["nontrivial_cuts"], min(1, jump_per_tick * native["T_int"]), floor_after)
        summaries.append(summary)
        profiles.append({"gamma_data": rate, "gamma_aux": aux_rate, "intervals": bounds})
    peak_idx = max(range(len(segments)), key=lambda i: timeline[i]["ideal_end"])
    report = {
        "schema": "i1-v8.9.0-member-energy-v1", "status": "PASS",
        "scope": "One verified M16 or M24 cycle, encoded DATA and independent zero AUX. "
                 "Unconditional energy enclosures, including both sides of the final pulse.",
        "status_meaning": "Evidence and timeline verified. Energy cap violations are reported per profile.",
        "member": member.name, "data_qubits": member.n, "carriers": inst.N, "groups": len(groups),
        "group_size": g, "time_scale": dur.scale, "T": Fraction(native["T_int"], dur.scale),
        "energy_cap": cap, "source_sha256": source_hashes, "native_stream_sha256": native["native_stream_sha256"],
        "code_sha256": pipeline.code_fingerprint(),
        "segment_counts": Counter(s.kind for s in segments), "peak_ideal_boundary": timeline[peak_idx],
        "local_support_envelope": envelope, "pure_css_stock": pure_stock,
        "complete_batch_support": {
            "scope": "All original checks and ordered pairs of distinct complete batch boundaries within each group.",
            "checks_per_pair": member.m,
            "boundary_pairs": sum(s.backward_boundary_pairs for s in segments),
            "max_quantum_support": max(s.backward_support_max for s in segments if s.kind == "vertical"),
        },
        "conditional_entanglement_packing": {
            "scope": "Bounds on the sum across installation cuts, averaged over genuine controller records.",
            "selected_pairs": pairs, "verified_candidates": placement["L_iota"],
            "max_original_row_multiplicity": multiplicity, "partition_sha256": part.sha256,
        },
        "profiles": summaries,
    }
    out.mkdir(parents=True, exist_ok=False)
    write_json(out / "trace.json.gz", {"timeline": timeline, "profiles": profiles,
                                      "pure_css_cut_stocks": cut_stocks}, pretty=False)
    write_json(out / "receipt.json", report)
    pipeline.write_manifest(out)
    return report

