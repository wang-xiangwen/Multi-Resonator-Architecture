from __future__ import annotations
import math
from dataclasses import dataclass
import numpy as np
import scipy
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.optimize._highspy import _core as _highs_core
from scipy.sparse import csc_matrix
from mrdc.milp_model import build_index, build_program, objective_stages, with_equality_row
from mrdc.solver_policy import (
    _agreement_vocabulary_STATUS_INCUMBENT as STATUS_INCUMBENT,
    _agreement_vocabulary_STATUS_INFEASIBLE as STATUS_INFEASIBLE,
    _agreement_vocabulary_STATUS_PROVEN_OPTIMAL as STATUS_PROVEN_OPTIMAL,
    _agreement_vocabulary_STATUS_UNKNOWN as STATUS_UNKNOWN,
)
from mrdc.errors import StructuralValidationError
from mrdc.model_instance import PhysicalQubitId, ResonatorId, RoutedGateId
from mrdc.model_instance import GateOp, Layer, Load, Schedule, Unload
from mrdc.solver_policy import OptimisationRequest
from mrdc.solver_policy import LABEL_DEPTH_ALL, LABEL_MOVE_COUNT, LABEL_WEIGHTED_ALL
from mrdc.replay import ReplayContext, Restrictions
from mrdc.replay import replay
_TYPE_NAME = "mrdc.agreement.backend"
_METRIC_CERTIFIED = "certified"


def _sve(rule_id, detail, *, type_name=_TYPE_NAME):
    return StructuralValidationError(
        type_name=type_name, rule_id=rule_id, detail=detail
    )


SCIPY_VERSION = "1.17.1"
HIGHS_VERSION = "1.12.0"
MILP_OPTIONS = {
    "disp": False,
    "presolve": True,
    "mip_rel_gap": 0,
}
RAW_STATUS_DOMAIN = (0, 1, 2, 3, 4)
INTEGER_TOLERANCE = 1e-6


def require_pinned_backend() -> None:
    """Refuse loudly if the installed backend is not the pinned one.

    Version-change loudness in the ``M7-D015`` P1 idiom: the measured
    status translation, the measured option set and the measured
    tolerance are statements about **one** release, so a different release
    must fail here rather than be silently reinterpreted.
    """
    installed = scipy.__version__
    if installed != SCIPY_VERSION:
        raise _sve(
            "M8D-BACKEND-VERSION",
            f"requirements-milp.txt pins scipy=={SCIPY_VERSION} but "
            f"scipy.__version__ is {installed!r}. M8d's status "
            "translation, option set and integrality tolerance were "
            "MEASURED against the pin; a different release must fail here "
            "rather than be silently reinterpreted",
        )
    measured = (
        f"{_highs_core.HIGHS_VERSION_MAJOR}."
        f"{_highs_core.HIGHS_VERSION_MINOR}."
        f"{_highs_core.HIGHS_VERSION_PATCH}"
    )
    if measured != HIGHS_VERSION:
        raise _sve(
            "M8D-BACKEND-VERSION",
            f"r42 records the bundled HiGHS release {HIGHS_VERSION}, but "
            f"the installed wheel bundles {measured}",
        )


_STATUS_TABLE = {
    0: STATUS_PROVEN_OPTIMAL,
    1: None,
    2: STATUS_INFEASIBLE,
    3: None,
    4: STATUS_UNKNOWN,
}


def translate_status(raw, *, has_incumbent):
    """Translate the pinned MILP domain, refusing unmeasured or unbounded codes.
    
    0 gives proven_optimal subject to bound closure; 1 gives incumbent with a
    solution, unknown without; 2 is infeasible; 3 raises; 4 is unknown. Limit code 1
    is handled even though frozen policy configures no limit.
    """
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise _sve(
            "M8D-BACKEND-STATUS",
            f"the raw backend status must be an int, not {type(raw).__name__}",
        )
    if raw not in _STATUS_TABLE:
        raise _sve(
            "M8D-BACKEND-UNKNOWN-STATUS",
            f"raw status {raw} is outside the measured status domain "
            f"{RAW_STATUS_DOMAIN} of scipy {SCIPY_VERSION}; M8d refuses to "
            "default an unmeasured code to a scientific status",
        )
    if raw == 3:
        raise _sve(
            "M8D-INTERNAL-UNBOUNDED",
            "the backend reported the program unbounded, but every M8d "
            "program is a bounded 0/1 program with finite integer "
            "objective coefficients. This is an M8d formulation defect, "
            "not a scientific result, and is never reported as 'unknown'",
        )
    if raw == 1:
        return STATUS_INCUMBENT if has_incumbent else STATUS_UNKNOWN
    return _STATUS_TABLE[raw]


