from __future__ import annotations
from dataclasses import dataclass
from mrdc.errors import StructuralValidationError as _restrictions_post_StructuralValidationError
from mrdc.model_instance import (
    ResonatorId as _restrictions_post_ResonatorId,
    RoutedGateId as _restrictions_post_RoutedGateId,
)
from mrdc.restriction_spec import RestrictionSpec as _restrictions_post_RestrictionSpec
from mrdc.restriction_spec import require_ablation_level as _restrictions_post_require_ablation_level
from mrdc.topology import TopologyView as _restrictions_post_TopologyView


def _restrictions_post_sve(type_name, rule_id, detail):
    """The frozen M1 structural error, constructed with KEYWORD arguments."""
    return _restrictions_post_StructuralValidationError(type_name=type_name, rule_id=rule_id, detail=detail)


def _restrictions_post_require_count(value, field, type_name):
    """A posted-constraint count: a strict, non-negative ``int``.

    ``bool`` is refused even though ``True == 1``: a count is a
    measurement, and a boolean reaching this slot means a caller reported
    *whether* something was posted where the contract asks *how many*.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise _restrictions_post_sve(type_name, 'M8B-BIND-TYPE', f'{field} must be a strict int, not {type(value).__name__}')
    if value < 0:
        raise _restrictions_post_sve(type_name, 'M8B-BIND-TYPE', f'{field} counts constraints actually posted and is never negative, not {value}')


@dataclass(frozen=True)
class RestrictionReport:
    """Exact posted-constraint counts per family and level.

    Unrequested and requested-vacuous families both report zero; the specification
    records which was requested. Counts equal actual proto constraint deltas, not
    capacities or estimates; no solver/performance facts are reported.
    """
    level: str
    serialisation_posted: int
    separation_posted: int
    prescription_posted: int

    def __post_init__(self) -> None:
        _restrictions_post_require_ablation_level(self.level, type_name='RestrictionReport')
        _restrictions_post_require_count(self.serialisation_posted, 'serialisation_posted', 'RestrictionReport')
        _restrictions_post_require_count(self.separation_posted, 'separation_posted', 'RestrictionReport')
        _restrictions_post_require_count(self.prescription_posted, 'prescription_posted', 'RestrictionReport')


def post_serialisation(model):
    """Post one global sum_r occupancy(r,l)<=1 per layer; no new variable (thesis:778)."""
    posted = 0
    for layer in range(model.horizon):
        model.handle.add(sum((model.occupancy(resonator, layer) for resonator in model.resonators)) <= 1)
        posted += 1
    return posted


def _restrictions_post_intersecting_pairs(model, topology_view):
    """Read each cell once and enumerate ascending r<r' intersecting pairs exactly once."""
    cells = {resonator: frozenset((qubit.value for qubit in topology_view.cell(_restrictions_post_ResonatorId(resonator)))) for resonator in model.resonators}
    pairs = []
    ordered = tuple(model.resonators)
    for first in range(len(ordered)):
        for second in range(first + 1, len(ordered)):
            left, right = (ordered[first], ordered[second])
            if cells[left] & cells[right]:
                pairs.append((left, right))
    return tuple(pairs)


def post_separation(model, topology_view):
    """Post occupancy(r,l)+occupancy(r',l)<=1 only for intersecting cell pairs (thesis:779).

    Each unordered pair appears once per layer. Disjoint cells remain unconstrained.
    Require the topology/model architecture binding; return the exact posted count.
    """
    if not isinstance(topology_view, _restrictions_post_TopologyView):
        raise _restrictions_post_sve('post_separation', 'M8B-BIND-TYPE', f'topology_view must be the frozen M2 TopologyView, not {type(topology_view).__name__}; cell membership is read from M2 and never reproduced here')
    if topology_view.n_resonators != len(model.resonators):
        raise _restrictions_post_sve('post_separation', 'M8B-BIND-TYPE', f'topology_view declares {topology_view.n_resonators} resonators but the model was built over {len(model.resonators)}; a view of another architecture would enumerate the wrong intersecting pairs and post a different restriction without failing')
    posted = 0
    pairs = _restrictions_post_intersecting_pairs(model, topology_view)
    for layer in range(model.horizon):
        for left, right in pairs:
            model.handle.add(model.occupancy(left, layer) + model.occupancy(right, layer) <= 1)
            posted += 1
    return posted


