"""Prepare circuit inputs and solve a weighted scheduling request."""

from dataclasses import asdict, dataclass
from fractions import Fraction
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
from platform import python_version

from mrdc.bounds import move_floor, pair_cover_number, vertex_cover_number
from mrdc.bounds_data import interaction_support, resolver_domains
from mrdc.compile import (
    LogicalCircuitData,
    LogicalOpData,
    build_instance,
    build_stage2_dag,
    normalise_logical,
    preprocess_routed,
    route_logical,
)
from mrdc.execution import (
    ExecutionConfig,
    ObjectiveExecution,
    context_snapshot,
    snapshot,
    verify_contract,
    verify_execution,
)
from mrdc.production import baseline_attempt, render_lambda_reference
from mrdc.production_contracts import projection_bytes
from mrdc.production_layouts import (
    DevelopmentSyntheticSpec,
    generate_development,
    standard,
    standard_configuration,
)
from mrdc.qasm import normalise_to_logical, parse_qasm3
from mrdc.replay import ReplayContext
from mrdc.restriction_spec import spec_for
from mrdc.restrictions import solve_level_budgeted
from mrdc.solver import CutPlan, StrengtheningPolicy, is_certified_exact_tuple
from mrdc.solver_policy import OptimisationRequest, SolverSettings
from mrdc.topology import retained_patch, view


ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
TOPOLOGIES = {
    "HC": "p04_320_study36",
    "RI": "p05_421_study36",
    "TR": "p06_631_study36",
    "CT": "p07_420_control36",
}
LEVELS = ("A1", "A2", "A3")
POLICY = StrengtheningPolicy(
    tighten_horizon=True,
    cuts=CutPlan(contiguous_prefix=True, critical_path=True, mediated_depth=True),
    hint=True,
)
PACKAGES = ("qiskit", "rustworkx", "ortools", "numpy", "scipy")
AUXILIARY_LIMIT_MS = 10_000


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_data(name):
    return json.loads((DATA / name).read_bytes())


def placement_projections():
    declared = load_data("placement-producer.json")
    measured = {
        **declared,
        "configuration": standard_configuration(),
        "packages": {"python": python_version(), **{name: version(name) for name in PACKAGES}},
        "source_hashes": {
            name: sha256((ROOT / name).read_bytes()).hexdigest()
            for name in declared["source_hashes"]
        },
    }
    return declared, measured


def logical_circuit(descriptor, generator_provenance):
    source = descriptor["source"]
    case = descriptor["case"]
    if source["kind"] == "qasm3":
        text = source["text"]
        require(sha256(text.encode("utf-8")).hexdigest() == source["sha256"], f"QASM checksum for {case}")
        logical = normalise_to_logical(parse_qasm3(text))
    else:
        require(source["kind"] == "synthetic", f"Unknown input kind for {case}")
        spec = DevelopmentSyntheticSpec(**source["spec"])
        fixture = generate_development(spec, provenance=generator_provenance)
        require(fixture.checksum == source["checksum"], f"Synthetic fixture checksum for {case}")
        logical = LogicalCircuitData(
            spec.width,
            tuple(LogicalOpData("cz", tuple(pair)) for pair in fixture.data["gate_sequence"]),
        )
    require(logical.n_logical_qubits == descriptor["width"], f"Logical width for {case}")
    circuit = normalise_logical(logical).circuit
    require(circuit.content_hash() == descriptor["circuit_id"], f"Normalized circuit identity for {case}")
    return logical, circuit


def build_context(logical, topology, placement):
    route = route_logical(logical, topology, placement)
    dag = build_stage2_dag(preprocess_routed(route.report))
    instance = build_instance(topology.architecture, route.report, dag)
    context = ReplayContext(topology.architecture, instance)
    precedence = context.precedence_view
    require(precedence.t_safe == max(1, precedence.g1 + 3 * precedence.g2), "Safe horizon drift")
    require(precedence.g_swap == 3 * route.n_swap, "SWAP expansion drift")
    return context