def recover_integers(values, *, what="solution vector"):
    """Recover an integer tuple from the backend's float vector.

    Each value must lie within ``INTEGER_TOLERANCE`` of an integer; it is
    then recovered as that integer. **Nothing is ever rounded silently** --
    a value outside the tolerance is a structured refusal, because a
    non-integral binary would mean the returned point is not a schedule
    and every downstream quantity computed from it would be fiction.
    """
    if values is None:
        raise _sve(
            "M8D-BACKEND-NO-SOLUTION",
            f"{what} is absent; integer recovery has nothing to recover "
            "and never invents a point",
        )
    recovered = []
    for position, value in enumerate(values):
        as_float = float(value)
        nearest = round(as_float)
        if abs(as_float - nearest) > INTEGER_TOLERANCE:
            raise _sve(
                "M8D-BACKEND-NON-INTEGRAL",
                f"{what} component {position} is {as_float!r}, which is "
                f"further than {INTEGER_TOLERANCE} from any integer. Every "
                "M8d variable is binary and every coefficient is an "
                "integer, so a non-integral value is a backend or "
                "formulation defect; M8d refuses it rather than rounding "
                "it into a schedule",
            )
        recovered.append(int(nearest))
    return tuple(recovered)


def certified_lower_bound(raw_bound, *, scale):
    """The guarded integer lower bound from the backend's MIP dual bound.

    Every objective coefficient is an integer and every variable is
    binary, so every feasible scaled objective value is an integer.
    ``ceil(raw_bound - INTEGER_TOLERANCE)`` is therefore a sound integer
    lower bound on the scaled optimum: the tolerance is subtracted before
    the ceiling so a dual bound reported a hair *above* an integer cannot
    manufacture a bound one unit too strong.

    Returns ``None`` when the backend supplied no bound; a missing bound is
    an absence, never a zero.
    """
    if raw_bound is None:
        return None
    if isinstance(scale, bool) or not isinstance(scale, int) or scale < 1:
        raise _sve(
            "M8D-BIND-TYPE",
            "scale is a positive integer denominator (M1-D010)",
        )
    as_float = float(raw_bound)
    if not math.isfinite(as_float):
        return None
    return int(math.ceil(as_float - INTEGER_TOLERANCE))


def _matrix(program):
    """The program's rows as a sparse matrix plus its two bound vectors.

    This is the **one** place a float is constructed on the M8d path, and
    it is constructed only because the backend's array interface is
    typed ``float64``. Every entry is an exact small integer (``0`` or
    ``+-1``, or an exact integer objective weight), so the conversion is
    lossless; no computed quantity, no hashed preimage, no certified tuple
    and no manifest value is ever produced from these arrays.
    """
    n_rows = len(program.rows)
    n_cols = program.n_variables
    data = []
    row_indices = []
    col_indices = []
    lower = np.empty(n_rows, dtype=float)
    upper = np.empty(n_rows, dtype=float)
    for position, row in enumerate(program.rows):
        for index, coefficient in row.terms:
            data.append(float(coefficient))
            row_indices.append(position)
            col_indices.append(index)
        lower[position] = -np.inf if row.lower is None else float(row.lower)
        upper[position] = np.inf if row.upper is None else float(row.upper)
    matrix = csc_matrix(
        (data, (row_indices, col_indices)), shape=(n_rows, n_cols)
    )
    return matrix, lower, upper


@dataclass(frozen=True)
class MilpStageResult:
    """One completed MILP stage: its status, its integer-native values.

    ``incumbent_value`` and ``certified_lb`` are **exact integers in the
    stage's scaled units**, or ``None`` when absent. Neither is ever a
    float, and ``incumbent_value`` is recomputed from the integer
    coefficient vector rather than read from the backend's ``fun``.

    ``raw_status`` and ``raw_message`` are solver-report provenance: they
    are recorded so Review can verify the translation, and they enter no
    scientific hash.
    """

    label: str
    scale: int
    status: str
    incumbent_value: int | None
    certified_lb: int | None
    raw_status: int
    raw_message: str


@dataclass(frozen=True)
class MilpOutcome:
    """One completed independent-MILP optimisation record.

    Deliberately mirrors ``OptimisationOutcome``'s *shape* so the two
    encodings' results are comparable field by field, while sharing none
    of its construction code. Not canonical: no ``to_cser``, no
    ``content_hash``, no ``TYPE_REGISTRY`` entry, no manifest key.
    """

    request: OptimisationRequest
    restrictions: Restrictions
    stages: tuple
    declared_arity: int
    stages_completed: int
    witness: Schedule | None
    replay: object