def _restrictions_post_prescribed_by_gate(prescription):
    """Structurally bind a typed tuple prescription, consuming supplied resolvers unchanged.

    Independent Restrictions/replay own semantic validation. Intended baseline A1
    input is already total and admissible from resolver_prescription; ownership
    does not imply replay ran before posting. No semantic guarantee is made for
    malformed raw direct-caller prescriptions, and no alternative error is minted.
    """
    if not isinstance(prescription, tuple):
        raise _restrictions_post_sve('post_prescription', 'M8B-BIND-TYPE', f'prescription must be the frozen tuple of (RoutedGateId, ResonatorId) pairs, not {type(prescription).__name__}')
    prescribed = {}
    for entry in prescription:
        if not (isinstance(entry, tuple) and len(entry) == 2):
            raise _restrictions_post_sve('post_prescription', 'M8B-BIND-TYPE', 'each prescription entry is a (RoutedGateId, ResonatorId) pair')
        gate_id, resonator = entry
        if not isinstance(gate_id, _restrictions_post_RoutedGateId) or not isinstance(resonator, _restrictions_post_ResonatorId):
            raise _restrictions_post_sve('post_prescription', 'M8B-BIND-TYPE', f'prescription pairs must be typed (RoutedGateId, ResonatorId) values, not ({type(gate_id).__name__}, {type(resonator).__name__})')
        prescribed[gate_id.value] = resonator.value
    return prescribed


def post_prescription(model, prescription):
    """Disable every alternative resolver variable, consuming rho exactly (thesis:780).

    Do not force the chosen resolver at all layers: core coupling activates it
    only where the gate executes. Singleton resolver domains post nothing.
    Return the exact constraint count; choose no resolver here.
    """
    prescribed = _restrictions_post_prescribed_by_gate(prescription)
    posted = 0
    for position, gate in enumerate(model.mediated):
        chosen = prescribed[gate]
        for resonator in model.resolvers[position]:
            if resonator == chosen:
                continue
            for layer in range(model.horizon):
                model.handle.add(model.resolver(gate, resonator, layer) == 0)
                posted += 1
    return posted


def post_restrictions(model, spec, *, topology_view):
    """Post only the specification's enabled families, using its restriction object.

    A1 posts F_ser/F_res; A2 F_ser; A3 nothing. No level activates F_sep, whose
    primitive remains independent. Disabled posters are not called. Final replay
    uses this same declaration; report actual counts from each poster.
    """
    if not isinstance(spec, _restrictions_post_RestrictionSpec):
        raise _restrictions_post_sve('post_restrictions', 'M8B-BIND-TYPE', f'spec must be the M8b RestrictionSpec that carries the M4 Restrictions authority, not {type(spec).__name__}')
    restrictions = spec.restrictions
    serialisation_posted = 0
    if restrictions.serialised:
        serialisation_posted = post_serialisation(model)
    separation_posted = 0
    if restrictions.separated:
        separation_posted = post_separation(model, topology_view)
    prescription_posted = 0
    if restrictions.resolver_prescription is not None:
        prescription_posted = post_prescription(model, restrictions.resolver_prescription)
    return RestrictionReport(level=spec.level, serialisation_posted=serialisation_posted, separation_posted=separation_posted, prescription_posted=prescription_posted)


from mrdc.canonical import VSTATE_INCUMBENT_DIAG as _restrictions_seed_VSTATE_INCUMBENT_DIAG
from mrdc.errors import StructuralValidationError as _restrictions_seed_StructuralValidationError
from mrdc.model_instance import (
    PhysicalQubitId as _restrictions_seed_PhysicalQubitId,
    ResonatorId as _restrictions_seed_ResonatorId,
)
from mrdc.model_instance import (
    GateOp as _restrictions_seed_GateOp,
    Layer as _restrictions_seed_Layer,
    Load as _restrictions_seed_Load,
    Schedule as _restrictions_seed_Schedule,
    Unload as _restrictions_seed_Unload,
)
Schedule = _restrictions_seed_Schedule
from mrdc.replay import (
    METRIC_LABEL_INCUMBENT as _restrictions_seed_METRIC_LABEL_INCUMBENT,
    replay as _restrictions_seed_replay,
)
from mrdc.restriction_spec import RestrictionSpec as _restrictions_seed_RestrictionSpec
RestrictionSpec = _restrictions_seed_RestrictionSpec
from mrdc.strengthening_policy import SeedMetrics as _restrictions_seed_SeedMetrics
SeedMetrics = _restrictions_seed_SeedMetrics
_restrictions_seed_TYPE_NAME = 'RestrictedSeed'
_restrictions_seed_SEED_METRIC_M = 0
_restrictions_seed_SEED_METRIC_D_ALL = 1
_restrictions_seed_SEED_METRIC_D_MED = 2


