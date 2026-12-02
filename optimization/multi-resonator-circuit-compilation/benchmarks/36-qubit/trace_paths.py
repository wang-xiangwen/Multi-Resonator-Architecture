"""Reconstruct both paths from the same A1 schedule, using the archived optimal values as certificates."""
import argparse
import csv
from collections import defaultdict
from fractions import Fraction
from itertools import combinations
import json
from pathlib import Path
from zipfile import ZipFile

from solve_fixed import (
    DATA, HERE, INDEX_SHA256, OptimisationRequest, Restrictions, Schedule, SolverSettings,
    archive_input, build_model, build_objective, checked_metrics, install_hint, post_contiguous_prefix,
    post_prescription, read_pinned, require, restore, selected_rows, snapshot, solve, min_vertex_cover,
)
from mrdc.restrictions import post_serialisation
from mrdc.study import cover_floor


def gate_order(schedule):
    return {op.gate_id.value: layer for layer, slot in enumerate(schedule.layers)
            for op in slot.operations if hasattr(op, "gate_id")}


def reversals(left, right):
    a, b = gate_order(left), gate_order(right)
    require(a.keys() == b.keys(), "Same routed gate IDs")
    return sum((a[i]-a[j])*(b[i]-b[j]) < 0 for i, j in combinations(a, 2))


