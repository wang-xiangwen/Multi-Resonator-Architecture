"""Check the archived witnesses, exact costs and comparisons in Appendix B."""

from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from mrdc.canonical import (
    _canonical_canonical_bytes as canonical_bytes,
    _canonical_canonical_value_hash as canonical_value_hash,
)
from mrdc.execution import context_snapshot, restore, verify_contract
from mrdc.execution_evidence import CONTRACT_ID, CONTRACT_SHA256, ExecutionArtifact
from mrdc.replay import replay
from mrdc.restriction_spec import spec_for
from mrdc.study import (
    DATA,
    LEVELS,
    TOPOLOGIES,
    PreparedInput,
    build_context,
    cover_floor,
    make_request,
    placement_projections,
    prepare_input,
    require,
    solve_and_verify,
)


EVIDENCE_SHA256 = "ee068a4d0f631b27ef4469b6fd8acfa8c9fc851d7c172d8488e8c5140806bda2"
INDEX_SHA256 = "79f7b8cf0687e465ce69e0d781f1f7d79f198aca67555088183278aa9dda3d8f"
METRICS = ("m", "D_all", "D_med", "p", "E_hold", "E_idle", "R_used_count")
ARCHIVED_SETTINGS = {"workers": 1, "seed": 0, "time_limit_ms": 10_800_000}


def read_pinned(path, checksum):
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == checksum, f"Checksum for {path.name}")
    return json.loads(raw)


def read_receipt(archive, job, label, pin, kind):
    name = f"{job}/{label}.json"
    raw = archive.read(name)
    require(len(raw) == pin["bytes"] and sha256(raw).hexdigest() == pin["sha256"], f"Archived checksum for {name}")
    doc = json.loads(raw)
    require(doc["kind"] == kind and doc["schema_version"] == 1, f"Receipt kind/version for {name}")
    artifact = ExecutionArtifact.create(kind, doc["payload"])
    require(artifact.content_hash() == doc["sha256"], f"Canonical receipt identity for {name}")
    return doc["payload"]


def load_archive(entries, required_jobs):
    require(set(entries) == {str(n) for n in required_jobs}, "Appendix B receipt coverage")
    receipts = {}
    with ZipFile(DATA / "receipts.zip") as archive:
        expected = sorted(f"{job}/{label}.json" for job in required_jobs for label in ("header", "result"))
        require(sorted(archive.namelist()) == expected, "Receipt archive membership")
        for job in sorted(required_jobs):
            entry = entries[str(job)]
            header = read_receipt(archive, job, "header", entry["header"], "ObjectiveExecutionSpec")
            result = read_receipt(archive, job, "result", entry["result"], "ObjectiveExecutionResult")
            require(header["contract_id"] == CONTRACT_ID and header["contract_sha256"] == CONTRACT_SHA256, f"Contract for {job}")
            require(
                header["attempt_id"] == result["attempt_id"]
                and header["scientific_job_id"] == result["scientific_job_id"] == entry["qualification"]["request_hash"],
                f"Receipt binding for {job}",
            )
            receipts[job] = (entry, header, result)
    return receipts


def metric_values(report):
    return dict(zip(METRICS, (v.payload.value for v in report.metrics), strict=True))


