from __future__ import annotations
from typing import NamedTuple
from ortools.sat.python import cp_model
from mrdc.errors import StructuralValidationError as _optimisation_objective_StructuralValidationError
from mrdc.cp import ExactModel as _optimisation_objective_ExactModel
from mrdc.solver_policy import OptimisationRequest as _optimisation_objective_OptimisationRequest
from mrdc.solver_policy import (
    FAMILY_CENTRAL_OBJECTIVE as _optimisation_objective_FAMILY_CENTRAL_OBJECTIVE,
    FAMILY_MOVE_ENDPOINT as _optimisation_objective_FAMILY_MOVE_ENDPOINT,
    FAMILY_PURE_DEPTH as _optimisation_objective_FAMILY_PURE_DEPTH,
    LABEL_DEPTH_ALL as _optimisation_objective_LABEL_DEPTH_ALL,
    LABEL_MOVE_COUNT as _optimisation_objective_LABEL_MOVE_COUNT,
    LABEL_WEIGHTED_ALL as _optimisation_objective_LABEL_WEIGHTED_ALL,
)
_optimisation_objective_TYPE_NAME = 'build_objective'
_optimisation_objective_PRIMITIVE_SCALE = 1


def _optimisation_objective_sve(rule_id, detail):
    return _optimisation_objective_StructuralValidationError(type_name=_optimisation_objective_TYPE_NAME, rule_id=rule_id, detail=detail)


class ObjectiveComponent(NamedTuple):
    """Immutable (expression, scale, label) specification, not a solve result.
    
    The mathematical objective is expression/scale: primitives have scale one and
    the weighted component b_lambda. The expression is unposted and carries no
    incumbent, bound or status.
    """
    expression: object
    scale: int
    label: str


def _optimisation_objective_move_count(model):
    """The `m` component, at scale 1 and under the frozen `m` label."""
    return ObjectiveComponent(expression=model.move_count_expr(), scale=_optimisation_objective_PRIMITIVE_SCALE, label=_optimisation_objective_LABEL_MOVE_COUNT)


def _optimisation_objective_depth_all(model):
    """The `D_all` component, at scale 1 under the frozen `D_all` label."""
    return ObjectiveComponent(expression=model.depth_all_expr(), scale=_optimisation_objective_PRIMITIVE_SCALE, label=_optimisation_objective_LABEL_DEPTH_ALL)


def _optimisation_objective_central_objective(model, lam_hat):
    """`C_{lambda,all}` as the exact integer form `b*m + a*D_all`, scale `b`.

    ``a`` and ``b`` are the numerator and denominator of the request's
    already-validated ``Fraction``: reduced, with ``a >= 0`` and
    ``b > 0``. Both are Python ``int``, both enter the expression as
    integer coefficients, and **no float is constructed anywhere on this
    path**. The ``D_all`` term is emitted even when ``a == 0``, so the
    coefficient rule is one rule for every admissible weight.
    """
    numerator = lam_hat.numerator
    denominator = lam_hat.denominator
    return ObjectiveComponent(expression=cp_model.LinearExpr.weighted_sum([model.move_count_expr(), model.depth_all_expr()], [denominator, numerator]), scale=denominator, label=_optimisation_objective_LABEL_WEIGHTED_ALL)


def build_objective(model, request):
    """The frozen T2 contract: ``(ExactModel, OptimisationRequest)`` to an
    ordered tuple of ``ObjectiveComponent``.

    Returns **two** components for either lexicographic setting, in the
    setting's own order, and **one** for the weighted setting. Pure: it
    emits no constraint, posts no objective, runs no solve and mutates
    neither argument. See the module docstring for the integer form, the
    scale semantics and the boundary this module does not cross.
    """
    if not isinstance(model, _optimisation_objective_ExactModel):
        raise _optimisation_objective_sve('M8-BIND-TYPE', f'model must be the frozen M7 ExactModel, not {type(model).__name__}; M8a builds no encoding of its own and reuses the encoding M4 already validates')
    if not isinstance(request, _optimisation_objective_OptimisationRequest):
        raise _optimisation_objective_sve('M8-BIND-TYPE', f'request must be the frozen OptimisationRequest, not {type(request).__name__}; the objective family, lambda-hat, horizon and settings are stated together or not at all')
    family = request.objective_family
    if family == _optimisation_objective_FAMILY_MOVE_ENDPOINT:
        return (_optimisation_objective_move_count(model), _optimisation_objective_depth_all(model))
    if family == _optimisation_objective_FAMILY_CENTRAL_OBJECTIVE:
        return (_optimisation_objective_central_objective(model, request.lam_hat),)
    if family == _optimisation_objective_FAMILY_PURE_DEPTH:
        return (_optimisation_objective_depth_all(model), _optimisation_objective_move_count(model))
    raise _optimisation_objective_sve('M8-INTERNAL-OBJECTIVE-FAMILY-UNHANDLED', f'no builder is registered for objective family {family!r}; M8a implements exactly the three CODING_PLAN section M8a settings, and an unhandled family is an M8 internal defect rather than a scientific result')


import math
from dataclasses import dataclass
from fractions import Fraction
from ortools.sat.python import cp_model_helper
from mrdc.canonical import (
    CInt as _optimisation_driver_CInt,
    vstate_unavail as _optimisation_driver_vstate_unavail,
    vstate_val as _optimisation_driver_vstate_val,
)
from mrdc.errors import StructuralValidationError as _optimisation_driver_StructuralValidationError
from mrdc.cp import ExactModel as _optimisation_driver_ExactModel
from mrdc.solver_policy import SolverSettings as _optimisation_driver_SolverSettings
from mrdc.cp import reconstruct as _optimisation_driver_reconstruct
_optimisation_driver_ObjectiveComponent = ObjectiveComponent
from mrdc.solver_policy import OptimisationRequest as _optimisation_driver_OptimisationRequest
from mrdc.solver_policy import (
    STATUS_INCUMBENT as _optimisation_driver_STATUS_INCUMBENT,
    _optimisation_vocabulary_STATUS_INFEASIBLE as _optimisation_driver_STATUS_INFEASIBLE,
    STATUS_PROVEN_OPTIMAL as _optimisation_driver_STATUS_PROVEN_OPTIMAL,
    _optimisation_vocabulary_STATUS_UNKNOWN as _optimisation_driver_STATUS_UNKNOWN,
)
_optimisation_driver_TYPE_NAME = 'solve'
RAW_UNKNOWN = 0
RAW_MODEL_INVALID = 1
RAW_FEASIBLE = 2
RAW_INFEASIBLE = 3
RAW_OPTIMAL = 4
RAW_STATUS_TABLE = {RAW_UNKNOWN: _optimisation_driver_STATUS_UNKNOWN, RAW_FEASIBLE: _optimisation_driver_STATUS_INCUMBENT, RAW_INFEASIBLE: _optimisation_driver_STATUS_INFEASIBLE, RAW_OPTIMAL: _optimisation_driver_STATUS_PROVEN_OPTIMAL}
_optimisation_driver_INT64_MAX = 2 ** 63 - 1
_optimisation_driver_MS_PER_S = 1000


def _optimisation_driver_sve(rule_id, detail, *, type_name=_optimisation_driver_TYPE_NAME):
    return _optimisation_driver_StructuralValidationError(type_name=type_name, rule_id=rule_id, detail=detail)