def _restrictions_seed_sve(rule_id, detail):
    """The frozen M1 structural error, constructed with KEYWORD arguments.

    ``StructuralValidationError`` is a ``kw_only`` frozen dataclass, so a
    positional construction raises ``TypeError`` rather than producing a
    structured refusal. Every raise in this module goes through here.
    """
    return _restrictions_seed_StructuralValidationError(type_name=_restrictions_seed_TYPE_NAME, rule_id=rule_id, detail=detail)


@dataclass(frozen=True)
class RestrictedSeed:
    """Spec and replayed witness by identity plus reused objective-independent SeedMetrics."""
    spec: RestrictionSpec
    witness: Schedule
    metrics: SeedMetrics


def _restrictions_seed_prescribed_resolvers(spec):
    """Lookup-only mapping from the spec's prescription, or None; never iterate it into witness order."""
    prescription = spec.restrictions.resolver_prescription
    if prescription is None:
        return None
    return {gate.value: resonator.value for gate, resonator in prescription}


def _restrictions_seed_legal_pairs(precedence, topology, gate, freeze):
    """Enumerate legal stable-id endpoint/resolver pairs using R_g and compatibility.

    Apply a prescription before selection. A missing prescribed gate yields an
    empty set, never an unrestricted fallback. Preserve upstream enumeration order.
    """
    resolvers = precedence.resolver_set(gate)
    if freeze is not None:
        prescribed = freeze.get(gate.value)
        if prescribed is None:
            return []
        resolvers = tuple((resolver for resolver in resolvers if resolver.value == prescribed))
    pairs = []
    for endpoint in precedence.support(gate):
        compatible = topology.compat(endpoint)
        for resolver in resolvers:
            if resolver in compatible:
                pairs.append((endpoint.value, resolver.value))
    return pairs


def _restrictions_seed_freeze_phrase(gate, freeze):
    """Describe the prescribed-resolver failure without inventing a separate scientific refusal."""
    if freeze is None:
        return 'any resolver of R_g'
    prescribed = freeze.get(gate.value)
    if prescribed is None:
        return 'rho(g) ABSENT from the prescription'
    return f'rho(g) = resonator {prescribed}'


def _restrictions_seed_choose_pair(precedence, topology, gate, freeze):
    """Choose the minimum legal stable-id pair; a prescription fixes the resolver before endpoint choice."""
    pairs = _restrictions_seed_legal_pairs(precedence, topology, gate, freeze)
    if not pairs:
        raise _restrictions_seed_sve('M8B-SEED-NO-LEGAL-PAIR', f"mediated gate {gate.value} admits no legal ({_restrictions_seed_freeze_phrase(gate, freeze)}, moved endpoint) pair. For a valid specification at T_safe this cannot happen -- rho(g) lies in R_g by the prescription's admissibility and R_g is exactly the set of resonators that can serve the gate, so a compatible endpoint exists. This is a broken premise, not an infeasibility: no model was built and no solve was attempted, so nothing here is a statement about whether a restricted schedule exists")
    return min(pairs)


def _restrictions_seed_serial_witness(precedence, topology, freeze):
    """Use upstream emission order; 1Q takes one layer, mediated load/gate/unload three with same-anchor return."""
    gates = precedence.emission_order()
    mediated = [False] * len(gates)
    for gate in precedence.mediated_gates():
        mediated[gate.value] = True
    layers = []
    for gate in gates:
        if not mediated[gate.value]:
            layers.append(_restrictions_seed_Layer([_restrictions_seed_GateOp(gate)]))
            continue
        endpoint_id, resolver_id = _restrictions_seed_choose_pair(precedence, topology, gate, freeze)
        endpoint = _restrictions_seed_PhysicalQubitId(endpoint_id)
        resolver = _restrictions_seed_ResonatorId(resolver_id)
        layers.append(_restrictions_seed_Layer([_restrictions_seed_Load(endpoint, resolver)]))
        layers.append(_restrictions_seed_Layer([_restrictions_seed_GateOp(gate)]))
        layers.append(_restrictions_seed_Layer([_restrictions_seed_Unload(endpoint, resolver)]))
    return _restrictions_seed_Schedule(layers)


