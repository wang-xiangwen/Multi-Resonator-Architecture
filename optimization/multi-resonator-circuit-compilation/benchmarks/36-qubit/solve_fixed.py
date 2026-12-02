"""Solve the fixed-assignment, concurrent corner on the five non-singleton routes."""
from fractions import Fraction
from itertools import combinations
from pathlib import Path
from collections import defaultdict
from importlib.metadata import version
from zipfile import ZipFile
import argparse
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
from mrdc.cp import build_model
from mrdc.execution import restore, restore_context, snapshot
from mrdc.model_instance import Schedule
from mrdc.production import baseline_attempt
from mrdc.replay import Restrictions, replay
from mrdc.restrictions import post_prescription
from mrdc.solver import build_objective, install_hint, post_contiguous_prefix, solve
from mrdc.solver_policy import OptimisationRequest, SolverSettings
from mrdc.study import DATA, TOPOLOGIES, require
from mrdc.verify_study import EVIDENCE_SHA256, INDEX_SHA256, read_pinned, read_receipt

CASES = ("GHZ3", "GHZ4", "C6-HIGH", "C6-MID", "Graph3", "C8-HIGH", "C8-MID", "B6-MID")


def selected_rows():
    rows = read_pinned(DATA / "central-evidence.json", EVIDENCE_SHA256)["input_rows"]
    order = tuple(dict.fromkeys(row["short"] for row in rows))
    require(order[:8] == CASES, "First eight circuits in original benchmark order")
    chosen = [row for row in rows if row["short"] in CASES]
    require(len(chosen) == 32 and {(r["short"], r["topology"]) for r in chosen} ==
            {(case, top) for case in CASES for top in TOPOLOGIES}, "Complete paired cohort")
    return chosen


def archive_input(row, archive, index):
    endpoints = row["endpoints"]
    headers, schedules = {}, {}
    for level, endpoint in endpoints.items():
        job, source = endpoint["job"], endpoint["upper_witness_job"]
        headers[level] = read_receipt(archive, job, "header", index[str(job)]["header"], "ObjectiveExecutionSpec")
        source_header = read_receipt(archive, source, "header", index[str(source)]["header"], "ObjectiveExecutionSpec")
        result = read_receipt(archive, source, "result", index[str(source)]["result"], "ObjectiveExecutionResult")
        require(headers[level]["scientific_job_id"] == endpoint["request_hash"] and
                source_header["scientific_job_id"] == result["scientific_job_id"] == endpoint["upper_witness_request_hash"],
                "Archived request and witness provenance")
        require(headers[level]["context"] == source_header["context"] and
                headers[level]["restrictions"] == source_header["restrictions"], "Shared witness domain")
        fields = headers[level]["request"]["fields"]
        require(headers[level]["level"] == level and fields["horizon"] == row["horizon"] and
                Fraction(fields["lam_hat"]["fraction"]) == Fraction(row["weight"]) and
                fields["objective_family"] == "central_objective", "Archived conditions")
        schedules[level] = restore(result["selected_witness"])
    original = headers["A1"]["context"]
    require(all(h["context"] == original for h in headers.values()), "Frozen Stage 2 input")
    context = restore_context(original)
    prescription = restore(headers["A1"]["restrictions"]).resolver_prescription
    baseline = baseline_attempt(context, h_base=2)
    require(baseline.branch.formed and baseline.branch.prescription == prescription, "Identical A1 assignments")
    require(restore(headers["A1"]["restrictions"]) == Restrictions(True, False, prescription) and
            restore(headers["A2"]["restrictions"]) == Restrictions(True, False, None) and
            restore(headers["A3"]["restrictions"]) == Restrictions(False, False, None), "Corner semantics")
    require(context.precedence_view.t_safe == row["horizon"] and
            (context.precedence_view.f_multi == 0) == row["A1_A2_singleton"], "Horizon and choice domains")
    return context, prescription, schedules, baseline.validation.layerisation.schedule


def checked_metrics(context, witness, rule):
    report = replay(context, witness, rule, metric_label="incumbent")
    if report.verdict.tag != "valid":
        return None
    return tuple(v.payload.value for v in report.metrics[:2])


def min_vertex_cover(edges):
    vertices = sorted(set().union(*edges))
    for k in range(len(vertices) + 1):
        if any(all(set(selected).intersection(edge) for edge in edges) for selected in combinations(vertices, k)):
            return k
    raise AssertionError("Finite edge set has a cover")


