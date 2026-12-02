"""Replay the 18-qubit schedules and compare them with the 36-qubit benchmark."""

import argparse
from collections import Counter
import csv
from fractions import Fraction
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from prepare import BENCHMARK_36, CASES, HERE, TOPOLOGIES, write
from run import Restrictions, checked_metrics, restore, restore_context, reversals
from mrdc.study import require


CORNERS = {"A1": "00", "choice": "10", "concurrency": "01", "direct": "11"}
STEPS = {**CORNERS, "choice_end": "11", "concurrency_end": "11"}
PARENT_STEP = {"choice": "A1", "choice_end": "choice",
               "concurrency": "A1", "concurrency_end": "concurrency"}
COMPARISONS = (("00", "10"), ("10", "11"), ("00", "01"), ("01", "11"), ("00", "11"))


def gain(row, size, before, after):
    return 1 - Fraction(row[f"C{after}_{size}"]) / Fraction(row[f"C{before}_{size}"])


def load_exact_record(evidence, filename):
    # Prefer the original run; use the refinements only when it left a gap.
    for folder in ("records", "interval", "confirmed-interval"):
        path = evidence / folder / filename
        if not path.is_file():
            continue
        record = json.loads(path.read_bytes())
        settings = record["settings"]
        if settings.keys() == STEPS.keys() and all(step["exact"] for step in settings.values()):
            return path, record
    raise ValueError(f"No complete optimum record for {filename}")


def audit(evidence):
    large_table = BENCHMARK_36 / "results" / "paired-results.csv"
    with large_table.open(encoding="utf-8-sig", newline="") as stream:
        large_rows = list(csv.DictReader(stream))
    require(len(large_rows) == 32, "Expected 32 archived 36-qubit inputs")

    rows = []
    for large in large_rows:
        circuit, topology = large["circuit"], large["topology"]
        label = f"{circuit}/{topology}"
        filename = f"{circuit}_{topology}.json"
        source = json.loads((evidence / "inputs" / filename).read_bytes())
        context = restore_context(source["context"])
        assignments = restore(source["prescription"])
        weight = Fraction(source["weight"])
        require(source["large"]["dag"] == large["routed_dag_sha256"]
                and weight == Fraction(large["weight"]), f"36-qubit input mismatch for {label}")

        path, record = load_exact_record(evidence, filename)
        settings = record["settings"]
        require(record["dag"] == context.instance.dag.content_hash() == source["small"]["dag"],
                f"18-qubit input mismatch for {label}")
        row = {
            "circuit": CASES.index(circuit) + 1,
            "topology": list(TOPOLOGIES).index(topology) + 1,
            "case": circuit,
            "top": topology,
            "width": source["logical_width"],
            "weight": str(weight),
            "records": path.relative_to(evidence).as_posix(),
        }
        for size, name in ((18, "small"), (36, "large")):
            row.update({f"{metric}_{size}": value for metric, value in source[name].items()})

        for name, corner in STEPS.items():
            step = settings[name]
            witness = restore(step["witness"])
            cost = Fraction(step["cost"])
            restrictions = Restrictions(
                corner in ("00", "10"), False, assignments if corner in ("00", "01") else None,
            )
            moves, depth = checked_metrics(context, witness, restrictions)
            require((moves, depth) == (step["moves"], step["depth"])
                    and len(witness.layers) <= source["small"]["horizon"],
                    f"Replay metrics or horizon mismatch for {label}, {name}")
            require(moves + weight * depth == cost == Fraction(step["lower"]),
                    f"Cost or lower-bound mismatch for {label}, {name}")

            if name in PARENT_STEP:
                previous = settings[PARENT_STEP[name]]
                require(cost <= Fraction(previous["cost"]), f"Cost increased for {label}, {name}")
                if step["method"] == "carried":
                    require(witness == restore(previous["witness"]),
                            f"Carried schedule mismatch for {label}, {name}")
            if name.endswith("_end"):
                require(cost == Fraction(settings["direct"]["cost"]),
                        f"Path and direct costs differ for {label}, {name}")
                continue

            row[f"C{corner}_18"] = str(cost)
            row[f"C{corner}_36"] = large[f"C{corner}_cost"]
            for field, value in (("moves", moves), ("depth", depth)):
                row[f"C{corner}_{field}_18"] = value
                row[f"C{corner}_{field}_36"] = int(large[f"C{corner}_{field}"])
            large_cost = row[f"C{corner}_moves_36"] + weight * row[f"C{corner}_depth_36"]
            require(Fraction(row[f"C{corner}_36"]) == large_cost,
                    f"36-qubit cost mismatch for {label}, {name}")

        choice, concurrent, direct = (
            restore(settings[name]["witness"]) for name in ("choice_end", "concurrency_end", "direct")
        )
        reversed_pairs = [reversals(choice, concurrent), reversals(choice, direct),
                          reversals(concurrent, direct)]
        require(reversed_pairs == record["reversed_pairs"], f"Gate-order mismatch for {label}")
        for name, count in zip(("paths", "choice_direct", "concurrency_direct"), reversed_pairs):
            row[f"reversals_{name}_18"] = count
        for before, after in COMPARISONS:
            for size in (18, 36):
                improvement = gain(row, size, before, after)
                require(improvement >= 0, f"Negative saving for {label}, {size} qubits")
                row[f"gain_{before}_{after}_pct_{size}"] = f"{float(improvement) * 100:.3f}"
        rows.append(row)

    require(len({(row["case"], row["top"]) for row in rows}) == 32, "Expected 32 distinct pairs")
    return rows


def summarize(rows):
    summary = {}
    for size in (36, 18):
        totals = {}
        for before, after in COMPARISONS:
            values = [gain(row, size, before, after) for row in rows]
            positive = [value for value in values if value > 0]
            totals[f"{before}_{after}"] = {
                "improved": len(positive),
                "tied": len(values) - len(positive),
                "positive_min_pct": round(100 * float(min(positive)), 3) if positive else None,
                "positive_max_pct": round(100 * float(max(positive)), 3) if positive else None,
            }
        totals["swaps"] = sum(row[f"swaps_{size}"] for row in rows)
        totals["routes_with_swaps"] = sum(row[f"swaps_{size}"] > 0 for row in rows)
        totals["choice_gates"] = sum(row[f"choice_gates_{size}"] for row in rows)
        totals["routes_with_choice"] = sum(row[f"choice_gates_{size}"] > 0 for row in rows)
        summary[size] = totals

    differences = {"direct_cost": [Fraction(row["C11_18"]) - Fraction(row["C11_36"]) for row in rows]}
    for before, after in COMPARISONS:
        differences[f"relative_gain_{before}_{after}"] = [
            gain(row, 18, before, after) - gain(row, 36, before, after) for row in rows
        ]
    summary["paired_change"] = {}
    for name, values in differences.items():
        signs = Counter((value > 0) - (value < 0) for value in values)
        summary["paired_change"][name] = {
            "higher_at_18": signs[1], "equal": signs[0], "lower_at_18": signs[-1],
        }
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new directory for the regenerated tables")
    parser.add_argument("--evidence-dir", type=Path,
                        help="read newly generated inputs and solver records from this directory")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)

    if args.evidence_dir is None:
        with TemporaryDirectory(prefix="mrdc-size-evidence-") as scratch:
            with ZipFile(HERE / "replay-data.zip") as archive:
                archive.extractall(scratch)
            rows = audit(Path(scratch))
    else:
        rows = audit(args.evidence_dir)
    with (args.out / "paired-18-vs-36.csv").open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = summarize(rows)
    write(args.out / "summary.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