def _restrictions_seed_metric_int(metrics, slot, name):
    """Read one exact incumbent_diag metric after a valid incumbent-labelled replay.

    Valid replay implies slots 0/1/2 are present. The assertion checks that existing
    upstream coupling; it is an internal invariant, not a second input validator.
    """
    metric = metrics[slot]
    assert metric.tag == _restrictions_seed_VSTATE_INCUMBENT_DIAG, f'replayed metric slot {slot} ({name}) carries tag {metric.tag!r} on a VALID replay under the incumbent label; M4 gates this slot on tier W, which cannot be false without a failing check and hence an invalid verdict'
    return metric.payload.value


def build_restricted_seed(context, spec):
    """Construct/replay one spec-admissible witness; refuse illegal pairs or rejected replay as defects."""
    witness = _restrictions_seed_serial_witness(context.precedence_view, context.topology_view, _restrictions_seed_prescribed_resolvers(spec))
    report = _restrictions_seed_replay(context, witness, spec.restrictions, metric_label=_restrictions_seed_METRIC_LABEL_INCUMBENT)
    if report.verdict.tag != 'valid':
        codes = ', '.join((item.value for item in report.verdict.payload.items))
        raise _restrictions_seed_sve('M8B-INTERNAL-WITNESS-REPLAY-INVALID', f"the restriction-admissible serial witness failed frozen M4 replay validation at level {spec.level}: {codes}. Replay-validity under the level's own restriction triple is this seed's acceptance condition and is guaranteed by the constructive-feasibility theorem, so this is an M8b construction defect -- it is never returned as an invalid seed, never converted into a solver status, and never repaired heuristically")
    metrics = report.metrics
    return RestrictedSeed(spec=spec, witness=witness, metrics=_restrictions_seed_SeedMetrics(m=_restrictions_seed_metric_int(metrics, _restrictions_seed_SEED_METRIC_M, 'm'), d_all=_restrictions_seed_metric_int(metrics, _restrictions_seed_SEED_METRIC_D_ALL, 'D_all'), d_med=_restrictions_seed_metric_int(metrics, _restrictions_seed_SEED_METRIC_D_MED, 'D_med'), layers=len(witness.layers)))


from mrdc.execution import (
    objective_job as _restrictions_levels_objective_job,
    execution_call as _restrictions_levels_execution_call,
)
import dataclasses
from mrdc.canonical import (
    CInt as _restrictions_levels_CInt,
    vstate_unavail as _restrictions_levels_vstate_unavail,
    vstate_val as _restrictions_levels_vstate_val,
)
from mrdc.errors import StructuralValidationError as _restrictions_levels_StructuralValidationError
from mrdc.cp import build_model as _restrictions_levels_build_model
from mrdc.model_instance import (
    SolverObjectiveComponent as _restrictions_levels_SolverObjectiveComponent,
    SolverReport as _restrictions_levels_SolverReport,
)
from mrdc.solver import (
    OptimisationOutcome as _restrictions_levels_OptimisationOutcome,
    StageSolverNative as _restrictions_levels_StageSolverNative,
    compose_stages as _restrictions_levels_compose_stages,
    lawful_metric_label as _restrictions_levels_lawful_metric_label,
    replayed_component_value as _restrictions_levels_replayed_component_value,
    stage_equality as _restrictions_levels_stage_equality,
    vstate_is_present as _restrictions_levels_vstate_is_present,
)
OptimisationOutcome = _restrictions_levels_OptimisationOutcome
from mrdc.solver import solve as _restrictions_levels_solve
from mrdc.solver import build_objective as _restrictions_levels_build_objective
from mrdc.solver_policy import (
    FAMILY_CENTRAL_OBJECTIVE as _restrictions_levels_FAMILY_CENTRAL_OBJECTIVE,
    _optimisation_vocabulary_STATUS_INFEASIBLE as _restrictions_levels_STATUS_INFEASIBLE,
    STATUS_PROVEN_OPTIMAL as _restrictions_levels_STATUS_PROVEN_OPTIMAL,
)
from mrdc.replay import replay as _restrictions_levels_replay
_restrictions_levels_RestrictionReport = RestrictionReport
_restrictions_levels_post_restrictions = post_restrictions
RestrictionReport = _restrictions_levels_RestrictionReport
_restrictions_levels_RestrictedSeed = RestrictedSeed
_restrictions_levels_build_restricted_seed = build_restricted_seed
RestrictedSeed = _restrictions_levels_RestrictedSeed
from mrdc.restriction_spec import (
    RestrictionSpec as _restrictions_levels_RestrictionSpec,
    spec_for as _restrictions_levels_spec_for,
)
RestrictionSpec = _restrictions_levels_RestrictionSpec
from mrdc.restriction_spec import LEVEL_A3 as _restrictions_levels_LEVEL_A3
from mrdc.solver import (
    CutReport as _restrictions_levels_CutReport,
    install_hint as _restrictions_levels_install_hint,
    post_all as _restrictions_levels_post_all,
)
CutReport = _restrictions_levels_CutReport
from mrdc.strengthening_policy import (
    TightenedHorizon as _restrictions_levels_TightenedHorizon,
    tighten as _restrictions_levels_tighten,
)
TightenedHorizon = _restrictions_levels_TightenedHorizon
from mrdc.strengthening_policy import SerialSeed as _restrictions_levels_SerialSeed
SerialSeed = _restrictions_levels_SerialSeed
from mrdc.solver import solve_strengthened as _restrictions_levels_solve_strengthened
from mrdc.strengthening_policy import HORIZON_SAFE as _restrictions_levels_HORIZON_SAFE
_restrictions_levels_TYPE_NAME = 'LevelOutcome'


