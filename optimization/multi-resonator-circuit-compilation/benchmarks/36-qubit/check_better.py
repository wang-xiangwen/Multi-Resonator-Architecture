"""Verify B6-MID/TR with a strict-better feasibility query on the original model."""
import argparse
import json
from fractions import Fraction
from pathlib import Path
from zipfile import ZipFile
from ortools.sat.python import cp_model
from solve_fixed import DATA, INDEX_SHA256, archive_input, read_pinned, selected_rows, checked_metrics
from mrdc.cp import build_model
from mrdc.execution import restore
from mrdc.replay import Restrictions
from mrdc.restrictions import post_prescription
from mrdc.solver import post_contiguous_prefix
from mrdc.study import require


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    row = next(r for r in selected_rows() if (r["short"], r["topology"]) == ("B6-MID", "TR"))
    index = read_pinned(DATA / "archive-index.json", INDEX_SHA256)["jobs"]
    with ZipFile(DATA / "receipts.zip") as archive:
        ctx, rho, _, _ = archive_input(row, archive, index)
    run = json.loads((args.native / "B6-MID_TR.json").read_text("utf-8"))
    moves, depth = checked_metrics(ctx, restore(run["witness"]), Restrictions(False, False, rho))
    weight = Fraction(row["weight"])
    scaled = weight.denominator * moves + weight.numerator * depth
    model = build_model(ctx, horizon=row["horizon"])
    post_prescription(model, rho)
    post_contiguous_prefix(model)
    # A strictly better integer cost is at most scaled-1. Even if MOVEs cost
    # zero, such a schedule could have at most floor((scaled-1)/a) layers.
    model.handle.add(weight.denominator * model.move_count_expr() +
                     weight.numerator * model.depth_all_expr() <= scaled - 1)
    max_depth = (scaled - 1) // weight.numerator
    if max_depth < row["horizon"]:
        model.handle.add(model.layer_used(max_depth) == 0)
    solver = cp_model.CpSolver()
    solver.parameters.num_workers = 1
    solver.parameters.random_seed = 0
    solver.parameters.max_time_in_seconds = 180
    status = solver.solve(model.handle)
    result = {"case": "B6-MID", "topology": "TR", "strictly_better_scaled_cost_at_most": scaled - 1,
              "scale": weight.denominator, "feasible_cost": str(Fraction(scaled,weight.denominator)),
              "original_horizon": row["horizon"], "max_depth_from_strict_cost": max_depth,
              "status": solver.status_name(status), "workers": 1, "seed": 0,
              "seconds": solver.wall_time, "branches": solver.num_branches}
    print(result, flush=True)
    with args.output.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    require(status == cp_model.INFEASIBLE, "Strict improvement was not ruled out")


if __name__ == "__main__":
    main()

