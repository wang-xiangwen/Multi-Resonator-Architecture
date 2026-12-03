"""Complete native cycle of a member at iota_star, validated in parallel group chunks.

Every group starts and ends all-local with empty mediators and all A reset, so a
group's native word and its validation depend only on its start time.  Start times
follow from the duration identity ct:cycle-cost once each group's batch count is
known.  Workers compile contiguous group chunks and run the same independent
checks as native.check_cycle: Table I guards, protected footprints, completions
before starts, occupancy, group structure, contact directions (forward Pauli
propagation), all-local/empty group ends and the derived batch count.  The main
process then checks the final correction/reset layer against every record written,
the syndrome character of all original checks, the exact cycle duration and
T <= Tbar, and the residency counts over the whole window.

Native-stream fingerprint (schema i1-v8.9.0-native-stream-v1): per group, SHA-256 of
the concatenated repr of each layer's op tuples (start, dur, kind, operands,
mediator, decoration, reads, write) in emission order; the cycle fingerprint is
SHA-256 over the ordered group fingerprints followed by the final-layer fingerprint.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import multiprocessing as mp
import os
import time
from collections import Counter
from fractions import Fraction
from pathlib import Path

from .canon import file_sha256, read_json, require, write_json
from .checkpoint import Checkpoint
from .native import ContactTracker, NativeReplay
from .residency import ResidencyCounter, merge_aggregates, report_from
from .routing import konig_colour
from .rules import correction_masks, duration_formula, groups_of, record_id, right_inverse_matrix

STREAM_SCHEMA = "i1-v8.9.0-native-stream-v1"
_WORKER = {}


def _layer_bytes(ops):
    return repr([op[:8] for op in ops]).encode("utf-8")


def build_instance(spec):
    from . import injection as ij, installation as ins, member as mm, partition as pt
    from .rules import Durations
    seed = read_json(spec["seed_file"])
    member = mm.gadget_member(spec["name"], seed["H0_rows"], seed["l0"], spec["labeling"])
    inst = ins.installation_for(member.n)
    inj = ij.canonical_injection(member, inst)
    part, _ = pt.build_partition(inst, member.n)
    dur = Durations.of(*[Fraction(x) for x in spec["durations"]])
    return member, inst, inj, part, dur, spec["g"]


def plan_groups(member, g):
    """Batch count of every group from its Konig colouring (the compiler's own rule)."""
    groups = groups_of(member, g)
    nus = []
    for typ, rows in groups:
        edges = [(index, d) for index, _, supp in rows for d in supp]
        colour, degree = konig_colour(edges)
        nus.append(1 + max(colour.values()))
    return groups, nus


def _init_worker(spec):
    _WORKER["instance"] = build_instance(spec)


def run_chunk(task):
    from .compiler import CycleCompiler
    from .pilot import peak_rss_bytes
    group_ids, t0 = task
    member, inst, inj, part, dur, g = _WORKER["instance"]
    groups = groups_of(member, g)
    comp = CycleCompiler(member, inst, inj, dur, g)
    replay = NativeReplay(inst, dur)
    counter = ResidencyCounter(part.carrier_part, part.m_b, None, dur.i(dur.delta))
    a = dur.ints[2]
    slot = dur.i((15 * inst.K + 2) * dur.delta_sw + dur.tau_cnot)
    data_carrier = list(inj.carriers)
    aux = sorted(set(range(inst.N)) - set(data_carrier))
    results, records = {}, {}
    cur = None
    t_start = time.perf_counter()
    for meta, ops in comp.layers(0, t0, only_groups=group_ids):
        if meta["layer"] == "final":
            break
        gi = meta["group"]
        if meta["layer"] == "prep":
            typ, checks = groups[gi]
            prep_carriers = [inst.top[inst.sites[r]] for r in range(len(checks))]
            want = "PREP_X" if typ == "X" else "PREP_Z"
            prep_ok = (sorted(o[3][0] for o in ops) == sorted(prep_carriers)
                       and all(o[5] == want and o[0] == meta["start"] for o in ops))
            cur = {"group": gi, "type": typ, "rows": len(checks), "start": meta["start"], "prep_ok": prep_ok,
                   "counts": Counter(), "route_rounds": 0, "exchanges": 0, "vertical_macros": 0,
                   "route_exchanges_per_round": [], "verticals_per_batch": [],
                   "only_unitary_between_prep_and_readout": True, "hash": hashlib.sha256(),
                   "t": time.perf_counter()}
            tracker = ContactTracker(typ, checks, prep_carriers, data_carrier)
        elif meta["layer"] in ("route", "vertical"):
            if any(o[2] == "ACT" and o[5] not in ("Y_MINUS", "Y_PLUS", "H") for o in ops):
                cur["only_unitary_between_prep_and_readout"] = False
            tracker.apply(ops)
            if meta["layer"] == "route":
                cur["route_rounds"] += 1
                cur["exchanges"] += meta["exchanges"]
                cur["route_exchanges_per_round"].append(meta["exchanges"])
            else:
                cur["vertical_macros"] += meta["macros"]
                cur["verticals_per_batch"].append(meta["macros"])
        elif meta["layer"] == "readout":
            typ, checks = groups[gi]
            letter = "MX" if typ == "X" else "MZ"
            readout_carrier = {}
            ok = all(o[5] == letter and o[7] for o in ops)
            for o in ops:
                idx = int(o[7].split(":")[2])
                ok &= o[7] == record_id(0, typ, idx)
                readout_carrier[idx] = o[3][0]
                records[o[7]] = o[0] + o[1]
            ok &= sorted(readout_carrier) == sorted(c[0] for c in checks)
            cur["readout_ok"] = bool(ok)
            cur["contact_direction_mismatches"] = len(tracker.finish(readout_carrier))
        elif meta["layer"] == "reset":
            cur["reset_ok"] = (sorted(o[3][0] for o in ops) == aux and all(o[5] == "RESET_Z" for o in ops))
        replay.feed(ops)
        counter.feed(ops)
        cur["hash"].update(_layer_bytes(ops))
        for o in ops:
            cur["counts"][o[2]] += 1
        if meta["layer"] == "reset":
            replay.settle(meta["end"])
            span = meta["end"] - cur["start"] - 3 * a
            nu_derived = span // slot if span % slot == 0 else None
            typ, checks = groups[gi]
            degree = max(max(Counter(d for _, _, s in checks for d in s).values()), max(len(s) for _, _, s in checks))
            cur.update({
                "end": meta["end"], "span_minus_3a": span, "nu_derived": nu_derived, "nu_compiler": meta["nu"],
                "nu_ok": nu_derived is not None and degree <= nu_derived <= 6 and nu_derived == meta["nu"],
                "all_local_empty_at_end": replay.all_local_empty(),
                "native_ops": sum(cur["counts"].values()), "seconds": time.perf_counter() - cur["t"],
                "sha256": cur["hash"].hexdigest(),
            })
            cur["counts"] = dict(cur["counts"])
            del cur["hash"], cur["t"]
            cur["pass"] = bool(cur["prep_ok"] and cur["readout_ok"] and cur["reset_ok"] and cur["nu_ok"]
                               and cur["contact_direction_mismatches"] == 0 and cur["all_local_empty_at_end"]
                               and cur["only_unitary_between_prep_and_readout"])
            results[gi] = cur
            cur = None
    return {"groups": results, "records": records, "residency": counter.aggregates(),
            "replay_errors": replay.errors, "seconds": time.perf_counter() - t_start, "pid": os.getpid(),
            "peak_working_set_bytes": peak_rss_bytes()}


def check_final_layer(member, inst, inj, dur, t_final, records, nus):
    """The simultaneous final correction/reset layer, with every record of the cycle already written."""
    from .compiler import CycleCompiler
    comp = CycleCompiler(member, inst, inj, dur, 1)
    final = None
    for meta, ops in comp.layers(0, t_final, only_groups=[]):
        final = (meta, ops)
    meta, ops = final
    replay = NativeReplay(inst, dur)
    replay.records = dict(records)
    replay.feed(ops)
    replay.settle(meta["end"])
    R = right_inverse_matrix(member)
    masks = correction_masks(member, R, 0)
    data_index = {c: k for k, c in enumerate(inj.carriers)}
    every_carrier_once = sorted(o[3][0] for o in ops) == list(range(inst.N))
    simultaneous = all(o[0] == t_final for o in ops)
    reads_ok = data_ok = aux_ok = True
    current = set(records)
    for o in ops:
        c = o[3][0]
        if c in data_index:
            m = masks[data_index[c]]
            data_ok &= o[5] == "PAULI" and set(o[6]) == set(m["x"]) | set(m["z"])
            reads_ok &= set(o[6]) <= current
        else:
            aux_ok &= o[5] == "RESET_Z" and not o[6]
    character_failures = 0
    for typ, lst, pauli in (("X", member.x_checks, "z"), ("Z", member.z_checks, "x")):
        for idx, (_, supp) in enumerate(lst):
            flips = set()
            for d in supp:
                flips.symmetric_difference_update(masks[d][pauli])
            if flips != {record_id(0, typ, idx)}:
                character_failures += 1
    digest = hashlib.sha256(_layer_bytes(ops)).hexdigest()
    report = {"start": t_final, "end": meta["end"], "ops": len(ops), "every_carrier_once": every_carrier_once,
              "simultaneous": simultaneous, "data_paulis_match_A_s": data_ok, "nondata_reset": aux_ok,
              "reads_only_written_records_of_this_cycle": reads_ok, "records_written": len(records),
              "records_expected": member.m, "syndrome_character_failures": character_failures,
              "replay_errors": replay.errors, "all_local_empty_at_end": replay.all_local_empty(), "sha256": digest}
    report["pass"] = bool(every_carrier_once and simultaneous and data_ok and aux_ok and reads_ok
                          and character_failures == 0 and not replay.errors and report["all_local_empty_at_end"]
                          and len(records) == member.m)
    return report


def _chunk_results(tasks, checkpoint, workers, spec):
    pending = {}
    for task in tasks:
        if checkpoint.exists(task):
            yield checkpoint.load(task), True
        else:
            pending[tuple(task[0])] = task
    if pending:
        ctx = mp.get_context("spawn")
        with ctx.Pool(workers, initializer=_init_worker, initargs=(spec,)) as pool:
            for res in pool.imap_unordered(run_chunk, list(pending.values())):
                task = pending.pop(tuple(sorted(res["groups"])))
                checkpoint.save(task, res)
                yield res, False


def run_full(out, spec, workers, chunk_size, log, verify=None, only_groups=None, *, resume=False):
    from .pipeline import code_fingerprint, environment, write_manifest
    member, inst, inj, part, dur, g = build_instance(spec)
    groups, nus = plan_groups(member, g)
    G = len(groups)
    a = dur.ints[2]
    slot = dur.i((15 * inst.K + 2) * dur.delta_sw + dur.tau_cnot)
    starts, t = [], 0
    for nu in nus:
        starts.append(t)
        t += nu * slot + 3 * a
    t_final = t
    ids = list(range(G)) if only_groups is None else sorted(only_groups)
    require(workers > 0 and chunk_size > 0, "ct:cycle-cost", "workers and chunk size must be positive")
    require(bool(ids) and len(ids) == len(set(ids)) and all(0 <= i < G for i in ids),
            "ct:cycle-cost", "select distinct valid group numbers", groups=ids, groups_total=G)
    tasks = []
    for k in range(0, len(ids), chunk_size):
        chunk = ids[k:k + chunk_size]
        # a chunk must be contiguous so that the compiler's running clock matches the planned start times
        for sub in _contiguous(chunk):
            tasks.append((sub, starts[sub[0]]))
    replay_modules = ("canon", "checkpoint", "compiler", "fullcycle", "gf2", "injection", "installation",
                      "member", "native", "partition", "pauli", "residency", "routing", "rules")
    source_dir = Path(__file__).parent
    checkpoint = Checkpoint(out / "chunks", {
        "member": member.sha256, "installation": inst.sha256, "injection": inj.sha256,
        "partition": part.sha256, "durations": spec["durations"], "g": g,
        "all_groups": only_groups is None, "tasks": tasks,
        "source_sha256": {name: file_sha256(source_dir / (name + ".py")) for name in replay_modules},
    }, resume=resume)
    log(f"member {spec['name']} n={member.n} G={G} groups to run={len(ids)} tasks={len(tasks)} workers={workers}")
    t0 = time.perf_counter()
    cpu0 = time.process_time()
    results, records, residency_parts, replay_errors, worker_peaks, chunk_seconds = {}, {}, [], [], {}, []
    done_ops = live_ops = resumed_chunks = 0
    residency_windows = []
    for res, was_saved in _chunk_results(tasks, checkpoint, workers, spec):
        results.update(res["groups"])
        records.update(res["records"])
        agg = res["residency"]
        if only_groups is None:
            residency_parts.append(agg)
        else:
            ids_in_window = sorted(res["groups"])
            start = res["groups"][ids_in_window[0]]["start"]
            end = res["groups"][ids_in_window[-1]]["end"]
            window = report_from({**agg, "int_window": [t - start for t in agg["int_window"]]},
                                 part.m_b, end - start, dur.i(dur.delta))
            window.update(groups=ids_in_window, start=start, end=end)
            if agg["open"] or agg["initial"] or agg["terminal"]:
                window["errors"].append({"rule": "ct:episode-capacity",
                                         "message": "a compiled group window must have closed residency boundaries"})
                window["status"] = "FAIL"
            residency_windows.append(window)
        replay_errors += res["replay_errors"]
        worker_peaks[res["pid"]] = max(worker_peaks.get(res["pid"], 0), res["peak_working_set_bytes"] or 0)
        chunk_seconds.append(res["seconds"])
        chunk_ops = sum(v["native_ops"] for v in res["groups"].values())
        done_ops += chunk_ops
        if was_saved:
            resumed_chunks += 1
        else:
            live_ops += chunk_ops
        elapsed = time.perf_counter() - t0
        origin = "checkpoint" if was_saved else "compiled"
        log(f"groups {len(results)}/{len(ids)}  events {done_ops:,}  elapsed {elapsed:,.0f}s  {origin}")
    wall = time.perf_counter() - t0
    table = [results[k] for k in sorted(results)]
    for row in table:                       # the compiler's clock must match the planned start times
        row["start_matches_plan"] = row["start"] == starts[row["group"]]
        row["pass"] = bool(row["pass"] and row["start_matches_plan"])
    group_hashes = [row["sha256"] for row in table]
    summary = {"groups_run": len(table), "groups_total": G, "native_events": sum(r["native_ops"] for r in table),
               "counts": dict(sum((Counter(r["counts"]) for r in table), Counter())),
               "all_groups_pass": all(r["pass"] for r in table), "failing_groups": [r["group"] for r in table
                                                                                    if not r["pass"]][:20],
               "replay_errors": replay_errors[:20], "wall_seconds": wall,
               "worker_cpu_seconds": sum(chunk_seconds), "workers": workers,
               "resumed_chunks": resumed_chunks,
               "events_per_wall_second": live_ops / wall if wall else None,
               "max_worker_peak_working_set_bytes": max(worker_peaks.values()) if worker_peaks else None,
               "main_process_cpu_seconds": time.process_time() - cpu0}
    write_json(out / "groups.json.gz", table)
    report = {"schema": "i1-v8.9.0-full-cycle-v1", "spec": spec, "environment": environment(),
              "code_sha256": code_fingerprint(), "member_sha256": member.sha256, "installation_sha256": inst.sha256,
              "injection_sha256": inj.sha256, "partition_sha256": part.sha256, "G": G, "nus_planned": nus,
              "summary": summary}
    if only_groups is None:
        final = check_final_layer(member, inst, inj, dur, t_final, records, nus)
        T_int = final["end"]
        formula = duration_formula(inst, dur, [r["nu_derived"] for r in table])
        cycle_hash = hashlib.sha256(("".join(group_hashes) + final["sha256"]).encode()).hexdigest()
        res_report = report_from(merge_aggregates(residency_parts), part.m_b, T_int, dur.i(dur.delta))
        write_json(out / "records.json.gz", records)
        report.update({
            "final_layer": final, "T_int": T_int, "T": Fraction(T_int, dur.scale), "T_formula": formula["T"],
            "T_equals_formula": dur.i(formula["T"]) == T_int, "T_le_Tbar_exact": formula["T_le_Tbar_exact"],
            "Tbar_float": formula["Tbar_float"], "native_stream_schema": STREAM_SCHEMA,
            "native_stream_sha256": cycle_hash, "residency": res_report,
        })
        report["native_events_including_final"] = summary["native_events"] + final["ops"]
        report["status"] = "PASS" if (summary["all_groups_pass"] and not replay_errors and final["pass"]
                                      and report["T_equals_formula"] and report["T_le_Tbar_exact"]
                                      and res_report["status"] == "PASS") else "FAIL"
    else:
        report["residency_windows"] = sorted(residency_windows, key=lambda window: window["start"])
        windows_pass = all(window["status"] == "PASS" for window in residency_windows)
        report["status"] = "PASS" if summary["all_groups_pass"] and not replay_errors and windows_pass else "FAIL"
    if verify is not None:
        saved = {row["group"]: row for row in read_json(Path(verify) / "groups.json.gz")}
        cmp = {}
        for row in table:
            old = saved.get(row["group"])
            keys = ("sha256", "native_ops", "nu_derived", "exchanges", "route_rounds", "vertical_macros", "end")
            cmp[row["group"]] = {k: [row[k], old.get(k) if old else None] for k in keys
                                 if old is None or row[k] != old.get(k)}
        report["verify_against"] = str(verify)
        report["verify_differences"] = {k: v for k, v in cmp.items() if v}
        if report["verify_differences"]:
            report["status"] = "FAIL"
    write_json(out / "receipt.json", report)
    log(f"status {report['status']}")
    write_manifest(out)
    return report


def _contiguous(ids):
    run = [ids[0]]
    for x in ids[1:]:
        if x == run[-1] + 1:
            run.append(x)
        else:
            yield run
            run = [x]
    yield run