def solve_fixed(row, context, prescription, candidates, limit):
    rule = Restrictions(False, False, prescription)
    weight = Fraction(row["weight"])
    horizon = row["horizon"]
    seeds = []
    for label, candidate in candidates.items():
        compact = Schedule(layer for layer in candidate.layers if layer.operations)
        metrics = checked_metrics(context, compact, rule)
        if metrics is not None:
            moves, depth = metrics
            seeds.append((moves + weight * depth, label, compact))
    upper, seed_label, seed = min(seeds, key=lambda entry: entry[:2])
    request = OptimisationRequest("central_objective", weight, horizon, SolverSettings(workers=1, seed=0, time_limit_ms=limit))
    model = build_model(context, horizon=horizon)
    post_prescription(model, prescription)
    post_contiguous_prefix(model)
    edges = defaultdict(list)
    for gate, resonator in prescription:
        edges[resonator.value].append({q.value for q in context.precedence_view.support(gate)})
    cover = {r: min_vertex_cover(pairs) for r, pairs in edges.items()}
    floor = 2 * sum(cover.values())
    model.handle.add(model.move_count_expr() >= floor)
    # Each assigned CZ and each necessary load or unload occupies a distinct
    # layer on its resonator. Unused residencies can be deleted at lower cost.
    for r, pairs in edges.items():
        model.handle.add(model.depth_all_expr() >= len(pairs) + 2 * cover[r])
    useful = {(q, r) for r, pairs in edges.items() for pair in pairs for q in pair}
    for q, r in model.incidence:
        if (q, r) not in useful:
            for layer in range(horizon):
                model.handle.add(model.load(q, r, layer) == 0)
    component, = build_objective(model, request)
    scaled_upper = upper * component.scale
    require(scaled_upper.denominator == 1, "Exact incumbent cost")
    model.handle.add(component.expression <= int(scaled_upper))
    depth_cap = (upper - floor) // weight
    if depth_cap < horizon:
        model.handle.add(model.layer_used(depth_cap) == 0)
    install_hint(model, seed)
    outcome = solve(model, request, component)
    data = {
        "circuit": row["short"], "topology": row["topology"], "dag_hash": context.instance.dag.content_hash(),
        "A1_request_hash": row["endpoints"]["A1"]["request_hash"], "prescription": snapshot(prescription),
        "weight": str(weight), "horizon": horizon, "seed_source": seed_label, "seed_cost": str(upper),
        "minimum_covers_by_resonator": cover, "prefix_depth_cap": min(horizon,depth_cap), "workers": 1,
        "random_seed": 0, "time_limit_ms": limit, "runtime_ms": outcome.runtime_ms, "ortools": version("ortools"),
        "status": outcome.status, "model_variables": outcome.vars_generated, "model_constraints": outcome.constraints_generated,
    }
    if outcome.witness is not None:
        moves, depth = checked_metrics(context, outcome.witness, rule)
        cost = moves + weight * depth
        require(cost == Fraction(outcome.incumbent_value.payload.value, component.scale), "Native cost vs replay")
        data.update(moves=moves, depth=depth, cost_upper=str(cost),
                    cost_lower=str(Fraction(outcome.certified_lb.payload.value, component.scale)),
                    witness=snapshot(outcome.witness))
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--limit-ms", type=int, default=180000)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    index = read_pinned(DATA / "archive-index.json", INDEX_SHA256)["jobs"]
    with ZipFile(DATA / "receipts.zip") as archive:
        for row in selected_rows():
            if row["A1_A2_singleton"]:
                continue
            case = row["short"] + "_" + row["topology"]
            target = args.out / (case + ".json")
            if target.exists():
                raise FileExistsError(target)
            print("Solving", case, flush=True)
            context, prescription, schedules, baseline = archive_input(row, archive, index)
            result = solve_fixed(row, context, prescription, {**schedules, "lookahead": baseline}, args.limit_ms)
            temp = target.with_suffix(".tmp")
            temp.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            temp.replace(target)
            print(case, result["status"], result.get("moves"), result.get("depth"),
                  result.get("cost_lower"), result.get("cost_upper"), result["runtime_ms"], flush=True)


if __name__ == "__main__":
    main()