@dataclass(frozen=True)
class OptimiseOutcome:
    """Single native solve with scaled integer value/bound and an optional witness.
    
    Those three exist only under solution-bearing incumbent/proven_optimal status.
    Counts are generated-model counts; post-presolve measurements are unavailable.
    runtime_ms is rounded audit metadata, not scientific identity. timeout follows
    the explicit limit/status rule. Semantic validity is independently judged by M4.
    """
    status: str
    incumbent_value: object
    certified_lb: object
    vars_generated: int
    constraints_generated: int
    runtime_ms: int
    timeout: bool
    witness: object


def translate_optimisation_status(code):
    """Raw CP-SAT status to an M8 optimisation status.

    Pure and directly testable by injecting the raw constants -- which is
    how it is tested, never by racing a solver. ``MODEL_INVALID`` raises
    rather than translating, and an unrecognised value raises rather than
    being guessed at: a status set that changed under M8a is a measured
    fact this code does not have.
    """
    if isinstance(code, bool) or not isinstance(code, (int, cp_model_helper.CpSolverStatus)):
        raise _optimisation_driver_sve('M8-BIND-TYPE', f"a raw solver status must be the pinned release's solver-status value or its integer code, not {type(code).__name__}", type_name='translate_optimisation_status')
    code = int(code)
    if code == RAW_MODEL_INVALID:
        raise _optimisation_driver_sve('M8-INTERNAL-MODEL-INVALID', 'the solver reported MODEL_INVALID: the model M8a built is structurally invalid. That is a defect in what M8a constructed, never a scientific optimisation status, and it is never reported as one', type_name='translate_optimisation_status')
    if code not in RAW_STATUS_TABLE:
        raise _optimisation_driver_sve('M8-INTERNAL-STATUS-UNRECOGNISED', f'raw solver status {code} is outside the set measured at G1.5 for the pinned release; the status set changed, and M8a refuses to guess what the new member claims', type_name='translate_optimisation_status')
    return RAW_STATUS_TABLE[code]


def require_objective_shape(model):
    """N1: admit only the integer zero-offset/unit-scale objective shape.
    
    Only this shape makes inner_objective_lower_bound bound the posted scaled
    integer expression directly. It is not valid for arbitrary OR-Tools objectives.
    """
    proto = model.handle.proto
    if proto.has_floating_point_objective():
        raise _optimisation_driver_sve('M8-INTERNAL-OBJECTIVE-SHAPE', 'the model carries a floating-point objective; M8a builds only exact integer objectives, and the integer bound field is meaningless for a float objective', type_name='require_objective_shape')
    objective = proto.objective
    if Fraction(objective.offset) != 0:
        raise _optimisation_driver_sve('M8-INTERNAL-OBJECTIVE-SHAPE', f"the objective carries a nonzero offset ({objective.offset!r}); the integer bound field bounds the objective's integer EXPRESSION, which equals the displayed objective only when the offset is zero", type_name='require_objective_shape')
    if Fraction(objective.scaling_factor) not in (Fraction(0), Fraction(1)):
        raise _optimisation_driver_sve('M8-INTERNAL-OBJECTIVE-SHAPE', f'the objective carries a scaling factor ({objective.scaling_factor!r}); zero means one, and no other value leaves the integer expression equal to the objective M8a states', type_name='require_objective_shape')
    for coefficient in objective.coeffs:
        if isinstance(coefficient, bool) or not isinstance(coefficient, int):
            raise _optimisation_driver_sve('M8-INTERNAL-OBJECTIVE-SHAPE', f'every objective coefficient must be an integer, not {type(coefficient).__name__}', type_name='require_objective_shape')
        if abs(coefficient) > _optimisation_driver_INT64_MAX:
            raise _optimisation_driver_sve('M8-INTERNAL-OBJECTIVE-SHAPE', f'objective coefficient {coefficient} lies outside the int64 domain the solver represents', type_name='require_objective_shape')


def require_gap_settings(parameters):
    """N2: require effective absolute gap below one and relative gap zero.
    
    Integer integrality then makes native OPTIMAL a proof. Check effective settings
    without setting either tolerance or assuming a changed release's defaults.
    """
    if not Fraction(parameters.absolute_gap_limit) < 1:
        raise _optimisation_driver_sve('M8-INTERNAL-GAP-LIMIT', f'absolute_gap_limit is {parameters.absolute_gap_limit!r}; a value >= 1 lets the release report OPTIMAL for an incumbent that is not a true integer optimum, which would make a certification claim false', type_name='require_gap_settings')
    if Fraction(parameters.relative_gap_limit) != 0:
        raise _optimisation_driver_sve('M8-INTERNAL-GAP-LIMIT', f'relative_gap_limit is {parameters.relative_gap_limit!r}; any nonzero relative tolerance lets the release report OPTIMAL short of a true optimum', type_name='require_gap_settings')


def single_solve_timeout(settings, status):
    """Report a configured finite limit with incumbent/unknown status only.
    
    Without a finite limit all statuses yield False; proven_optimal and infeasible
    also yield False. This reports the frozen truth table, not a native stop reason.
    """
    if not isinstance(settings, _optimisation_driver_SolverSettings):
        raise _optimisation_driver_sve('M8-BIND-TYPE', f'settings must be the frozen M7 SolverSettings, not {type(settings).__name__}', type_name='single_solve_timeout')
    return settings.time_limit_ms is not None and status in (_optimisation_driver_STATUS_INCUMBENT, _optimisation_driver_STATUS_UNKNOWN)