def _solve_stage(program, stage):
    """Solve one stage exactly once and return its integer-native result."""
    matrix, lower, upper = _matrix(program)
    result = milp(
        c=np.asarray(stage.coefficients, dtype=float),
        constraints=LinearConstraint(matrix, lower, upper),
        integrality=np.ones(program.n_variables, dtype=float),
        bounds=Bounds(0, 1),
        options=dict(MILP_OPTIONS),
    )
    raw_status = int(result.status)
    raw_message = str(result.message)
    has_incumbent = result.x is not None
    status = translate_status(raw_status, has_incumbent=has_incumbent)

    if status == STATUS_INFEASIBLE or not has_incumbent:
        return (
            MilpStageResult(
                label=stage.label,
                scale=stage.scale,
                status=status,
                incumbent_value=None,
                certified_lb=None,
                raw_status=raw_status,
                raw_message=raw_message,
            ),
            None,
        )

    assignment = recover_integers(result.x)
    incumbent = sum(
        coefficient * value
        for coefficient, value in zip(stage.coefficients, assignment)
        if coefficient
    )
    bound = certified_lower_bound(
        getattr(result, "mip_dual_bound", None), scale=stage.scale
    )
    if status == STATUS_PROVEN_OPTIMAL:
        if bound is None:
            raise _sve(
                "M8D-INTERNAL-OPTIMAL-NO-BOUND",
                "the backend reported an optimal solve but supplied no MIP "
                "dual bound, so the certificate cannot be re-derived. "
                "Solver status alone never establishes validity",
            )
        if bound != incumbent:
            raise _sve(
                "M8D-INTERNAL-OPTIMAL-BOUND-OPEN",
                f"the backend reported an optimal solve at scaled "
                f"incumbent {incumbent}, but the guarded certified lower "
                f"bound is {bound}. Under the frozen mip_rel_gap = 0 "
                "policy an optimal status must come with a closed bound; a "
                "gap here is a backend inconsistency and is never quietly "
                "downgraded or quietly accepted",
            )
    return (
        MilpStageResult(
            label=stage.label,
            scale=stage.scale,
            status=status,
            incumbent_value=incumbent,
            certified_lb=bound,
            raw_status=raw_status,
            raw_message=raw_message,
        ),
        assignment,
    )


def reconstruct_witness(index, assignment) -> Schedule:
    """Rebuild Schedule from the integer assignment, deleting only empty layers.
    
    Empty-layer deletion preserves state continuity, MOVE count and precedence.
    The independent M4 validator, not reconstruction, establishes semantic legality.
    """
    layers = []
    for layer in range(index.horizon):
        operations = []
        for q, r in index.pairs:
            if assignment[index.load(q, r, layer)]:
                operations.append(
                    Load(PhysicalQubitId(q), ResonatorId(r))
                )
            if assignment[index.unload(q, r, layer)]:
                operations.append(
                    Unload(PhysicalQubitId(q), ResonatorId(r))
                )
        for gate in index.gates:
            if assignment[index.x(gate, layer)]:
                operations.append(GateOp(RoutedGateId(gate)))
        if operations:
            layers.append(Layer(tuple(operations)))
    return Schedule(tuple(layers))