def _restrictions_levels_sve(rule_id, detail):
    """The frozen M1 structural error, constructed with KEYWORD arguments.

    ``StructuralValidationError`` is a ``kw_only`` frozen dataclass, so a
    positional construction raises ``TypeError`` rather than producing a
    structured refusal. Every raise in this module goes through here.
    """
    return _restrictions_levels_StructuralValidationError(type_name=_restrictions_levels_TYPE_NAME, rule_id=rule_id, detail=detail)


@dataclass(frozen=True)
class LevelOutcome:
    """Level specification, optimisation outcome, horizon/cut/seed records and posted counts.

    Relay already-validated values without a second certification guard. Spec is
    preserved by identity; A1/A2 consume RestrictedSeed, A3 consumes SerialSeed.
    A3 has zero posted counts. Certification is the optimisation predicate, not
    an extra flag here; runtime/performance claims are absent.
    """
    spec: RestrictionSpec
    outcome: OptimisationOutcome
    horizon: TightenedHorizon
    cuts: CutReport
    seed: RestrictedSeed | SerialSeed
    restrictions: RestrictionReport


def _restrictions_levels_certify_under_restrictions(context, request, spec, status, witness, components):
    """Replay the selected witness once under the specification's exact restriction object.

    Use existing lawful label, presence and replayed-objective derivations. Reject
    invalid witnesses or incumbent mismatches as defects; never correct solver
    values from replay or downgrade the disagreement to a status.
    """
    metric_label = _restrictions_levels_lawful_metric_label(status)
    report = _restrictions_levels_replay(context, witness, spec.restrictions, metric_label=metric_label)
    if report.verdict.tag != 'valid':
        codes = ', '.join((item.value for item in report.verdict.payload.items))
        raise _restrictions_levels_sve('M8B-INTERNAL-WITNESS-REPLAY-INVALID', f"the solver returned a witness the frozen M4 validator rejected under level {spec.level}'s own restriction triple: {codes}. M8b's restricted certification claim rests on the returned witness being replay-valid at that level, so this is a defect in what the restricted orchestration produced -- never a scientific status, never a restricted infeasibility, and never downgraded to either")
    for component in components:
        if not _restrictions_levels_vstate_is_present(component.incumbent_value, what=f"reported component {component.label!r}'s incumbent", type_name=_restrictions_levels_TYPE_NAME):
            continue
        reported = component.incumbent_value.payload.value
        derived = _restrictions_levels_replayed_component_value(component.label, component.scale, report.metrics, request)
        if derived != reported:
            raise _restrictions_levels_sve('M8B-INTERNAL-OBJECTIVE-WITNESS-MISMATCH', f"component {component.label!r} was reported as {reported} at scale {component.scale}, but the returned witness replays to {derived} under level {spec.level}. The reported objective must be reproducible from the witness that was returned; a disagreement is an M8b defect and the solver's value is never corrected from the replay")
    return report