def solve(model, request, component, *, execution=None):
    """Post ONE objective component on a fresh model and solve it once.

    ``model`` is an ``ExactModel`` that does **not** already carry an
    objective; ``request`` is the frozen ``OptimisationRequest`` whose
    horizon the model was built at; ``component`` is the
    ``ObjectiveComponent`` T2 built for that request.

    Returns an ``OptimiseOutcome``. Raises an ``M8-INTERNAL-*`` defect --
    never a status -- if a G1.5-R guard fails, if the model is already
    objectivised, or if the response is internally inconsistent.
    """
    if not isinstance(model, _optimisation_driver_ExactModel):
        raise _optimisation_driver_sve('M8-BIND-TYPE', f'model must be the frozen M7 ExactModel built by build_model, not {type(model).__name__}')
    if not isinstance(request, _optimisation_driver_OptimisationRequest):
        raise _optimisation_driver_sve('M8-BIND-TYPE', f'request must be the frozen OptimisationRequest, not {type(request).__name__}')
    if not isinstance(component, _optimisation_driver_ObjectiveComponent):
        raise _optimisation_driver_sve('M8-BIND-TYPE', f'component must be the ObjectiveComponent T2 built, not {type(component).__name__}; M8a never reconstructs objective coefficients independently of its own builder')
    if model.horizon != request.horizon:
        raise _optimisation_driver_sve('M8-INTERNAL-HORIZON-MISMATCH', f'the model was built at horizon {model.horizon} but the request states {request.horizon}; a status is a statement about ONE horizon and the two may never disagree')
    handle = model.handle
    if handle.proto.has_objective():
        raise _optimisation_driver_sve('M8-INTERNAL-MODEL-ALREADY-OBJECTIVISED', 'the model already carries an objective; every solver invocation uses a fresh model, and posting a second objective would silently redefine what is being minimised')
    handle.minimize(component.expression)
    require_objective_shape(model)
    diagnostic = handle.validate()
    if diagnostic:
        raise _optimisation_driver_sve('M8-INTERNAL-MODEL-INVALID', f'the model M8a built is structurally invalid and was refused before any solve: {diagnostic}')
    settings = request.settings
    solver = cp_model.CpSolver()
    solver.parameters.num_workers = settings.workers
    solver.parameters.random_seed = settings.seed
    if settings.time_limit_ms is not None:
        solver.parameters.max_time_in_seconds = settings.time_limit_ms / _optimisation_driver_MS_PER_S
    require_gap_settings(solver.parameters)
    raw = solver.solve(handle) if execution is None else execution.native_call(solver, model, request, component)
    status = translate_optimisation_status(raw)
    vars_generated = len(handle.proto.variables)
    constraints_generated = len(handle.proto.constraints)
    runtime_ms = math.floor(Fraction(solver.wall_time) * _optimisation_driver_MS_PER_S + Fraction(1, 2))
    response = solver.response_proto
    solution = response.solution
    has_solution = len(solution) > 0
    if status not in (_optimisation_driver_STATUS_PROVEN_OPTIMAL, _optimisation_driver_STATUS_INCUMBENT):
        if has_solution:
            raise _optimisation_driver_sve('M8-INTERNAL-ASSIGNMENT-INCOMPLETE', f"status {status} carries a solution vector of {len(solution)} values; a status that decides nothing in M8a's favour must carry no assignment")
        return OptimiseOutcome(status=status, incumbent_value=_optimisation_driver_vstate_unavail(), certified_lb=_optimisation_driver_vstate_unavail(), vars_generated=vars_generated, constraints_generated=constraints_generated, runtime_ms=runtime_ms, timeout=single_solve_timeout(settings, status), witness=None)
    if len(solution) != vars_generated:
        raise _optimisation_driver_sve('M8-INTERNAL-ASSIGNMENT-INCOMPLETE', f'the solver reported {status} but returned {len(solution)} values for {vars_generated} variables; a partial assignment cannot be reconstructed into a witness and is never silently padded')
    incumbent = solver.value(component.expression)
    lower_bound = response.inner_objective_lower_bound
    if lower_bound > incumbent:
        raise _optimisation_driver_sve('M8-INTERNAL-BOUND-ABOVE-INCUMBENT', f'the certified lower bound {lower_bound} exceeds the incumbent {incumbent}; a lower bound above a witnessed value is impossible and is an M8a defect, never a result')
    if status == _optimisation_driver_STATUS_PROVEN_OPTIMAL and lower_bound != incumbent:
        raise _optimisation_driver_sve('M8-INTERNAL-BOUND-ABOVE-INCUMBENT', f'the solver reported OPTIMAL with bound {lower_bound} and incumbent {incumbent}; at a proven optimum these are the same integer, so a difference is a defect in how M8a read the response and is never reported as a scientific gap')
    assignment = tuple((int(value) for value in solution))
    return OptimiseOutcome(status=status, incumbent_value=_optimisation_driver_vstate_val(_optimisation_driver_CInt(incumbent)), certified_lb=_optimisation_driver_vstate_val(_optimisation_driver_CInt(lower_bound)), vars_generated=vars_generated, constraints_generated=constraints_generated, runtime_ms=runtime_ms, timeout=single_solve_timeout(settings, status), witness=_optimisation_driver_reconstruct(model, assignment))


from mrdc.canonical import (
    CInt as _optimisation_certify_CInt,
    VSTATE_INCUMBENT_DIAG as _optimisation_certify_VSTATE_INCUMBENT_DIAG,
    VSTATE_NA as _optimisation_certify_VSTATE_NA,
    VSTATE_NO_INCUMBENT as _optimisation_certify_VSTATE_NO_INCUMBENT,
    VSTATE_UNAVAIL as _optimisation_certify_VSTATE_UNAVAIL,
    VSTATE_VAL as _optimisation_certify_VSTATE_VAL,
    VSTATE_VARIANTS as _optimisation_certify_VSTATE_VARIANTS,
    vstate_unavail as _optimisation_certify_vstate_unavail,
    vstate_val as _optimisation_certify_vstate_val,
)
from mrdc.errors import StructuralValidationError as _optimisation_certify_StructuralValidationError
from mrdc.cp import ExactModel as _optimisation_certify_ExactModel
from mrdc.solver_policy import SolverSettings as _optimisation_certify_SolverSettings
from mrdc.model_instance import (
    SolverObjectiveComponent as _optimisation_certify_SolverObjectiveComponent,
    SolverReport as _optimisation_certify_SolverReport,
)
from mrdc.model_instance import Schedule as _optimisation_certify_Schedule
_optimisation_certify_OptimiseOutcome = OptimiseOutcome
_optimisation_certify_single_solve_timeout = single_solve_timeout
_optimisation_certify_ObjectiveComponent = ObjectiveComponent
from mrdc.solver_policy import OptimisationRequest as _optimisation_certify_OptimisationRequest
from mrdc.solver_policy import (
    FAMILY_MOVE_ENDPOINT as _optimisation_certify_FAMILY_MOVE_ENDPOINT,
    FAMILY_PURE_DEPTH as _optimisation_certify_FAMILY_PURE_DEPTH,
    LABEL_DEPTH_ALL as _optimisation_certify_LABEL_DEPTH_ALL,
    LABEL_MOVE_COUNT as _optimisation_certify_LABEL_MOVE_COUNT,
    LABEL_WEIGHTED_ALL as _optimisation_certify_LABEL_WEIGHTED_ALL,
    STATUS_INCUMBENT as _optimisation_certify_STATUS_INCUMBENT,
    _optimisation_vocabulary_STATUS_INFEASIBLE as _optimisation_certify_STATUS_INFEASIBLE,
    STATUS_PROVEN_OPTIMAL as _optimisation_certify_STATUS_PROVEN_OPTIMAL,
    _optimisation_vocabulary_STATUS_UNKNOWN as _optimisation_certify_STATUS_UNKNOWN,
    require_optimisation_status as _optimisation_certify_require_optimisation_status,
)
from mrdc.replay import (
    ReplayContext as _optimisation_certify_ReplayContext,
    Restrictions as _optimisation_certify_Restrictions,
)
from mrdc.replay import (
    METRIC_LABEL_CERTIFIED as _optimisation_certify_METRIC_LABEL_CERTIFIED,
    METRIC_LABEL_INCUMBENT as _optimisation_certify_METRIC_LABEL_INCUMBENT,
    replay as _optimisation_certify_replay,
)
_optimisation_certify_TYPE_NAME = 'certify'
_optimisation_certify_F_CORE = _optimisation_certify_Restrictions(False, False, None)
_optimisation_certify_METRIC_M = 0
_optimisation_certify_METRIC_D_ALL = 1
VSTATE_PRESENT = (_optimisation_certify_VSTATE_VAL, _optimisation_certify_VSTATE_INCUMBENT_DIAG)
VSTATE_ABSENT = (_optimisation_certify_VSTATE_UNAVAIL, _optimisation_certify_VSTATE_NO_INCUMBENT, _optimisation_certify_VSTATE_NA)
_optimisation_certify_PRESENT_METRIC_TAGS = VSTATE_PRESENT


def _optimisation_certify_sve(rule_id, detail, *, type_name=_optimisation_certify_TYPE_NAME):
    return _optimisation_certify_StructuralValidationError(type_name=type_name, rule_id=rule_id, detail=detail)


def vstate_is_present(vstate, *, what, type_name=_optimisation_certify_TYPE_NAME):
    """Classify the inherited VState payload partition explicitly.
    
    val and incumbent_diag carry payloads; unavail, no_incumbent and na do not.
    Unknown tags raise. A single-tag denylist would misread lawful empty variants.
    """
    tag = vstate.tag
    if tag in VSTATE_PRESENT:
        return True
    if tag in VSTATE_ABSENT:
        return False
    raise _optimisation_certify_sve('M8-INTERNAL-VSTATE-UNRECOGNISED', f'{what} carries VState tag {tag!r}, which is outside the frozen M1-D012 variant set {_optimisation_certify_VSTATE_VARIANTS}. A generic accessor over an inherited type never guesses whether an unknown state carries a value, and never treats it as absent by default', type_name=type_name)