def solve_milp(context, request, *, restrictions) -> MilpOutcome:
    """Solve the independent formulation with exact staged primary fixing.
    
    Start a later stage only after primary proof; never scalarise the hierarchy.
    Replay the selected final witness and reproduce every scaled incumbent before
    returning. Invalid replay or objective mismatch raises a structured defect.
    """
    require_pinned_backend()
    if not isinstance(context, ReplayContext):
        raise _sve(
            "M8D-BIND-TYPE",
            "context must be the frozen M4 ReplayContext, not "
            f"{type(context).__name__}",
        )
    if not isinstance(request, OptimisationRequest):
        raise _sve(
            "M8D-BIND-TYPE",
            "request must be the frozen OptimisationRequest, not "
            f"{type(request).__name__}; the objective family, lambda-hat, "
            "horizon and settings are stated together or not at all",
        )
    if not isinstance(restrictions, Restrictions):
        raise _sve(
            "M8D-BIND-TYPE",
            "restrictions must be the frozen M4 Restrictions value, not "
            f"{type(restrictions).__name__}",
        )

    index = build_index(context, horizon=request.horizon)
    program = build_program(
        context, horizon=request.horizon, restrictions=restrictions
    )
    stages = objective_stages(
        index, family=request.objective_family, lam_hat=request.lam_hat
    )

    results = []
    assignment = None
    active = program
    for position, stage in enumerate(stages):
        result, recovered = _solve_stage(active, stage)
        results.append(result)
        if result.status != STATUS_PROVEN_OPTIMAL:
            # A stage that fell short of proof stops the hierarchy: a
            # later stage constrained by an uncertified earlier optimum
            # would be a statement about the wrong feasible set.
            assignment = recovered if recovered is not None else assignment
            break
        assignment = recovered
        if position + 1 < len(stages):
            active = with_equality_row(
                active,
                label=f"stage-fix[{stage.label}]",
                coefficients=stage.coefficients,
                value=result.incumbent_value,
            )

    witness = None
    report = None
    if assignment is not None:
        witness = reconstruct_witness(index, assignment)
        report = replay(
            context, witness, restrictions, metric_label=_METRIC_CERTIFIED
        )
        if report.verdict.tag != "valid":
            raise _sve(
                "M8D-INTERNAL-WITNESS-REPLAY-INVALID",
                "the MILP returned a witness the frozen M4 validator "
                "refuses. A solver objective without replay validity is "
                "never sufficient for agreement, and this is a fail-closed "
                "defect rather than a downgraded verdict",
            )
        _cross_check(report, results, request.lam_hat)

    return MilpOutcome(
        request=request,
        restrictions=restrictions,
        stages=tuple(results),
        declared_arity=len(stages),
        stages_completed=len(results),
        witness=witness,
        replay=report,
    )


def _metric_int(report, position, label):
    metric = report.metrics[position]
    if metric.tag != "val":
        raise _sve(
            "M8D-INTERNAL-METRIC-UNAVAILABLE",
            f"the replay report does not carry a value for {label}, so the "
            "objective/witness cross-check cannot be performed",
        )
    return metric.payload.value


def _cross_check(report, results, lam_hat):
    """Require every scaled incumbent to equal its independently replayed value.
    
    Weighted values use exact b*m+a*D_all. Unknown component labels raise; no
    floating arithmetic or silent unchecked component is permitted.
    """
    move = _metric_int(report, 0, "m")
    depth_all = _metric_int(report, 1, "D_all")
    for result in results:
        if result.incumbent_value is None:
            continue
        if result.label == LABEL_MOVE_COUNT:
            expected = move * result.scale
        elif result.label == LABEL_DEPTH_ALL:
            expected = depth_all * result.scale
        elif result.label == LABEL_WEIGHTED_ALL:
            expected = (
                lam_hat.denominator * move + lam_hat.numerator * depth_all
            )
        else:
            raise _sve(
                "M8D-INTERNAL-UNKNOWN-COMPONENT",
                f"no replay cross-check is registered for objective "
                f"component {result.label!r}; an unchecked component would "
                "be an objective nothing independently confirms",
            )
        if result.incumbent_value != expected:
            raise _sve(
                "M8D-INTERNAL-OBJECTIVE-WITNESS-MISMATCH",
                f"component {result.label} reports scaled incumbent "
                f"{result.incumbent_value} at scale {result.scale}, but "
                f"the replayed witness gives {expected}",
            )


def is_certified_milp_tuple(outcome) -> bool:
    """Require full arity, every stage optimal, valid replay and closed bounds.
    
    Re-derive the MILP-side conjunction independently rather than sharing CP-SAT's
    predicate or treating an earlier absence of exceptions as proof.
    """
    if not isinstance(outcome, MilpOutcome):
        raise _sve(
            "M8D-BIND-TYPE",
            "outcome must be the M8d MilpOutcome, not "
            f"{type(outcome).__name__}",
        )
    if outcome.stages_completed != outcome.declared_arity:
        return False
    if len(outcome.stages) != outcome.declared_arity:
        return False
    if any(stage.status != STATUS_PROVEN_OPTIMAL for stage in outcome.stages):
        return False
    if outcome.witness is None or outcome.replay is None:
        return False
    if outcome.replay.verdict.tag != "valid":
        return False
    for stage in outcome.stages:
        if stage.incumbent_value is None or stage.certified_lb is None:
            return False
        if stage.certified_lb != stage.incumbent_value:
            return False
    return True


def certified_tuple(outcome) -> tuple:
    """The certified objective tuple: ``(label, scaled incumbent)`` pairs.

    In the setting's own component order, which **is** the hierarchy. This
    is the object ``thesis.tex:1363`` makes agreement an equality of.
    ``D_med`` is deliberately **not** a component (``M8d-A5``).
    """
    return tuple(
        (stage.label, stage.incumbent_value) for stage in outcome.stages
    )