def _restrictions_levels_certify_scalar_restricted(context, request, spec, component, outcome):
    """Relay scalar solver facts through public M1 report constructors, without arithmetic.

    Arity/stages are one; VState slots retain their values and post-presolve counts
    remain unavailable. Replay/cross-check once with a witness, zero times without.
    """
    reported = (_restrictions_levels_SolverObjectiveComponent(label=component.label, scale=component.scale, certified_lb=outcome.certified_lb, incumbent_value=outcome.incumbent_value),)
    report = _restrictions_levels_SolverReport(status=outcome.status, objective=reported, timeout=outcome.timeout, runtime_ms=outcome.runtime_ms, workers=request.settings.workers, vars_generated=_restrictions_levels_vstate_val(_restrictions_levels_CInt(outcome.vars_generated)), constraints_generated=_restrictions_levels_vstate_val(_restrictions_levels_CInt(outcome.constraints_generated)), vars_post_presolve=_restrictions_levels_vstate_unavail(), constraints_post_presolve=_restrictions_levels_vstate_unavail())
    replay_report = None
    if outcome.witness is not None:
        replay_report = _restrictions_levels_certify_under_restrictions(context, request, spec, outcome.status, outcome.witness, reported)
    return _restrictions_levels_OptimisationOutcome(request=request, report=report, witness=outcome.witness, replay=replay_report, declared_arity=1, stages_completed=1, stage_statuses=(outcome.status,), stage_solver_native=(_restrictions_levels_StageSolverNative(runtime_ms=outcome.runtime_ms, vars_generated=outcome.vars_generated, constraints_generated=outcome.constraints_generated),))


def _restrictions_levels_solve_lexicographic_restricted(context, request, spec, *, components_1, outcome_1, move_floor, policy, execution=None):
    """Use a fresh restricted/cut model for each stage and the existing stage composer.

    Stage two requires proven-optimal stage one and fixes its primary exactly.
    Post the same authoritative restriction/cut values; hint stage one only.
    Composition owns status, returned witness and certification semantics.
    """
    outcomes = (outcome_1,)
    settings = (request.settings,)
    if outcome_1.status == _restrictions_levels_STATUS_PROVEN_OPTIMAL:
        primary_optimum = outcome_1.incumbent_value.payload.value
        model_2 = _restrictions_levels_execution_call(_restrictions_levels_build_model, execution, context, horizon=request.horizon)
        _restrictions_levels_post_restrictions(model_2, spec, topology_view=context.topology_view)
        _restrictions_levels_post_all(model_2, plan=policy.cuts, precedence_view=context.precedence_view, m_lb=move_floor.m_lb)
        components_2 = _restrictions_levels_build_objective(model_2, request)
        _restrictions_levels_stage_equality(model_2, components_2[0], primary_optimum)
        outcomes += (_restrictions_levels_execution_call(_restrictions_levels_solve, execution, model_2, request, components_2[1]),)
        settings += (request.settings,)
    composition = _restrictions_levels_execution_call(_restrictions_levels_compose_stages, execution, request, components_1, outcomes, settings)
    replay_report = None
    if composition.returned_witness is not None:
        replay_report = _restrictions_levels_certify_under_restrictions(context, request, spec, composition.status, composition.returned_witness, composition.report.objective)
    return _restrictions_levels_OptimisationOutcome(request=request, report=composition.report, witness=composition.returned_witness, replay=replay_report, declared_arity=composition.declared_arity, stages_completed=composition.stages_completed, stage_statuses=composition.stage_statuses, stage_solver_native=composition.stage_solver_native)


def _restrictions_levels_solve_identity_level(context, request, spec, *, move_floor, policy, execution=None):
    """Delegate A3 once; relay outcome/horizon/cuts/seed by identity and report zero restrictions."""
    strengthened = _restrictions_levels_execution_call(_restrictions_levels_solve_strengthened, execution, context, request, move_floor=move_floor, policy=policy)
    return LevelOutcome(spec=spec, outcome=strengthened.outcome, horizon=strengthened.horizon, cuts=strengthened.cuts, seed=strengthened.seed, restrictions=_restrictions_levels_RestrictionReport(level=_restrictions_levels_LEVEL_A3, serialisation_posted=0, separation_posted=0, prescription_posted=0))