class StageSolverNative(NamedTuple):
    """Per-stage audit scalars that composition must not discard.
    
    The report sums runtimes and uses last-stage counts; these records retain each
    stage separately. They carry no discarded witness or scientific hash role.
    """
    runtime_ms: int
    vars_generated: int
    constraints_generated: int


@dataclass(frozen=True)
class OptimisationOutcome:
    """Completed optimisation with its immutable request and solver report.
    
    Witness and replay are present together, with a valid verdict, or both absent.
    Declared arity and executed stages remain separate; stage status/native records
    retain execution order. Certification and gap are derived, never stored as a
    second authority. This envelope has no scientific hash or manifest role.
    """
    request: object
    report: object
    witness: object
    replay: object
    declared_arity: int
    stages_completed: int
    stage_statuses: tuple
    stage_solver_native: tuple


def lawful_metric_label(status):
    """The metric label a composed status makes lawful, or ``None``.

    A pure function of the **composed** status, evaluated before any
    replay call, so the label is always known first. ``None`` means "no
    replay is invoked and no label is chosen" -- absence is structural,
    and no sentinel label object is invented.
    """
    if status == _optimisation_certify_STATUS_PROVEN_OPTIMAL:
        return _optimisation_certify_METRIC_LABEL_CERTIFIED
    if status == _optimisation_certify_STATUS_INCUMBENT:
        return _optimisation_certify_METRIC_LABEL_INCUMBENT
    return None


def _optimisation_certify_metric_int(metric, label):
    """The exact integer inside one present ``metrics`` slot."""
    if metric.tag not in _optimisation_certify_PRESENT_METRIC_TAGS:
        raise _optimisation_certify_sve('M8-INTERNAL-REPLAY-METRIC-UNAVAILABLE', f'the replayed metric needed to check component {label!r} is {metric.tag!r}; a reported incumbent component cannot be cross-checked against a metric M4 did not produce, and M8a never substitutes a value for it')
    return metric.payload.value


def replayed_component_value(label, scale, metrics, request):
    """The exact scaled value one reported component must reproduce.

    Derived from the **one** returned witness's ``ReplayReport.metrics``
    under that component's recorded ``scale``, in exact integer
    arithmetic with no float and no tolerance anywhere:

    - ``m``            -> the replayed ``m``, at scale 1;
    - ``D_all``        -> the replayed ``D_all``, at scale 1;
    - ``C_lambda_all`` -> ``b * m + a * D_all`` at scale ``b``, for
      ``λ̂ = a / b`` -- the same integer form T2 built, re-derived from
      the *witness* rather than read back from the solver.
    """
    move_count = _optimisation_certify_metric_int(metrics[_optimisation_certify_METRIC_M], label)
    depth_all = _optimisation_certify_metric_int(metrics[_optimisation_certify_METRIC_D_ALL], label)
    if label == _optimisation_certify_LABEL_MOVE_COUNT:
        return move_count
    if label == _optimisation_certify_LABEL_DEPTH_ALL:
        return depth_all
    if label == _optimisation_certify_LABEL_WEIGHTED_ALL:
        return request.lam_hat.denominator * move_count + request.lam_hat.numerator * depth_all
    raise _optimisation_certify_sve('M8-INTERNAL-COMPONENT-LABEL-UNHANDLED', f'no replay derivation is defined for component label {label!r}; M8a reports exactly the three frozen labels, and an unknown component cannot be cross-checked against a witness')


def validate_and_cross_check(context, request, status, witness, components):
    """Replay the selected witness once and cross-check every present component.
    
    Inputs are already composed; status determines the lawful label. Return M4's
    report unchanged under F_core. Invalid replay or scaled objective mismatch
    raises an implementation defect, never a downgraded scientific status.
    """
    if not isinstance(context, _optimisation_certify_ReplayContext):
        raise _optimisation_certify_sve('M8-BIND-TYPE', f'context must be the frozen M4 ReplayContext, not {type(context).__name__}; M8a never rebuilds the bound views')
    if not isinstance(request, _optimisation_certify_OptimisationRequest):
        raise _optimisation_certify_sve('M8-BIND-TYPE', f'request must be the frozen OptimisationRequest, not {type(request).__name__}')
    if not isinstance(witness, _optimisation_certify_Schedule):
        raise _optimisation_certify_sve('M8-BIND-TYPE', f'witness must be the M1 Schedule the frozen M7 reader reconstructed, not {type(witness).__name__}')
    metric_label = lawful_metric_label(status)
    report = _optimisation_certify_replay(context, witness, _optimisation_certify_F_CORE, metric_label=metric_label)
    if report.verdict.tag != 'valid':
        codes = ', '.join((item.value for item in report.verdict.payload.items))
        raise _optimisation_certify_sve('M8-INTERNAL-WITNESS-REPLAY-INVALID', f"the solver returned a witness the frozen M4 validator rejected: {codes}. M8a's certification claim rests on the witness being replay-valid, so this is a defect in what M8a produced, never a scientific status, and it is never downgraded to one")
    for component in components:
        if not vstate_is_present(component.incumbent_value, what=f"reported component {component.label!r}'s incumbent", type_name='validate_and_cross_check'):
            continue
        reported = component.incumbent_value.payload.value
        derived = replayed_component_value(component.label, component.scale, report.metrics, request)
        if derived != reported:
            raise _optimisation_certify_sve('M8-INTERNAL-OBJECTIVE-WITNESS-MISMATCH', f"component {component.label!r} was reported as {reported} at scale {component.scale}, but the returned witness replays to {derived}. The reported objective must be reproducible from the witness that was returned; a disagreement is an M8a defect and the solver's value is never corrected from the replay")
    return report


def _optimisation_certify_solver_objective_component(objective_component, outcome):
    """One frozen ``SolverObjectiveComponent@1`` from T3's own values.

    The label and scale come from T2's built component; the two ``VState``
    slots are **relayed unchanged from T3**, so a bound T3 marked
    unavailable is never manufactured here.
    """
    return _optimisation_certify_SolverObjectiveComponent(label=objective_component.label, scale=objective_component.scale, certified_lb=outcome.certified_lb, incumbent_value=outcome.incumbent_value)


def _optimisation_certify_solver_report(outcome, request, components):
    """The frozen ``SolverReport@1``, nine fields, unextended.

    Every value is relayed or fixed by an already-closed decision:
    ``status``, ``timeout``, ``runtime_ms`` and the generated counts are
    T3's; ``workers`` is the frozen request's own setting, the count the
    job actually used; and both post-presolve slots are ``unavail`` under
    the unchanged M7-D017. **Nothing witness-derived enters it.**
    """
    return _optimisation_certify_SolverReport(status=outcome.status, objective=tuple(components), timeout=outcome.timeout, runtime_ms=outcome.runtime_ms, workers=request.settings.workers, vars_generated=_optimisation_certify_vstate_val(_optimisation_certify_CInt(outcome.vars_generated)), constraints_generated=_optimisation_certify_vstate_val(_optimisation_certify_CInt(outcome.constraints_generated)), vars_post_presolve=_optimisation_certify_vstate_unavail(), constraints_post_presolve=_optimisation_certify_vstate_unavail())