def next_schedule(context, row, cell, rule, previous, heuristic, prescription, floor):
    weight = Fraction(row["weight"])
    target = Fraction(row[cell + "_cost"])
    m, d = checked_metrics(context, previous, rule)
    if m + weight*d == target:
        return previous, "carried"
    # Only feasible upper bounds and structural lower bounds enter CP-SAT.
    # The archived optimum is used outside the solver for certification.
    upper = m + weight*d
    candidate = checked_metrics(context, heuristic, rule)
    if candidate is not None:
        upper = min(upper, candidate[0] + weight*candidate[1])
    forced = defaultdict(list)
    for gate, r in prescription:
        if cell == "C01" or len(context.precedence_view.resolver_set(gate)) == 1:
            forced[r.value].append({q.value for q in context.precedence_view.support(gate)})
    covers = {r: min_vertex_cover(edges) for r, edges in forced.items()}
    floor = max(floor, 2 * sum(covers.values()))
    depth = min(int(row["horizon"]), (upper - floor)//weight)
    model = build_model(context, horizon=depth)
    if cell == "C10":
        post_serialisation(model)
        model.handle.add(model.depth_all_expr() >= context.precedence_view.g2 + model.move_count_expr())
    if cell == "C01":
        post_prescription(model, rule.resolver_prescription)
    post_contiguous_prefix(model)
    model.handle.add(model.move_count_expr() >= floor)
    for r, edges in forced.items():
        model.handle.add(model.depth_all_expr() >= len(edges) + 2*covers[r])
    request = OptimisationRequest("central_objective", weight, depth,
                                  SolverSettings(workers=1, seed=0, time_limit_ms=120000))
    component, = build_objective(model, request)
    bound = upper * component.scale
    require(bound.denominator == 1, "Integral objective")
    model.handle.add(component.expression <= int(bound))
    # A hint may extend past the witness-search horizon. install_hint projects
    # its gate and MOVE indicators onto the model layers; no hint is mandatory.
    install_hint(model, previous)
    outcome = solve(model, request, component)
    require(outcome.witness is not None, "No schedule returned")
    witness = Schedule(layer for layer in outcome.witness.layers if layer.operations)
    m, d = checked_metrics(context, witness, rule)
    require(m + weight*d == target, "Replayed cost matches full-horizon certificate")
    return witness, "searched"


def run(out):
    with (HERE/"results/paired-results.csv").open(encoding="utf-8-sig", newline="") as stream:
        paired = {(r["circuit"],r["topology"]): r for r in csv.DictReader(stream)}
    index = read_pinned(DATA/"archive-index.json", INDEX_SHA256)["jobs"]
    traces = []
    with ZipFile(DATA/"receipts.zip") as archive:
        for source in selected_rows():
            case, top = source["short"], source["topology"]
            row = paired[case,top]
            context, fixed, schedules, heuristic = archive_input(source, archive, index)
            floor = cover_floor(context).m_lb
            a1 = Schedule(layer for layer in schedules["A1"].layers if layer.operations)
            both = Restrictions(False, False, None)
            endpoints = {}
            entry = {"circuit":case, "topology":top, "dag_hash":row["routed_dag_sha256"],
                     "a1_witness_job":source["endpoints"]["A1"]["upper_witness_job"],
                     "direct_witness_job":source["endpoints"]["A3"]["upper_witness_job"]}
            for name, cell, rule in (("choice_first","C10", Restrictions(True, False, None)),
                                     ("concurrency_first","C01", Restrictions(False, False, fixed))):
                middle, how1 = next_schedule(context, row, cell, rule, a1, heuristic, fixed, floor)
                end, how2 = next_schedule(context, row, "C11", both, middle, heuristic, fixed, floor)
                endpoints[name] = end
                entry[name] = {"intermediate":snapshot(middle), "final":snapshot(end),
                               "step1":how1, "step2":how2}
            direct = schedules["A3"]
            m, d = checked_metrics(context, direct, both)
            require(m + Fraction(row["weight"])*d == Fraction(row["C11_cost"]), "Direct replay")
            first, second = endpoints["choice_first"], endpoints["concurrency_first"]
            entry["gate_pair_reversals"] = {
                "choice_vs_concurrency":reversals(first, second),
                "choice_vs_direct":reversals(first, direct),
                "concurrency_vs_direct":reversals(second, direct)}
            traces.append(entry)
            print(case, top, entry["gate_pair_reversals"], flush=True)
    require(len(traces) == 32, "Complete paired cohort")
    with out.open("x", encoding="utf-8") as stream:
        json.dump(traces, stream, separators=(",", ":"))
        stream.write("\n")


def check(path):
    with (HERE/"results/paired-results.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = {(r["circuit"],r["topology"]): r for r in csv.DictReader(stream)}
    observed = json.loads(path.read_bytes())
    traces = {(r["circuit"],r["topology"]): r for r in observed}
    require(len(traces) == len(observed) == 32 and traces.keys() == rows.keys(), "Complete paired cohort")
    index = read_pinned(DATA/"archive-index.json", INDEX_SHA256)["jobs"]
    with ZipFile(DATA/"receipts.zip") as archive:
        for source in selected_rows():
            key = source["short"], source["topology"]
            row, entry = rows[key], traces[key]
            ctx, fixed, schedules, _ = archive_input(source, archive, index)
            require(entry["dag_hash"] == ctx.instance.dag.content_hash() == row["routed_dag_sha256"], "Route")
            for field, level in (("a1_witness_job","A1"), ("direct_witness_job","A3")):
                require(entry[field] == source["endpoints"][level]["upper_witness_job"], "Archived source")
            both = Restrictions(False, False, None)
            endpoints = []
            for name, intermediate, rule in (("choice_first","C10", Restrictions(True, False, None)),
                                              ("concurrency_first","C01", Restrictions(False, False, fixed))):
                previous = Schedule(layer for layer in schedules["A1"].layers if layer.operations)
                for field, how, cell, restriction in (("intermediate","step1",intermediate,rule),
                                                     ("final","step2","C11",both)):
                    witness = restore(entry[name][field])
                    require(len(witness.layers) <= int(row["horizon"]), "Horizon")
                    m, d = checked_metrics(ctx, witness, restriction)
                    cost = m + Fraction(row["weight"])*d
                    require(cost == Fraction(row[cell+"_cost"]), "Certified cost")
                    old_m, old_d = checked_metrics(ctx, previous, restriction)
                    carried = old_m + Fraction(row["weight"])*old_d == cost
                    require(entry[name][how] == ("carried" if carried else "searched"), "Step provenance")
                    if carried:
                        require(previous == witness, "Same carried schedule")
                    previous = witness
                endpoints.append(previous)
            a, b = endpoints
            direct = schedules["A3"]
            m, d = checked_metrics(ctx, direct, both)
            require(m + Fraction(row["weight"])*d == Fraction(row["C11_cost"]), "Direct cost")
            counts = entry["gate_pair_reversals"]
            require(counts == {"choice_vs_concurrency":reversals(a,b), "choice_vs_direct":reversals(a,direct),
                               "concurrency_vs_direct":reversals(b,direct)}, "Pair reversals")
    print("Verified 32 paired inputs, 128 intermediate and final path schedules, and 32 direct endpoints.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--out", type=Path)
    action.add_argument("--check", type=Path)
    args = parser.parse_args()
    if args.check is not None:
        check(args.check)
    else:
        run(args.out)