def reference_weight(width):
    return render_lambda_reference(
        instance_id=f"r30-width-{width}",
        logical_width=width,
        tau_med=Fraction(92, 10**9),
        t_eff=Fraction(33, 10**6),
        f_mm=Fraction(247, 250),
        device_policy="FROZEN_DEVICE_REFERENCE_EQ_LAMBDA_GENERAL",
        authority_ref="R30_REFERENCE_CONSTANTS",
    ).value


@dataclass(frozen=True)
class PreparedInput:
    case: str
    topology: str
    context: ReplayContext
    weight: Fraction
    prescription: tuple


def prepare_input(descriptor, generator_provenance, topology_name, projections):
    logical, circuit = logical_circuit(descriptor, generator_provenance)
    topology = view(retained_patch(TOPOLOGIES[topology_name]).architecture)
    declared, measured = projections
    result = standard(circuit, topology, declared=declared, measured=measured, observe=lambda *_: None)
    placement = result.reload(circuit, topology, checksum=result.checksum)
    require(placement is not None, f"STANDARD layout unavailable for {descriptor['case']}/{topology_name}")
    context = build_context(logical, topology, tuple((q.value, p.value) for q, p in placement.pairs))
    baseline = baseline_attempt(context, h_base=2)
    require(baseline.branch.formed, f"A1 unavailable for {descriptor['case']}/{topology_name}")
    return PreparedInput(
        descriptor["case"], topology_name, context,
        reference_weight(logical.n_logical_qubits), baseline.branch.prescription,
    )


def make_request(prepared, time_limit_ms):
    settings = SolverSettings(workers=1, seed=0, time_limit_ms=time_limit_ms)
    return OptimisationRequest("central_objective", prepared.weight, prepared.context.precedence_view.t_safe, settings)


def cover_floor(context):
    settings = SolverSettings(workers=1, seed=0, time_limit_ms=AUXILIARY_LIMIT_MS)
    support = interaction_support(context)
    vertex = vertex_cover_number(support, settings)
    pair = pair_cover_number(support, resolver_domains(context, support), settings)
    return move_floor(vertex, pair)


def solve_and_verify(prepared, request, level, floor, attempt_dir):
    """Publish a fresh attempt under one shared objective clock and verify its receipts."""
    verify_contract(DATA / "r1-contract.json")
    prescription = prepared.prescription if level == "A1" else None
    spec = spec_for(level, prescription=prescription)
    job = {
        "type": "R30DemonstrationRequest",
        "schema_version": 1,
        "context": context_snapshot(prepared.context),
        "level": level,
        "restrictions": snapshot(spec.restrictions),
        "request": snapshot(request),
        "policy": asdict(POLICY),
        "move_floor": asdict(floor),
    }
    limit = request.settings.time_limit_ms
    config = ExecutionConfig(limit, 60_000, limit + 720_000)
    execution = ObjectiveExecution(
        sha256(projection_bytes(job)).hexdigest(), attempt_dir, config,
        provenance={"purpose": "R30_REPRODUCTION", "case": prepared.case, "topology": prepared.topology},
    )
    attempt = solve_level_budgeted(
        prepared.context, request, level=level, prescription=prescription,
        move_floor=floor, policy=POLICY, execution=execution,
    )
    check = verify_execution(attempt_dir)
    require(check["verification"] == "VALID" and check["complete_result"], f"Receipt check for {level}")
    native = attempt.native_result
    result = {
        "level": level,
        "phase": attempt.evidence.payload["phase"],
        "resource_compliant": attempt.evidence.payload["timing"]["resource_compliant"],
        "receipt_verification": check["verification"],
        "certified": False,
    }
    if native is None:
        return result
    outcome = native.outcome
    result.update(status=outcome.report.status, effective_horizon=native.horizon.value)
    component = outcome.report.objective[0]
    if component.certified_lb.tag == "val":
        result["native_lower_cost"] = str(Fraction(component.certified_lb.payload.value, component.scale))
    if outcome.replay is not None:
        moves, depth = (v.payload.value for v in outcome.replay.metrics[:2])
        result.update(
            moves=moves, depth=depth, cost=str(moves + prepared.weight * depth),
            replay=outcome.replay.verdict.tag, certified=is_certified_exact_tuple(outcome),
        )
    return result