def certify_scalar(context, request, objective_component, outcome):
    """Certify one component using its request, native outcome and selected witness.
    
    Replay once when a witness exists, zero times otherwise. Every present scaled
    incumbent must match replay; invalid witnesses and mismatches raise defects.
    """
    if not isinstance(request, _optimisation_certify_OptimisationRequest):
        raise _optimisation_certify_sve('M8-BIND-TYPE', f'request must be the frozen OptimisationRequest, not {type(request).__name__}')
    if not isinstance(objective_component, _optimisation_certify_ObjectiveComponent):
        raise _optimisation_certify_sve('M8-BIND-TYPE', f'objective_component must be the ObjectiveComponent T2 built, not {type(objective_component).__name__}')
    if not isinstance(outcome, _optimisation_certify_OptimiseOutcome):
        raise _optimisation_certify_sve('M8-BIND-TYPE', f'outcome must be the OptimiseOutcome T3 produced, not {type(outcome).__name__}')
    components = (_optimisation_certify_solver_objective_component(objective_component, outcome),)
    report = _optimisation_certify_solver_report(outcome, request, components)
    native = (StageSolverNative(runtime_ms=outcome.runtime_ms, vars_generated=outcome.vars_generated, constraints_generated=outcome.constraints_generated),)
    replay_report = None
    if outcome.witness is not None:
        replay_report = validate_and_cross_check(context, request, outcome.status, outcome.witness, components)
    return OptimisationOutcome(request=request, report=report, witness=outcome.witness, replay=replay_report, declared_arity=1, stages_completed=1, stage_statuses=(outcome.status,), stage_solver_native=native)


LEX_ARITY = 2
LEX_FAMILIES = (_optimisation_certify_FAMILY_MOVE_ENDPOINT, _optimisation_certify_FAMILY_PURE_DEPTH)


class LexCase(NamedTuple):
    """One frozen A-G composition row with returned stage 1, 2 or None.
    
    Case F alone raises and has no composed status. A missing returned stage means
    no witness and no replay; it is not a weaker certification result.
    """
    case: str
    status: object
    returned_stage: object
    raises: bool


LEX_CASES = {(_optimisation_certify_STATUS_PROVEN_OPTIMAL, _optimisation_certify_STATUS_PROVEN_OPTIMAL): LexCase('A', _optimisation_certify_STATUS_PROVEN_OPTIMAL, 2, False), (_optimisation_certify_STATUS_PROVEN_OPTIMAL, _optimisation_certify_STATUS_INCUMBENT): LexCase('B', _optimisation_certify_STATUS_INCUMBENT, 2, False), (_optimisation_certify_STATUS_INCUMBENT, None): LexCase('C', _optimisation_certify_STATUS_INCUMBENT, 1, False), (_optimisation_certify_STATUS_UNKNOWN, None): LexCase('D', _optimisation_certify_STATUS_UNKNOWN, None, False), (_optimisation_certify_STATUS_INFEASIBLE, None): LexCase('E', _optimisation_certify_STATUS_INFEASIBLE, None, False), (_optimisation_certify_STATUS_PROVEN_OPTIMAL, _optimisation_certify_STATUS_INFEASIBLE): LexCase('F', None, None, True), (_optimisation_certify_STATUS_PROVEN_OPTIMAL, _optimisation_certify_STATUS_UNKNOWN): LexCase('G', _optimisation_certify_STATUS_INCUMBENT, 1, False)}


@dataclass(frozen=True)
class LexComposition:
    """Pure composition decided before replay using the frozen A-G table.
    
    Status, returned stage and lawful label come from the table. Report components
    and native records cover attempted stages only, preserving objective order.
    No witness means no label; only the selected witness is subsequently replayed.
    Declared arity stays separate from completed stages. No scientific hash role.
    """
    case: str
    status: str
    returned_stage: object
    returned_witness: object
    metric_label: object
    report: object
    declared_arity: int
    stages_completed: int
    stage_statuses: tuple
    stage_solver_native: tuple


def job_timeout(settings, status):
    """Apply the shared timeout rule to job settings and composed status.
    
    An endpoint's stages share one job ceiling. Their individual timeout booleans
    are not OR-composed; single_solve_timeout remains the single rule owner.
    """
    return _optimisation_certify_single_solve_timeout(settings, status)


def stage_equality(model, component, value):
    """Fix a certified primary by exact equality in its scaled integer space.
    
    Post a constraint on the fresh model, not a weight or tolerance. Do not divide
    by the component scale; the next objective remains its single primitive.
    """
    if not isinstance(model, _optimisation_certify_ExactModel):
        raise _optimisation_certify_sve('M8-BIND-TYPE', f'model must be the frozen M7 ExactModel the stage-2 build produced, not {type(model).__name__}', type_name='stage_equality')
    if not isinstance(component, _optimisation_certify_ObjectiveComponent):
        raise _optimisation_certify_sve('M8-BIND-TYPE', f'component must be the ObjectiveComponent T2 built on THIS model, not {type(component).__name__}; the primary expression is never reconstructed independently', type_name='stage_equality')
    if isinstance(value, bool) or not isinstance(value, int):
        raise _optimisation_certify_sve('M8-BIND-TYPE', f"the certified primary optimum must be a strict int in the component's scaled objective space, not {type(value).__name__}", type_name='stage_equality')
    return model.handle.add(component.expression == value)


def _optimisation_certify_require_lex_family(family, type_name):
    """Refuse the scalar setting at a staged door, and vice versa."""
    if family not in LEX_FAMILIES:
        raise _optimisation_certify_sve('M8-BIND-NOT-LEXICOGRAPHIC', f"objective family {family!r} is not a lexicographic endpoint; the two staged settings are {LEX_FAMILIES}, and the scalar 'central_objective' setting declares one component and is certify_scalar's, not this path's", type_name=type_name)


def _optimisation_certify_vstate_text(vstate):
    """Render any VState without masking the structured error being constructed.
    
    Present payloads render integers; empty variants render their own tag; unknown
    tags remain visibly flagged. Diagnostic formatting deliberately never raises.
    """
    tag = vstate.tag
    if tag in VSTATE_PRESENT:
        return vstate.payload.value
    if tag in VSTATE_ABSENT:
        return tag
    return f'<unrecognised VState {tag!r}>'


def _optimisation_certify_composed_report(request, status, components, stage_outcomes):
    """Compose SolverReport without confusing stage and job quantities.
    
    Use composed status, attempted objective order and job timeout. Sum runtime,
    not workers or model counts; counts come from the last stage. Post-presolve
    slots remain unavailable.
    """
    last = stage_outcomes[-1]
    return _optimisation_certify_SolverReport(status=status, objective=components, timeout=job_timeout(request.settings, status), runtime_ms=sum((outcome.runtime_ms for outcome in stage_outcomes)), workers=request.settings.workers, vars_generated=_optimisation_certify_vstate_val(_optimisation_certify_CInt(last.vars_generated)), constraints_generated=_optimisation_certify_vstate_val(_optimisation_certify_CInt(last.constraints_generated)), vars_post_presolve=_optimisation_certify_vstate_unavail(), constraints_post_presolve=_optimisation_certify_vstate_unavail())