def check_endpoint(row, level, prepared, routed_snapshot, receipts, *, circuit_id):
    endpoint = row["endpoints"][level]
    job, source_job = endpoint["job"], endpoint["upper_witness_job"]
    target, header, result = receipts[job]
    source, source_header, source_result = receipts[source_job]
    qualification = target["qualification"]
    require(
        qualification["request_hash"] == endpoint["request_hash"]
        and source["qualification"]["request_hash"] == endpoint["upper_witness_request_hash"],
        f"Appendix B request and witness binding for {job}",
    )
    require(
        qualification["candidate_ref"] == row["circuit"]
        and qualification["circuit_id"] == circuit_id
        and qualification["topology_ref"] == TOPOLOGIES[row["topology"]]
        and qualification["restriction"] == header["level"] == level
        and qualification["architecture_id"] == routed_snapshot["architecture_hash"]
        and qualification["dag_id"] == routed_snapshot["dag_hash"]
        and qualification["placement_id"] == canonical_value_hash(prepared.context.instance.mu0.to_cser()),
        f"Routed input identity for {job}",
    )
    context = prepared.context
    require(header["context"] == source_header["context"] == routed_snapshot, f"Routed context bytes for {job}")
    req = header["request"]["fields"]
    require(
        req["objective_family"] == qualification["objective_family"] == "central_objective"
        and Fraction(req["lam_hat"]["fraction"]) == Fraction(qualification["lambda_ref"]) == prepared.weight
        and req["horizon"] == row["horizon"] == qualification["t_safe"] == qualification["effective_horizon"]
        == source_header["request"]["fields"]["horizon"] == context.precedence_view.t_safe,
        f"Central weight and horizon for {job}",
    )
    require(
        req["settings"]["fields"] == ARCHIVED_SETTINGS
        and header["config"]["total_budget_ms"] == ARCHIVED_SETTINGS["time_limit_ms"]
        and target["automatic_retries"] == 0,
        f"Archived execution policy for {job}",
    )
    restrictions = spec_for(level, prescription=prepared.prescription if level == "A1" else None).restrictions
    require(restore(header["restrictions"]) == restore(source_header["restrictions"]) == restrictions, f"Restriction binding for {job}")
    witness = restore(source_result["selected_witness"])
    metric_label = "certified" if source_result["certified_full_objective"] else "incumbent"
    checked = replay(context, witness, restrictions, metric_label=metric_label)
    require(checked.verdict.tag == "valid", f"Replay of witness {source_job} on job {job}")
    require(canonical_bytes(checked.to_cser()).hex() == source_result["selected_replay_cser"], f"Original replay bytes for {source_job}")
    metrics = metric_values(checked)
    moves, depth = metrics["m"], metrics["D_all"]
    require(
        metrics == source["qualification"]["metrics"] and (moves, depth) == (endpoint["moves"], endpoint["depth"]),
        f"Replayed metrics for {job}",
    )
    if level in ("A1", "A2"):
        require(metrics["D_med"] == context.precedence_view.g2 + moves and metrics["p"] <= 1, f"Serial schedule for {job}")
    lower, upper = (Fraction(endpoint[k]) for k in ("cost_lower", "cost_upper"))
    require(lower <= upper == moves + prepared.weight * depth, f"Cost interval for {job}")
    interval = target["interval"]
    require((lower, upper) == (Fraction(interval["L_exact"]), Fraction(interval["U_exact"])), f"Adopted interval for {job}")
    require(Fraction(target["lower_source"]["value"]) == lower, f"Archived lower bound for {job}")
    require(endpoint["proved_optimum"] == (lower == upper), f"Proof classification for {job}")
    require(result["certified_full_objective"] == qualification["full_objective_certified"], f"Native certification for {job}")
    if result["certified_full_objective"]:
        report = restore(result["native_report"])
        require(canonical_bytes(report.to_cser()).hex() == result["native_report_cser"], f"Native report bytes for {job}")
        (component,) = report.objective
        require(
            component.label == "C_lambda_all" and component.scale == prepared.weight.denominator
            and Fraction(component.incumbent_value.payload.value, component.scale)
            == Fraction(component.certified_lb.payload.value, component.scale) == lower == upper,
            f"Native objective certificate for {job}",
        )
    return lower, upper


def check_gains(row, intervals, *, singleton):
    require(singleton == row["A1_A2_singleton"], f"Resolver domains for {row['short']}/{row['topology']}")
    for name, first, second in (("A1_A2_gain", "A1", "A2"), ("A2_A3_gain", "A2", "A3")):
        left_lower, left_upper = intervals[first]
        right_lower, right_upper = intervals[second]
        gain = (0, 0) if first == "A1" and singleton else (
            max(Fraction(0), left_lower - right_upper), left_upper - right_lower,
        )
        require(tuple(map(Fraction, row[name])) == gain, f"{name} for {row['short']}/{row['topology']}")
    left_lower, left_upper = intervals["A2"]
    right_lower, right_upper = intervals["A3"]
    relative = (max(Fraction(0), 1 - right_upper / left_lower), 1 - right_lower / left_upper)
    require(tuple(map(Fraction, row["A2_A3_relative_gain"])) == relative, f"Relative gain for {row['short']}/{row['topology']}")