def solve_level(context, request, *, level, prescription, move_floor, policy) -> LevelOutcome:
    """Released entry point: exact frozen signature and legacy execution."""
    return solve_level_budgeted(context, request, level=level, prescription=prescription, move_floor=move_floor, policy=policy)


@_restrictions_levels_objective_job
def solve_level_budgeted(context, request, *, level, prescription, move_floor, policy, execution=None) -> LevelOutcome:
    """Solve one matching level/prescription at caller-supplied T_safe under its execution budget.

    Bind horizon before any scientific side effect. A3 delegates; A1/A2 construct
    one admissible seed and recompose each stage with the same restrictions/cuts.
    Stage-one infeasibility, rejected final replay and objective mismatch raise
    defects. Malformed prescriptions retain the independent binder's refusals.
    """
    view = context.precedence_view
    t_safe = view.t_safe
    if request.horizon != t_safe:
        raise _restrictions_levels_sve('M8B-BIND-BASE-HORIZON', f'solve_level is the production-T_safe restricted entry point: it requires request.horizon == t_safe, but the request carries {request.horizon} against t_safe = {t_safe}. The ablation claim is literally that A1, A2 and A3 are solved over the SAME base problem, so a level solved at a different base horizon is not comparable with its siblings; a caller wanting a different base horizon uses the unrestricted M8a path')
    spec = _restrictions_levels_spec_for(level, prescription=prescription)
    if spec.level == _restrictions_levels_LEVEL_A3:
        return _restrictions_levels_execution_call(_restrictions_levels_solve_identity_level, execution, context, request, spec, move_floor=move_floor, policy=policy)
    seed = _restrictions_levels_execution_call(_restrictions_levels_build_restricted_seed, execution, context, spec)
    if policy.tighten_horizon:
        horizon = _restrictions_levels_tighten(family=request.objective_family, lam_hat=request.lam_hat, t_safe=t_safe, g1=view.g1, g2=view.g2, m_lb=move_floor.m_lb, metrics=seed.metrics)
    else:
        horizon = _restrictions_levels_TightenedHorizon(value=t_safe, source=_restrictions_levels_HORIZON_SAFE, t_safe=t_safe, applied=False)
    request_prime = dataclasses.replace(request, horizon=horizon.value)
    model_1 = _restrictions_levels_execution_call(_restrictions_levels_build_model, execution, context, horizon=request_prime.horizon)
    restrictions = _restrictions_levels_post_restrictions(model_1, spec, topology_view=context.topology_view)
    cuts = _restrictions_levels_post_all(model_1, plan=policy.cuts, precedence_view=context.precedence_view, m_lb=move_floor.m_lb)
    if policy.hint:
        _restrictions_levels_install_hint(model_1, seed.witness)
    components_1 = _restrictions_levels_build_objective(model_1, request_prime)
    outcome_1 = _restrictions_levels_execution_call(_restrictions_levels_solve, execution, model_1, request_prime, components_1[0])
    if outcome_1.status == _restrictions_levels_STATUS_INFEASIBLE:
        raise _restrictions_levels_sve('M8B-INTERNAL-STRENGTHENED-INFEASIBLE', f'the restricted stage-1 model at level {spec.level} reported INFEASIBLE. For a valid specification at T_safe the restriction-admissible serial seed is a constructive witness, so the restricted feasible set is non-empty; and the contiguous-prefix and mediated-depth cuts are Class B -- dominance-preserving, and not valid inequalities for every raw point -- so this certifies nothing about the restricted set and is never relabelled as a restricted infeasibility or returned as a scientific result')
    if request_prime.objective_family == _restrictions_levels_FAMILY_CENTRAL_OBJECTIVE:
        outcome = _restrictions_levels_certify_scalar_restricted(context, request_prime, spec, components_1[0], outcome_1)
    else:
        outcome = _restrictions_levels_execution_call(_restrictions_levels_solve_lexicographic_restricted, execution, context, request_prime, spec, components_1=components_1, outcome_1=outcome_1, move_floor=move_floor, policy=policy)
    return LevelOutcome(spec=spec, outcome=outcome, horizon=horizon, cuts=cuts, seed=seed, restrictions=restrictions)