def compose_stages(request, objective_components, stage_outcomes, stage_settings):
    """Compose attempted ordered stages without solving, modelling or replay.
    
    LEX_CASES alone selects status, witness and label. Case F, incompatible stage
    settings and unlisted stage pairs raise; a primary optimum missing its required
    second stage cannot become a completed result. The executor replays afterward.
    """
    if not isinstance(request, _optimisation_certify_OptimisationRequest):
        raise _optimisation_certify_sve('M8-BIND-TYPE', f'request must be the frozen OptimisationRequest, not {type(request).__name__}', type_name='compose_stages')
    _optimisation_certify_require_lex_family(request.objective_family, 'compose_stages')
    objective_components = tuple(objective_components)
    if len(objective_components) != LEX_ARITY or not all((isinstance(item, _optimisation_certify_ObjectiveComponent) for item in objective_components)):
        raise _optimisation_certify_sve('M8-INTERNAL-LEX-STAGE-ARITY', f'a lexicographic endpoint declares exactly {LEX_ARITY} ordered T2 components; the composer was handed {len(objective_components)}', type_name='compose_stages')
    stage_outcomes = tuple(stage_outcomes)
    stage_settings = tuple(stage_settings)
    if not 1 <= len(stage_outcomes) <= LEX_ARITY or not all((isinstance(item, _optimisation_certify_OptimiseOutcome) for item in stage_outcomes)):
        raise _optimisation_certify_sve('M8-INTERNAL-LEX-STAGE-ARITY', f'a staged job executes one or two stages and each yields a T3 OptimiseOutcome; the composer was handed {stage_outcomes!r}', type_name='compose_stages')
    if len(stage_settings) != len(stage_outcomes) or not all((isinstance(item, _optimisation_certify_SolverSettings) for item in stage_settings)):
        raise _optimisation_certify_sve('M8-INTERNAL-LEX-STAGE-ARITY', f'every executed stage states the SolverSettings it actually ran under; {len(stage_outcomes)} outcomes were handed in with {len(stage_settings)} settings', type_name='compose_stages')
    for position, settings in enumerate(stage_settings):
        if settings != request.settings:
            raise _optimisation_certify_sve('M8-INTERNAL-STAGE-SETTINGS-DRIFT', f"stage {position + 1} ran under {settings!r} but the job's request states {request.settings!r}; both stages of a lexicographic endpoint are one job under one frozen configuration, and a drifted stage is never composed into one SolverReport", type_name='compose_stages')
    return _optimisation_certify_compose_validated_stages(request, objective_components, stage_outcomes)


def _optimisation_certify_compose_validated_stages(request, objective_components, stage_outcomes):
    """Frozen numerical composition after the caller-specific settings gate."""
    stage_statuses = tuple((_optimisation_certify_require_optimisation_status(outcome.status, type_name='compose_stages') for outcome in stage_outcomes))
    key = (stage_statuses[0], stage_statuses[1] if len(stage_statuses) == LEX_ARITY else None)
    row = LEX_CASES.get(key)
    if row is None:
        raise _optimisation_certify_sve('M8-INTERNAL-LEX-CASE-UNHANDLED', f'the stage pair {key!r} is not one of the seven frozen composition cases; stage 2 begins if and only if stage 1 proved optimality, and a pair outside the table is an M8a defect rather than a scientific result to be composed by a fallback', type_name='compose_stages')
    if row.raises:
        primary = stage_outcomes[0].incumbent_value
        raise _optimisation_certify_sve('M8-INTERNAL-LEX-STAGE-INFEASIBLE', f'stage 1 returned {stage_statuses[0]} at primary optimum f1* = {_optimisation_certify_vstate_text(primary)} and stage 2 then returned {stage_statuses[1]}. Fixing the primary component to a value a feasible schedule already attains, on a freshly rebuilt copy of the same model at the same horizon, cannot lawfully be infeasible; this is an M8a implementation or model-drift defect and is never downgraded to a status', type_name='compose_stages')
    components = tuple((_optimisation_certify_solver_objective_component(objective_components[position], outcome) for position, outcome in enumerate(stage_outcomes)))
    returned_witness = None
    if row.returned_stage is not None:
        returned_witness = stage_outcomes[row.returned_stage - 1].witness
        if returned_witness is None:
            raise _optimisation_certify_sve('M8-INTERNAL-LEX-WITNESS-ABSENT', f"case {row.case} returns stage {row.returned_stage}'s witness, but that stage carries none; a case that returns a schedule may never be reached by a stage that produced no assignment", type_name='compose_stages')
    return LexComposition(case=row.case, status=row.status, returned_stage=row.returned_stage, returned_witness=returned_witness, metric_label=lawful_metric_label(row.status), report=_optimisation_certify_composed_report(request, row.status, components, stage_outcomes), declared_arity=LEX_ARITY, stages_completed=len(stage_outcomes), stage_statuses=stage_statuses, stage_solver_native=tuple((StageSolverNative(runtime_ms=outcome.runtime_ms, vars_generated=outcome.vars_generated, constraints_generated=outcome.constraints_generated) for outcome in stage_outcomes)))


def is_certified_exact_tuple(outcome):
    """Require complete execution, every stage optimal, valid replay and exact metrics.
    
    Re-derive every reported component from the selected witness at its recorded
    scale. Absence of an earlier exception or equality of incumbent and bound is
    insufficient; numerical closure never upgrades an incumbent status.
    """
    if not isinstance(outcome, OptimisationOutcome):
        raise _optimisation_certify_sve('M8-BIND-TYPE', f'outcome must be the M8-owned OptimisationOutcome, not {type(outcome).__name__}', type_name='is_certified_exact_tuple')
    if outcome.stages_completed != outcome.declared_arity:
        return False
    if len(outcome.stage_statuses) != outcome.declared_arity:
        return False
    if any((status != _optimisation_certify_STATUS_PROVEN_OPTIMAL for status in outcome.stage_statuses)):
        return False
    if outcome.report.status != _optimisation_certify_STATUS_PROVEN_OPTIMAL:
        return False
    if outcome.witness is None or outcome.replay is None:
        return False
    if outcome.replay.verdict.tag != 'valid':
        return False
    for component in outcome.report.objective:
        if not vstate_is_present(component.incumbent_value, what=f"reported component {component.label!r}'s incumbent", type_name='is_certified_exact_tuple'):
            return False
        derived = replayed_component_value(component.label, component.scale, outcome.replay.metrics, outcome.request)
        if derived != component.incumbent_value.payload.value:
            return False
    return True


from mrdc.errors import StructuralValidationError as _strengthening_cuts_StructuralValidationError
from mrdc.model_instance import (
    GateOp as _strengthening_cuts_GateOp,
    Load as _strengthening_cuts_Load,
    Unload as _strengthening_cuts_Unload,
)
_strengthening_cuts__TYPE_NAME = 'CutReport'


def _strengthening_cuts__sve(rule_id, detail, *, type_name=_strengthening_cuts__TYPE_NAME):
    """Build the keyword-only structured error using keyword arguments."""
    return _strengthening_cuts_StructuralValidationError(type_name=type_name, rule_id=rule_id, detail=detail)


@dataclass(frozen=True)
class CutPlan:
    """Cut enablement booleans only; scientific constants come from precedence and MoveFloor."""
    contiguous_prefix: bool
    critical_path: bool
    mediated_depth: bool


@dataclass(frozen=True)
class CutReport:
    """Separate requested from posted cuts and retain the constants actually used.

    Prefix horizon<2 and mediated g2=0 are lawful requested no-ops. Absent d_cp
    means unrequested, distinct from the empty-instance value zero.
    """
    contiguous_prefix_requested: bool
    contiguous_prefix_posted: bool
    critical_path_requested: bool
    critical_path_posted: bool
    mediated_depth_requested: bool
    mediated_depth_posted: bool
    d_cp: int | None
    mediated_depth_bound: int | None