def verify_study(inputs):
    verify_contract(DATA / "r1-contract.json")
    paper = read_pinned(DATA / "central-evidence.json", EVIDENCE_SHA256)
    entries = read_pinned(DATA / "archive-index.json", INDEX_SHA256)["jobs"]
    rows = paper["input_rows"]
    cases = {r["case"]: r for r in inputs["circuits"]}
    population = [(row["short"], row["topology"]) for row in rows]
    require(len(population) == 52 and set(population) == {(case, topo) for case in cases for topo in TOPOLOGIES}, "Reference study population")
    targets = {ep["job"] for row in rows for ep in row["endpoints"].values()}
    sources = {ep["upper_witness_job"] for row in rows for ep in row["endpoints"].values()}
    require(len(targets) == 156, "Central request count")
    receipts = load_archive(entries, targets | sources)
    projections = placement_projections()
    closed = Counter()
    witnesses = 0
    weights = {}
    for row in rows:
        descriptor = cases[row["short"]]
        require(descriptor["candidate_ref"] == row["circuit"], f"Input descriptor for {row['short']}")
        prepared = prepare_input(descriptor, inputs["generator_provenance"], row["topology"], projections)
        require(prepared.weight == Fraction(row["weight"]), f"Reference weight for {row['short']}")
        weights[descriptor["width"]] = str(prepared.weight)
        routed_snapshot = context_snapshot(prepared.context)
        intervals = {}
        for level in LEVELS:
            intervals[level] = check_endpoint(
                row, level, prepared, routed_snapshot, receipts, circuit_id=descriptor["circuit_id"],
            )
            closed[level] += intervals[level][0] == intervals[level][1]
            witnesses += 1
        check_gains(row, intervals, singleton=prepared.context.precedence_view.f_multi == 0)

    require(dict(closed) == paper["proved_optimum_counts"], "Counts of proved optima")
    clock_compliant = sum(entries[str(job)]["qualification"]["scientific_clock_resource_compliant"] for job in targets)
    require(clock_compliant == 115, "Archive clock-compliant count")
    return {
        "verified_contexts": len(rows),
        "verified_A1_prescriptions": len(rows),
        "reference_weights": weights,
        "archived_receipt_pairs": len(receipts),
        "witness_replays": witnesses,
        "adjacent_absolute_gains": 2 * len(rows),
        "A2_A3_relative_gains": len(rows),
        "proved_optima": dict(closed),
        "closed_intervals": sum(closed.values()),
        "open_intervals": len(targets) - sum(closed.values()),
        "original_clock_compliant": clock_compliant,
    }


def smoke():
    from mrdc.compile import LogicalCircuitData, LogicalOpData
    from mrdc.milp_backend import certified_tuple, is_certified_milp_tuple, solve_milp
    from mrdc.production import baseline_attempt
    from mrdc.topology import retained_patch, view

    topology = view(retained_patch("p01_320_existence").architecture)
    logical = LogicalCircuitData(2, (LogicalOpData("cz", (0, 1)),))
    context = build_context(logical, topology, ((0, 0), (1, 1)))
    baseline = baseline_attempt(context, h_base=2)
    require(baseline.branch.formed, "Single-CZ baseline")
    prepared = PreparedInput("single-cz", "p01_320_existence", context, Fraction(1, 2), baseline.branch.prescription)
    request = make_request(prepared, 10_000)
    floor = cover_floor(context)
    results = {}
    with TemporaryDirectory(prefix="mrdc-smoke-") as scratch:
        for level in LEVELS:
            restrictions = spec_for(level, prescription=prepared.prescription if level == "A1" else None).restrictions
            cp_sat = solve_and_verify(prepared, request, level, floor, Path(scratch) / level)
            milp = solve_milp(context, request, restrictions=restrictions)
            require(cp_sat.get("certified") and is_certified_milp_tuple(milp), f"Single-CZ certificates for {level}")
            require((cp_sat["moves"], cp_sat["depth"], cp_sat["cost"]) == (2, 3, "7/2"), f"Single-CZ CP-SAT result for {level}")
            require(certified_tuple(milp) == (("C_lambda_all", 7),), f"Single-CZ MILP result for {level}")
            require(metric_values(milp.replay)["D_all"] == 3, f"Single-CZ MILP replay for {level}")
            results[level] = {"moves": 2, "depth": 3, "cost": "7/2", "CP-SAT": "proven_optimal", "MILP": "proven_optimal"}
    return {"fixture": "single-cz", "lambda": "1/2", "results": results}
