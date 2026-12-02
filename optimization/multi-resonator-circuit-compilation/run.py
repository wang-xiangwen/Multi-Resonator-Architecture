"""Compile and schedule a circuit, or replay the multi-resonator benchmarks."""

import argparse
import csv
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from mrdc.study import (
    LEVELS,
    TOPOLOGIES,
    cover_floor,
    load_data,
    make_request,
    placement_projections,
    prepare_input,
    solve_and_verify,
)


def positive_ms(text):
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("expected a positive number of milliseconds")
    return value


def run_benchmark(script, *arguments):
    """Run a benchmark entry point with this interpreter and its locked packages."""
    completed = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(script), *map(str, arguments)],
        cwd=script.parent,
        check=True,
        stdout=subprocess.PIPE,
        encoding="utf-8",
    )
    return completed.stdout.strip()


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.reader(stream))


def check_archived_results(archive, replayed, csv_name):
    if read_csv(archive / csv_name) != read_csv(replayed / csv_name):
        raise ValueError(f"{csv_name} differs from the archived benchmark")
    archived_summary = json.loads((archive / "summary.json").read_bytes())
    replayed_summary = json.loads((replayed / "summary.json").read_bytes())
    if archived_summary != replayed_summary:
        raise ValueError(f"Summary differs from the archive in {archive.parent.name}")
    return replayed_summary


def replay_benchmarks(output):
    """Replay the stored schedules and regenerate the benchmark tables."""
    benchmark_36 = ROOT / "benchmarks" / "36-qubit"
    size_control = ROOT / "benchmarks" / "18-vs-36"
    output_36 = output / "36-qubit"
    output_size = output / "18-vs-36"

    with TemporaryDirectory(prefix="mrdc-36-evidence-") as scratch:
        evidence = Path(scratch)
        with ZipFile(benchmark_36 / "replay-data.zip") as archive:
            archive.extractall(evidence)
        run_benchmark(benchmark_36 / "verify_results.py",
                      "--native", evidence / "native", "--out", output_36)
        path_check = run_benchmark(benchmark_36 / "trace_paths.py",
                                  "--check", evidence / "results" / "reoptimised-paths.json")
    summary_36 = check_archived_results(benchmark_36 / "results", output_36, "paired-results.csv")
    run_benchmark(size_control / "compare.py", "--out", output_size)
    size_table = output_size / "paired-18-vs-36.csv"
    check_archived_results(size_control / "results", output_size, size_table.name)
    discussion = run_benchmark(
        benchmark_36 / "discussion.py", "--paired", output_36 / "paired-results.csv",
        "--sizes", size_table,
    )
    return {
        "36_qubit_inputs": summary_36["paired_inputs"],
        "36_qubit_corner_optima_checked": summary_36["corner_optima"],
        "path_replay": path_check,
        "size_pairs_checked": len(read_csv(size_table)) - 1,
        **json.loads(discussion),
    }


def main():
    inputs = load_data("inputs.json")
    cases = {row["case"]: row for row in inputs["circuits"]}
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="list the retained circuits and topologies")
    solve = sub.add_parser("solve", help="prepare and solve one retained circuit")
    solve.add_argument("case", choices=cases)
    solve.add_argument("topology", choices=TOPOLOGIES)
    solve.add_argument("--level", choices=("all", *LEVELS), default="all")
    solve.add_argument("--budget-ms", type=positive_ms, default=30_000, help="shared budget per level (default 30000)")
    solve.add_argument("--output", type=Path, help="new directory for the verified execution receipts")
    sub.add_parser("verify", help="check the 52-input reference archive")
    sub.add_parser("smoke", help="compare CP-SAT and MILP on a single-CZ fixture")
    replay = sub.add_parser("replay", help="replay the thesis benchmarks and check the archived tables")
    replay.add_argument("--output", type=Path, help="new directory for regenerated tables")
    args = parser.parse_args()

    if args.command == "list":
        result = {
            "circuits": {case: row["candidate_ref"] for case, row in cases.items()},
            "topologies": TOPOLOGIES,
        }
    elif args.command == "verify":
        from mrdc.verify_study import verify_study
        result = verify_study(inputs)
    elif args.command == "smoke":
        from mrdc.verify_study import smoke
        result = smoke()
    elif args.command == "replay":
        if args.output is None:
            with TemporaryDirectory(prefix="mrdc-benchmarks-") as scratch:
                result = replay_benchmarks(Path(scratch))
        else:
            if args.output.exists():
                parser.error("--output must be a new directory")
            args.output.mkdir(parents=True, exist_ok=False)
            result = replay_benchmarks(args.output.resolve())
    else:
        if args.output is not None and args.output.exists():
            parser.error("--output must be a new directory")
        prepared = prepare_input(
            cases[args.case], inputs["generator_provenance"], args.topology, placement_projections(),
        )
        request = make_request(prepared, args.budget_ms)
        floor = cover_floor(prepared.context)
        levels = LEVELS if args.level == "all" else (args.level,)
        if args.output is None:
            with TemporaryDirectory(prefix="mrdc-solve-") as scratch:
                outcomes = [solve_and_verify(prepared, request, level, floor, Path(scratch) / level) for level in levels]
        else:
            args.output.mkdir(parents=True, exist_ok=False)
            outcomes = [solve_and_verify(prepared, request, level, floor, args.output / level) for level in levels]
        result = {
            "case": prepared.case,
            "topology": prepared.topology,
            "lambda_ref": str(prepared.weight),
            "T_safe": request.horizon,
            "move_floor": floor.m_lb,
            "budget_ms_per_level": args.budget_ms,
            "results": outcomes,
        }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