def _strengthening_cuts__d_cp(precedence_view):
    """Longest-chain cardinality of P; zero on an empty gate set.

    Relax direct successors once in the upstream emission linear extension.
    No new topological ordering, topology assumption or horizon is introduced.
    """
    gates = precedence_view.emission_order()
    if not gates:
        return 0
    longest = {gate.value: 1 for gate in gates}
    for gate in gates:
        reach = longest[gate.value] + 1
        for successor in precedence_view.direct_successors(gate):
            if reach > longest[successor.value]:
                longest[successor.value] = reach
    return max((longest[gate.value] for gate in gates))


def post_contiguous_prefix(model):
    """Class B, dominance-preserving only: layer_used(l) >= layer_used(l+1).

    Empty-layer deletion preserves feasibility, MOVE count and relative precedence;
    this is **not** a valid inequality over every raw ``F_core`` point.
    Post no rows when horizon<2. Return whether any inequality was emitted.
    """
    posted = False
    for layer in range(model.horizon - 1):
        model.handle.add(model.layer_used(layer) >= model.layer_used(layer + 1))
        posted = True
    return posted


def post_critical_path(model, *, d_cp):
    """Class A: D_all >= D_CP, valid over all of F_core.

    Every strict precedence chain occupies distinct increasing layers. This is a
    lower bound on depth, not a horizon; empty instances post D_all>=0.
    """
    model.handle.add(model.depth_all_expr() >= d_cp)
    return True


def post_mediated_depth(model, *, g2, m_lb, capacity):
    """Class B, dominance-preserving only: D_med >= ceil((g2+m_lb)/capacity).

    Require nondecreasing MOVE and depth cost; constant depth cost is allowed.
    This is **not** a valid inequality over every raw ``F_core`` point.
    For g2=0, post nothing without reading capacity or evaluating a ratio.
    For g2>0, capacity=min(|R_route|,|V_int|) must be positive; otherwise raise
    M8AP-INTERNAL-CAPACITY-ZERO. Use exact integer ceiling and consume supplied
    m_lb without solving or deriving a bound. Return (posted,bound), with None
    bound on the no-op.
    """
    if g2 == 0:
        return (False, None)
    if capacity < 1:
        raise _strengthening_cuts__sve('M8AP-INTERNAL-CAPACITY-ZERO', f'the mediated-depth theorem has premise g2 > 0 and divides by capacity = min(|R_route|, |V_int|), but g2 = {g2} with capacity = {capacity}. A deletion-clean schedule with g2 > 0 must use at least one routed resonator and one interaction vertex, so this is a broken premise -- it is refused rather than divided, and no capacity value is invented for it')
    bound = -(-(g2 + m_lb) // capacity)
    model.handle.add(model.depth_med_expr() >= bound)
    return (True, bound)


def install_hint(model, witness):
    """Hint the supplied witness faithfully; add zero constraints.

    Gate/MOVE selections are hinted to one and other same-family variables to
    zero over the model's own horizon. A hint never repairs or constrains a witness.
    """
    gate_layers = set()
    moves = set()
    for index, layer in enumerate(witness.layers):
        if index >= model.horizon:
            break
        for operation in layer.operations:
            if isinstance(operation, _strengthening_cuts_GateOp):
                gate_layers.add((operation.gate_id.value, index))
            elif isinstance(operation, _strengthening_cuts_Load):
                moves.add(('load', operation.qubit.value, operation.resonator.value, index))
            elif isinstance(operation, _strengthening_cuts_Unload):
                moves.add(('unload', operation.qubit.value, operation.resonator.value, index))
    for gate in model.gates:
        for layer in range(model.horizon):
            model.handle.add_hint(model.gate_layer(gate, layer), 1 if (gate, layer) in gate_layers else 0)
    for anchor, resonator in model.incidence:
        for layer in range(model.horizon):
            model.handle.add_hint(model.load(anchor, resonator, layer), 1 if ('load', anchor, resonator, layer) in moves else 0)
            model.handle.add_hint(model.unload(anchor, resonator, layer), 1 if ('unload', anchor, resonator, layer) in moves else 0)


def post_all(model, *, plan, precedence_view, m_lb):
    """Post enabled cuts only, reading scientific constants from their authoritative owners."""
    contiguous_posted = False
    if plan.contiguous_prefix:
        contiguous_posted = post_contiguous_prefix(model)
    d_cp = None
    critical_posted = False
    if plan.critical_path:
        d_cp = _strengthening_cuts__d_cp(precedence_view)
        critical_posted = post_critical_path(model, d_cp=d_cp)
    mediated_posted = False
    mediated_bound = None
    if plan.mediated_depth:
        g2 = precedence_view.g2
        if g2 == 0:
            mediated_posted, mediated_bound = (False, None)
        else:
            capacity = min(len(precedence_view.r_route()), len(precedence_view.v_int()))
            mediated_posted, mediated_bound = post_mediated_depth(model, g2=g2, m_lb=m_lb, capacity=capacity)
    return CutReport(contiguous_prefix_requested=plan.contiguous_prefix, contiguous_prefix_posted=contiguous_posted, critical_path_requested=plan.critical_path, critical_path_posted=critical_posted, mediated_depth_requested=plan.mediated_depth, mediated_depth_posted=mediated_posted, d_cp=d_cp, mediated_depth_bound=mediated_bound)


from mrdc.execution import (
    objective_job as _strengthening_strengthen_objective_job,
    execution_call as _strengthening_strengthen_execution_call,
)
import dataclasses
from mrdc.errors import StructuralValidationError as _strengthening_strengthen_StructuralValidationError
from mrdc.cp import build_model as _strengthening_strengthen_build_model
_strengthening_strengthen_OptimisationOutcome = OptimisationOutcome
_strengthening_strengthen_certify_scalar = certify_scalar
_strengthening_strengthen_compose_stages = compose_stages
_strengthening_strengthen_stage_equality = stage_equality
_strengthening_strengthen_validate_and_cross_check = validate_and_cross_check
_strengthening_OptimisationOutcome = _strengthening_strengthen_OptimisationOutcome
OptimisationOutcome = _strengthening_OptimisationOutcome
_strengthening_strengthen_solve = solve
_strengthening_strengthen_build_objective = build_objective
from mrdc.solver_policy import (
    FAMILY_CENTRAL_OBJECTIVE as _strengthening_strengthen_FAMILY_CENTRAL_OBJECTIVE,
    FAMILY_MOVE_ENDPOINT as _strengthening_strengthen_FAMILY_MOVE_ENDPOINT,
    FAMILY_PURE_DEPTH as _strengthening_strengthen_FAMILY_PURE_DEPTH,
    _optimisation_vocabulary_STATUS_INFEASIBLE as _strengthening_strengthen_STATUS_INFEASIBLE,
    STATUS_PROVEN_OPTIMAL as _strengthening_strengthen_STATUS_PROVEN_OPTIMAL,
)
_strengthening_strengthen_CutPlan = CutPlan
_strengthening_strengthen_CutReport = CutReport
_strengthening_strengthen_install_hint = install_hint
_strengthening_strengthen_post_all = post_all
CutPlan = _strengthening_strengthen_CutPlan
CutReport = _strengthening_strengthen_CutReport
from mrdc.strengthening_policy import (
    TightenedHorizon as _strengthening_strengthen_TightenedHorizon,
    tighten as _strengthening_strengthen_tighten,
)
TightenedHorizon = _strengthening_strengthen_TightenedHorizon
from mrdc.strengthening_policy import (
    SerialSeed as _strengthening_strengthen_SerialSeed,
    build_serial_seed as _strengthening_strengthen_build_serial_seed,
)
SerialSeed = _strengthening_strengthen_SerialSeed
from mrdc.strengthening_policy import HORIZON_SAFE as _strengthening_strengthen_HORIZON_SAFE
_strengthening_strengthen__TYPE_NAME = 'StrengthenedOutcome'


def _strengthening_strengthen__sve(rule_id, detail):
    """Construct the frozen M1 structural error with KEYWORD arguments."""
    return _strengthening_strengthen_StructuralValidationError(type_name=_strengthening_strengthen__TYPE_NAME, rule_id=rule_id, detail=detail)


@dataclass(frozen=True)
class StrengtheningPolicy:
    """Independent mechanism toggles; disabled horizon still reports T_safe identity and constructs its seed."""
    tighten_horizon: bool
    cuts: CutPlan
    hint: bool


@dataclass(frozen=True)
class StrengthenedOutcome:
    """Existing optimisation outcome plus horizon/cut/seed records; no performance or extra certification claim."""
    outcome: OptimisationOutcome
    horizon: TightenedHorizon
    cuts: CutReport
    seed: SerialSeed


def _strengthening_strengthen__assemble_lexicographic_outcome(request, composition, replay_report):
    """Wire already-composed facts and replay into the existing envelope, making no certification decision."""
    return _strengthening_strengthen_OptimisationOutcome(request=request, report=composition.report, witness=composition.returned_witness, replay=replay_report, declared_arity=composition.declared_arity, stages_completed=composition.stages_completed, stage_statuses=composition.stage_statuses, stage_solver_native=composition.stage_solver_native)


def _strengthening_strengthen__solve_lexicographic_strengthened(context, request, *, components_1, outcome_1, move_floor, policy, execution=None):
    """Use fresh models/cuts per stage and exact primary fixing; hint only stage one and reuse composition."""
    outcomes = (outcome_1,)
    settings = (request.settings,)
    if outcome_1.status == _strengthening_strengthen_STATUS_PROVEN_OPTIMAL:
        primary_optimum = outcome_1.incumbent_value.payload.value
        model_2 = _strengthening_strengthen_execution_call(_strengthening_strengthen_build_model, execution, context, horizon=request.horizon)
        _strengthening_strengthen_post_all(model_2, plan=policy.cuts, precedence_view=context.precedence_view, m_lb=move_floor.m_lb)
        components_2 = _strengthening_strengthen_build_objective(model_2, request)
        _strengthening_strengthen_stage_equality(model_2, components_2[0], primary_optimum)
        outcomes += (_strengthening_strengthen_execution_call(_strengthening_strengthen_solve, execution, model_2, request, components_2[1]),)
        settings += (request.settings,)
    composition = _strengthening_strengthen_execution_call(_strengthening_strengthen_compose_stages, execution, request, components_1, outcomes, settings)
    replay_report = None
    if composition.returned_witness is not None:
        replay_report = _strengthening_strengthen_validate_and_cross_check(context, request, composition.status, composition.returned_witness, composition.report.objective)
    return _strengthening_strengthen__assemble_lexicographic_outcome(request, composition, replay_report)


@dataclass(frozen=True, init=False)
class _BaseHorizonAdmission:
    """Pure, request-bound admission; evaluate the base horizon once."""
    context: object
    request: object
    t_safe: int

    def __init__(self, context, request, rule_id):
        t_safe = context.precedence_view.t_safe
        if request.horizon != t_safe:
            raise _strengthening_strengthen__sve(rule_id, f'solve_strengthened is the production-T_safe strengthening entry point: it requires request.horizon == t_safe, but the request carries {request.horizon} against t_safe = {t_safe}. M8a+ may replace T_safe only by an equal-or-smaller authorised tightened horizon, which is what makes the acceptance claim literally C*_strengthened = C*_{{T_safe}}; a caller wanting a different base horizon uses the unstrengthened M8a path')
        object.__setattr__(self, 'context', context)
        object.__setattr__(self, 'request', request)
        object.__setattr__(self, 't_safe', t_safe)


def solve_strengthened(context, request, *, move_floor, policy):
    """Released entry point: enforce the base binding before delegation."""
    admission = _BaseHorizonAdmission(context, request, 'M8AP-BIND-BASE-HORIZON')
    return solve_strengthened_budgeted(context, request, move_floor=move_floor, policy=policy, _base_admission=admission)


@_strengthening_strengthen_objective_job
def solve_strengthened_budgeted(context, request, *, move_floor, policy, execution=None, _base_admission=None):
    """Bind T_safe before side effects; construct one seed and solve the enabled strengthened path under its budget."""
    if _base_admission is None:
        _base_admission = _BaseHorizonAdmission(context, request, 'M8AP-BIND-BASE-HORIZON')
    elif execution is not None or type(_base_admission) is not _BaseHorizonAdmission or _base_admission.context is not context or (_base_admission.request is not request):
        raise TypeError('base admission belongs only to its exact legacy call')
    view = context.precedence_view
    t_safe = _base_admission.t_safe
    seed = _strengthening_strengthen_execution_call(_strengthening_strengthen_build_serial_seed, execution, context)
    if policy.tighten_horizon:
        horizon = _strengthening_strengthen_tighten(family=request.objective_family, lam_hat=request.lam_hat, t_safe=t_safe, g1=view.g1, g2=view.g2, m_lb=move_floor.m_lb, metrics=seed.metrics)
    else:
        horizon = _strengthening_strengthen_TightenedHorizon(value=t_safe, source=_strengthening_strengthen_HORIZON_SAFE, t_safe=t_safe, applied=False)
    request_prime = dataclasses.replace(request, horizon=horizon.value)
    model_1 = _strengthening_strengthen_execution_call(_strengthening_strengthen_build_model, execution, context, horizon=request_prime.horizon)
    cuts = _strengthening_strengthen_post_all(model_1, plan=policy.cuts, precedence_view=context.precedence_view, m_lb=move_floor.m_lb)
    if policy.hint:
        _strengthening_strengthen_install_hint(model_1, seed.witness)
    components_1 = _strengthening_strengthen_build_objective(model_1, request_prime)
    outcome_1 = _strengthening_strengthen_execution_call(_strengthening_strengthen_solve, execution, model_1, request_prime, components_1[0])
    if outcome_1.status == _strengthening_strengthen_STATUS_INFEASIBLE:
        raise _strengthening_strengthen__sve('M8AP-STRENGTHENED-INFEASIBLE', 'the strengthened stage-1 model reported INFEASIBLE. The contiguous-prefix and mediated-depth cuts are Class B -- dominance-preserving, and not valid inequalities for every raw F_core point -- so this certifies nothing about F_core and is never relabelled as a baseline infeasibility or returned as a scientific result')
    family = request_prime.objective_family
    if family == _strengthening_strengthen_FAMILY_CENTRAL_OBJECTIVE:
        outcome = _strengthening_strengthen_certify_scalar(context, request_prime, components_1[0], outcome_1)
    elif family in (_strengthening_strengthen_FAMILY_MOVE_ENDPOINT, _strengthening_strengthen_FAMILY_PURE_DEPTH):
        outcome = _strengthening_strengthen_execution_call(_strengthening_strengthen__solve_lexicographic_strengthened, execution, context, request_prime, components_1=components_1, outcome_1=outcome_1, move_floor=move_floor, policy=policy)
    else:
        raise _strengthening_strengthen__sve('M8AP-INTERNAL-DISPATCH-UNHANDLED', f'objective family {family!r} is none of the three frozen M8a families. An unrecognised family is impossible on a constructed OptimisationRequest, so this is an M8a+ internal defect and raises rather than returning a result')
    return StrengthenedOutcome(outcome=outcome, horizon=horizon, cuts=cuts, seed=seed)
