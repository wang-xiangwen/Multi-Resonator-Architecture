from __future__ import annotations
from dataclasses import dataclass
from fractions import Fraction
from ortools.sat.python import cp_model
from mrdc.bounds_data import (
    InteractionSupport as _bounds_cover_InteractionSupport,
    ResolverDomains as _bounds_cover_ResolverDomains,
)
from mrdc.bounds_data import (
    AUX_BOUNDED as _bounds_cover_AUX_BOUNDED,
    AUX_EXACT as _bounds_cover_AUX_EXACT,
    AUX_NOT_APPLICABLE as _bounds_cover_AUX_NOT_APPLICABLE,
    AUX_UNAVAILABLE as _bounds_cover_AUX_UNAVAILABLE,
    require_aux_state as _bounds_cover_require_aux_state,
)
from mrdc.errors import StructuralValidationError as _bounds_cover_StructuralValidationError
from mrdc.solver_policy import SolverSettings as _bounds_cover_SolverSettings
_bounds_cover_RAW_UNKNOWN = 0
_bounds_cover_RAW_MODEL_INVALID = 1
_bounds_cover_RAW_FEASIBLE = 2
_bounds_cover_RAW_INFEASIBLE = 3
_bounds_cover_RAW_OPTIMAL = 4
_bounds_cover_MS_PER_S = 1000
_bounds_cover_INT64_MAX = 2 ** 63 - 1


def _bounds_cover_sve(rule_id, detail, *, type_name='CoverOutcome'):
    return _bounds_cover_StructuralValidationError(type_name=type_name, rule_id=rule_id, detail=detail)


def _bounds_cover_require_count(value, what):
    """A cover cardinality is a nonnegative plain ``int``, never a bool."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise _bounds_cover_sve('M8C-BIND-TYPE', f'{what} must be a plain int, not {type(value).__name__}')
    if value < 0:
        raise _bounds_cover_sve('M8C-BIND-COVER-VALUE', f'{what} is {value}; a cover cardinality is never negative')
    return value


@dataclass(frozen=True)
class CoverOutcome:
    """Tau-valued auxiliary state, certified lower bound and feasible upper incumbent.

    Exact has equal present slots; bounded has lower<=upper; unavailable has
    both absent. Zero is an ordinary exact cover number, including empty support,
    so not_applicable is inadmissible. Never interchange incumbent and bound.
    """
    state: str
    certified_bound: int | None
    incumbent: int | None

    def __post_init__(self) -> None:
        _bounds_cover_require_aux_state(self.state, type_name='CoverOutcome')
        if self.state == _bounds_cover_AUX_NOT_APPLICABLE:
            raise _bounds_cover_sve('M8C-BIND-COVER-STATE', 'not_applicable is inadmissible for a Family-A cover outcome: a cover number is defined for every admissible instance, and an empty interaction support has the ordinary certified value 0 rather than an undefined one')
        if self.state == _bounds_cover_AUX_UNAVAILABLE:
            if self.certified_bound is not None or self.incumbent is not None:
                raise _bounds_cover_sve('M8C-BIND-COVER-VALUE', 'an unavailable cover outcome carries no value in either slot; unavailable is a state and is never represented by a number, least of all by 0')
            return
        if self.certified_bound is None or self.incumbent is None:
            raise _bounds_cover_sve('M8C-BIND-COVER-VALUE', f'a {self.state!r} cover outcome must carry both a certified lower bound and an incumbent upper bound')
        _bounds_cover_require_count(self.certified_bound, 'certified_bound')
        _bounds_cover_require_count(self.incumbent, 'incumbent')
        if self.certified_bound > self.incumbent:
            raise _bounds_cover_sve('M8C-INTERNAL-BOUND-ABOVE-INCUMBENT', f'the certified lower bound {self.certified_bound} exceeds the incumbent {self.incumbent}; a lower bound above a witnessed feasible value is impossible and is an M8c defect, never a scientific result')
        if self.state == _bounds_cover_AUX_EXACT and self.certified_bound != self.incumbent:
            raise _bounds_cover_sve('M8C-INTERNAL-EXACT-GAP', f'an exact cover outcome has bound {self.certified_bound} and incumbent {self.incumbent}; at a certified optimum these are the same integer, so a gap means the result is at best bounded and must not be labelled exact')


def _bounds_cover_require_support(support):
    if not isinstance(support, _bounds_cover_InteractionSupport):
        raise _bounds_cover_sve('M8C-BIND-TYPE', f'support must be the InteractionSupport value the M8c support layer derives, not {type(support).__name__}; the cover auxiliaries never rebuild E_int or V_int', type_name='InteractionSupport')
    return support


def _bounds_cover_require_settings(settings):
    if not isinstance(settings, _bounds_cover_SolverSettings):
        raise _bounds_cover_sve('M8C-BIND-TYPE', f'settings must be the frozen SolverSettings value, not {type(settings).__name__}; the tier a run belongs to is stated at the call site and never defaulted', type_name='SolverSettings')
    return settings


def _bounds_cover_require_matching_domains(support, domains):
    """The domains must be the ones derived for **this** support.

    Cross-checked rather than assumed: a pair cover built from one
    instance's edges and another's resolver domains would be a silently
    different mathematical problem whose optimum means nothing.
    """
    if not isinstance(domains, _bounds_cover_ResolverDomains):
        raise _bounds_cover_sve('M8C-BIND-TYPE', f'domains must be the ResolverDomains value the M8c support layer derives, not {type(domains).__name__}', type_name='ResolverDomains')
    if tuple((edge for edge, _ in domains.edge_domains)) != support.edges:
        raise _bounds_cover_sve('M8C-BIND-DOMAIN-MISMATCH', 'the resolver domains were not derived for this interaction support: their edge sequence differs from E_int')
    if tuple((qubit for qubit, _ in domains.vertex_domains)) != support.vertices:
        raise _bounds_cover_sve('M8C-BIND-DOMAIN-MISMATCH', 'the resolver domains were not derived for this interaction support: their vertex sequence differs from V_int')
    return domains


def _bounds_cover_require_objective_shape(model):
    """Require integer coefficients, zero offset and compatible scale before reading the integer bound (N1)."""
    proto = model.proto
    if proto.has_floating_point_objective():
        raise _bounds_cover_sve('M8C-INTERNAL-OBJECTIVE-SHAPE', 'the model carries a floating-point objective; M8c builds only exact integer objectives, and the integer bound field is meaningless for a float objective', type_name='_require_objective_shape')
    objective = proto.objective
    if Fraction(objective.offset) != 0:
        raise _bounds_cover_sve('M8C-INTERNAL-OBJECTIVE-SHAPE', f"the objective carries a nonzero offset ({objective.offset!r}); the integer bound field bounds the objective's integer EXPRESSION, which equals the stated objective only when the offset is zero", type_name='_require_objective_shape')
    if Fraction(objective.scaling_factor) not in (Fraction(0), Fraction(1)):
        raise _bounds_cover_sve('M8C-INTERNAL-OBJECTIVE-SHAPE', f'the objective carries a scaling factor ({objective.scaling_factor!r}); zero means one, and no other value leaves the integer expression equal to the objective M8c states', type_name='_require_objective_shape')
    for coefficient in objective.coeffs:
        if isinstance(coefficient, bool) or not isinstance(coefficient, int):
            raise _bounds_cover_sve('M8C-INTERNAL-OBJECTIVE-SHAPE', f'every objective coefficient must be an integer, not {type(coefficient).__name__}', type_name='_require_objective_shape')
        if abs(coefficient) > _bounds_cover_INT64_MAX:
            raise _bounds_cover_sve('M8C-INTERNAL-OBJECTIVE-SHAPE', f'objective coefficient {coefficient} lies outside the int64 domain the solver represents', type_name='_require_objective_shape')


def _bounds_cover_require_gap_settings(parameters):
    """Check effective relative gap zero and absolute gap below one (N2).

    An integer objective remains exact under a subunit absolute tolerance. Set
    neither tolerance here; verify the pinned effective settings after configuration.
    """
    if not Fraction(parameters.absolute_gap_limit) < 1:
        raise _bounds_cover_sve('M8C-INTERNAL-GAP-LIMIT', f'absolute_gap_limit is {parameters.absolute_gap_limit!r}; a value >= 1 lets the release report OPTIMAL for an incumbent that is not a true integer optimum, which would make an exactness claim false', type_name='_require_gap_settings')
    if Fraction(parameters.relative_gap_limit) != 0:
        raise _bounds_cover_sve('M8C-INTERNAL-GAP-LIMIT', f'relative_gap_limit is {parameters.relative_gap_limit!r}; any nonzero relative tolerance lets the release report OPTIMAL short of a true optimum', type_name='_require_gap_settings')


def _bounds_cover_certified_integer_bound(response):
    """Read integer-native inner_objective_lower_bound unchanged after N1; display doubles are not bounds."""
    bound = response.inner_objective_lower_bound
    if isinstance(bound, bool) or not isinstance(bound, int):
        raise _bounds_cover_sve('M8C-INTERNAL-BOUND-TYPE', f'inner_objective_lower_bound arrived as {type(bound).__name__} rather than an int; the integer-native bound path requires the field to be the int64 the pinned release documents, and no float is ever converted here', type_name='_certified_integer_bound')
    return bound


def _bounds_cover_build_vertex_cover_model(support):
    """Build v per support vertex and one covering row per edge; minimise sum(v) in canonical support order."""
    model = cp_model.CpModel()
    variables = {qubit.value: model.new_bool_var(f'v_{qubit.value}') for qubit in support.vertices}
    for first, second in support.edges:
        model.add(variables[first.value] + variables[second.value] >= 1)
    expression = sum((variables[qubit.value] for qubit in support.vertices))
    model.minimize(expression)
    return (model, expression)


def _bounds_cover_build_pair_cover_model(support, domains):
    """Build y[q,r] only over V_int and its interaction resolver domains.

    Each edge has sum_(r in R_e)(y[u,r]+y[v,r])>=1. Domain containment guarantees
    every term exists; use canonical support/domain order for variables and rows.
    """
    model = cp_model.CpModel()
    variables = {}
    for qubit, domain in domains.vertex_domains:
        for resonator in domain:
            key = (qubit.value, resonator.value)
            variables[key] = model.new_bool_var(f'y_{qubit.value}_{resonator.value}')
    for (first, second), domain in domains.edge_domains:
        terms = []
        for resonator in domain:
            terms.append(variables[first.value, resonator.value])
            terms.append(variables[second.value, resonator.value])
        model.add(sum(terms) >= 1)
    expression = sum((variables[key] for key in variables))
    model.minimize(expression)
    return (model, expression)


def _bounds_cover_solve(model, expression, settings):
    """Return one raw status/assignment/incumbent/bound tuple; absent assignments carry no numbers."""
    diagnostic = model.validate()
    if diagnostic:
        raise _bounds_cover_sve('M8C-INTERNAL-MODEL-INVALID', f'the cover model M8c built is structurally invalid and was refused before any solve: {diagnostic}', type_name='_solve')
    _bounds_cover_require_objective_shape(model)
    solver = cp_model.CpSolver()
    solver.parameters.num_workers = settings.workers
    solver.parameters.random_seed = settings.seed
    if settings.time_limit_ms is not None:
        solver.parameters.max_time_in_seconds = settings.time_limit_ms / _bounds_cover_MS_PER_S
    _bounds_cover_require_gap_settings(solver.parameters)
    raw = int(solver.solve(model))
    response = solver.response_proto
    solution = response.solution
    has_solution = len(solution) > 0
    if not has_solution:
        return (raw, False, None, None)
    expected = len(model.proto.variables)
    if len(solution) != expected:
        raise _bounds_cover_sve('M8C-INTERNAL-ASSIGNMENT-INCOMPLETE', f'the solver returned {len(solution)} values for {expected} variables; a partial assignment is never silently padded', type_name='_solve')
    return (raw, True, solver.value(expression), _bounds_cover_certified_integer_bound(response))


def _bounds_cover_outcome_from_response(raw, has_solution, incumbent, bound, *, what):
    """OPTIMAL -> exact, FEASIBLE -> bounded, UNKNOWN -> unavailable.

    MODEL_INVALID and INFEASIBLE raise: all-one selections satisfy admissible
    cover models. Bound<=incumbent and exact equality are required, never used
    to promote a status; only raw OPTIMAL authorises exact.
    """
    if raw == _bounds_cover_RAW_MODEL_INVALID:
        raise _bounds_cover_sve('M8C-INTERNAL-MODEL-INVALID', f'the solver reported MODEL_INVALID for the {what} model; the model M8c built is defective and this is never a state', type_name='_outcome_from_response')
    if raw == _bounds_cover_RAW_INFEASIBLE:
        raise _bounds_cover_sve('M8C-INTERNAL-COVER-INFEASIBLE', f"the solver reported INFEASIBLE for the {what} model, which is unreachable by construction: selecting every variable covers every edge, because each edge's resolver domain is nonempty. This is an M8c model-construction defect, never a result", type_name='_outcome_from_response')
    if raw == _bounds_cover_RAW_OPTIMAL and has_solution:
        return CoverOutcome(state=_bounds_cover_AUX_EXACT, certified_bound=bound, incumbent=incumbent)
    if raw == _bounds_cover_RAW_FEASIBLE and has_solution:
        return CoverOutcome(state=_bounds_cover_AUX_BOUNDED, certified_bound=bound, incumbent=incumbent)
    if raw == _bounds_cover_RAW_UNKNOWN:
        return CoverOutcome(state=_bounds_cover_AUX_UNAVAILABLE, certified_bound=None, incumbent=None)
    if raw in (_bounds_cover_RAW_OPTIMAL, _bounds_cover_RAW_FEASIBLE):
        raise _bounds_cover_sve('M8C-INTERNAL-ASSIGNMENT-INCOMPLETE', f"the solver reported status {raw} for the {what} model without an assignment; a status that decides something in M8c's favour must carry one", type_name='_outcome_from_response')
    raise _bounds_cover_sve('M8C-INTERNAL-UNKNOWN-STATUS', f'the solver returned unrecognised status {raw!r} for the {what} model; the pinned release documents exactly five codes and an unrecognised one is never silently mapped', type_name='_outcome_from_response')


def vertex_cover_number(support, settings) -> CoverOutcome:
    """Return certified exact tau_VC from support alone; empty support returns zero without solve.

    Nonoptimal states raise because the MOVE-floor fallback requires an exact
    vertex-cover number. Resolver/topology information cannot affect this optimum.
    """
    _bounds_cover_require_support(support)
    _bounds_cover_require_settings(settings)
    if support.is_empty():
        return CoverOutcome(state=_bounds_cover_AUX_EXACT, certified_bound=0, incumbent=0)
    model, expression = _bounds_cover_build_vertex_cover_model(support)
    raw, has_solution, incumbent, bound = _bounds_cover_solve(model, expression, settings)
    outcome = _bounds_cover_outcome_from_response(raw, has_solution, incumbent, bound, what='vertex-cover')
    if outcome.state != _bounds_cover_AUX_EXACT:
        raise _bounds_cover_sve('M8C-INTERNAL-VC-NOT-EXACT', f"the vertex-cover solve returned a {outcome.state!r} outcome; an approximate tau_VC is inadmissible because m_LB^VC is the MOVE floor's always-available fallback, so it is refused rather than reported as a weaker result", type_name='vertex_cover_number')
    return outcome


def pair_cover_number(support, domains, settings) -> CoverOutcome:
    """Return tau_cov or its certified bracket on matching support/resolver domains.

    Empty support returns exact zero without solve. Unlike vertex cover, bounded
    results are retained with separate lower-bound and upper-incumbent slots.
    An empty resolver domain is a broken premise, not empty interaction support.
    """
    _bounds_cover_require_support(support)
    _bounds_cover_require_matching_domains(support, domains)
    _bounds_cover_require_settings(settings)
    if support.is_empty():
        return CoverOutcome(state=_bounds_cover_AUX_EXACT, certified_bound=0, incumbent=0)
    model, expression = _bounds_cover_build_pair_cover_model(support, domains)
    raw, has_solution, incumbent, bound = _bounds_cover_solve(model, expression, settings)
    return _bounds_cover_outcome_from_response(raw, has_solution, incumbent, bound, what='pair-cover')


from mrdc.errors import StructuralValidationError as _bounds_interaction_StructuralValidationError
from mrdc.model_instance import Circuit as _bounds_interaction_Circuit
INCLUDED_LOGICAL_INTERACTION_LABELS = ('cz', 'swap')


def _bounds_interaction_sve(rule_id, detail, *, type_name='LogicalInteractions'):
    return _bounds_interaction_StructuralValidationError(type_name=type_name, rule_id=rule_id, detail=detail)


@dataclass(frozen=True)
class LogicalInteractions:
    """Declared logical width and ascending canonical unordered pairs with aligned positive integer weights."""
    n_logical_qubits: int
    interactions: tuple

    def __post_init__(self) -> None:
        if isinstance(self.n_logical_qubits, bool) or not isinstance(self.n_logical_qubits, int):
            raise _bounds_interaction_sve('M8C-BIND-TYPE', f'n_logical_qubits must be a plain int, not {type(self.n_logical_qubits).__name__}')
        if self.n_logical_qubits < 0:
            raise _bounds_interaction_sve('M8C-BIND-LOGICAL-DOMAIN', f'n_logical_qubits is {self.n_logical_qubits}; a declared domain is never negative')
        previous = None
        for entry in self.interactions:
            if not (isinstance(entry, tuple) and len(entry) == 2):
                raise _bounds_interaction_sve('M8C-INTERNAL-INTERACTION-SHAPE', f'each entry is a ((i, j), w) pair, got {entry!r}')
            pair, weight = entry
            if not (isinstance(pair, tuple) and len(pair) == 2):
                raise _bounds_interaction_sve('M8C-INTERNAL-INTERACTION-SHAPE', f'each interaction key is an ordered pair, got {pair!r}')
            first, second = pair
            for value in (first, second):
                if isinstance(value, bool) or not isinstance(value, int):
                    raise _bounds_interaction_sve('M8C-INTERNAL-INTERACTION-SHAPE', f'a logical operand is a plain int, not {type(value).__name__}')
            if not first < second:
                raise _bounds_interaction_sve('M8C-INTERNAL-PAIR-ORDER', f'interaction pair {pair!r} is not canonically ordered; E_L holds unordered pairs in (min, max) form, so a reversed or self-paired entry cannot be one of them')
            if second >= self.n_logical_qubits:
                raise _bounds_interaction_sve('M8C-INTERNAL-OPERAND-DOMAIN', f'interaction pair {pair!r} leaves the declared logical domain 0..{self.n_logical_qubits - 1}')
            if previous is not None and (not previous < pair):
                raise _bounds_interaction_sve('M8C-INTERNAL-PAIR-SEQUENCE', f'interaction pairs are not strictly ascending at {pair!r}; E_L holds DISTINCT pairs in canonical order')
            previous = pair
            if isinstance(weight, bool) or not isinstance(weight, int):
                raise _bounds_interaction_sve('M8C-INTERNAL-INTERACTION-SHAPE', f'a multiplicity is a plain int, not {type(weight).__name__}')
            if weight < 1:
                raise _bounds_interaction_sve('M8C-INTERNAL-NONPOSITIVE-WEIGHT', f'pair {pair!r} carries multiplicity {weight}; a pair is in E_L exactly because at least one included operation generated it, so every weight is positive and a zero weight is an absent pair rather than a present one')

    def edges(self) -> tuple:
        """``E_L``: the distinct unordered pairs, ascending."""
        return tuple((pair for pair, _ in self.interactions))

    def total_weight(self) -> int:
        """``W = Σ w_ij``. Zero exactly when ``E_L`` is empty."""
        return sum((weight for _, weight in self.interactions))

    def is_empty(self) -> bool:
        """``True`` iff the circuit generated no included interaction."""
        return not self.interactions


def _bounds_interaction_require_circuit(circuit):
    """Only the frozen M1 ``Circuit@1`` is accepted.

    This is the pre-routing boundary made structural: the routed
    ``Stage2DAG``, the ``ReplayContext`` and every Stage-2 value are
    refused by type, so routed data cannot enter even by mistake.
    """
    if not isinstance(circuit, _bounds_interaction_Circuit):
        raise _bounds_interaction_sve('M8C-BIND-TYPE', f'circuit must be the frozen M1 Circuit@1 value carried by NormalisedLogical.circuit, not {type(circuit).__name__}; Family B reads the PRE-ROUTING logical circuit and never a routed or Stage-2 value', type_name='Circuit')
    return circuit


def _bounds_interaction_require_frozen_policy(policy):
    """Require the denoted CZ/SWAP label set exactly; policy order and duplicates carry no scientific meaning."""
    try:
        labels = tuple(policy)
    except TypeError:
        raise _bounds_interaction_sve('M8C-BIND-TYPE', f'policy must be an iterable of logical op labels, not {type(policy).__name__}', type_name='policy') from None
    for label in labels:
        if not isinstance(label, str):
            raise _bounds_interaction_sve('M8C-BIND-TYPE', f'each policy entry is an op label string, not {type(label).__name__}', type_name='policy')
    if set(labels) != set(INCLUDED_LOGICAL_INTERACTION_LABELS):
        raise _bounds_interaction_sve('M8C-BIND-POLICY', f'the supplied inclusion policy {labels!r} is not the frozen U10 policy {INCLUDED_LOGICAL_INTERACTION_LABELS!r}. U10 is CLOSED BY AUTHOR DECISION (Policy A), so the inclusion set is not a caller choice: a different set would compute a different scientific quantity under the same name', type_name='policy')
    return INCLUDED_LOGICAL_INTERACTION_LABELS


def logical_interactions(circuit, policy) -> LogicalInteractions:
    """Count one occurrence per included author gate, canonicalising pairs; empty inputs manufacture no edges."""
    _bounds_interaction_require_circuit(circuit)
    included = _bounds_interaction_require_frozen_policy(policy)
    counts = {}
    for position, gate in enumerate(circuit.gates):
        if gate.op_label not in included:
            continue
        operands = gate.operands
        if len(operands) != 2:
            raise _bounds_interaction_sve('M8C-INTERNAL-INCLUDED-ARITY', f'gate {position} carries the included label {gate.op_label!r} with {len(operands)} operands; every member of the frozen U10 policy is a two-operand logical operation, so this is upstream drift or an M8c defect and never a scientific outcome')
        first, second = (operand.value for operand in operands)
        if first == second:
            raise _bounds_interaction_sve('M8C-INTERNAL-SELF-INTERACTION', f'gate {position} names logical qubit {first} twice; an interaction joins two distinct logical qubits')
        pair = (first, second) if first < second else (second, first)
        counts[pair] = counts.get(pair, 0) + 1
    interactions = tuple(((pair, counts[pair]) for pair in sorted(counts)))
    return LogicalInteractions(n_logical_qubits=circuit.n_logical_qubits, interactions=interactions)


import math
_bounds_movefloor_CoverOutcome = CoverOutcome
from mrdc.bounds_data import (
    AUX_BOUNDED as _bounds_movefloor_AUX_BOUNDED,
    AUX_EXACT as _bounds_movefloor_AUX_EXACT,
    AUX_UNAVAILABLE as _bounds_movefloor_AUX_UNAVAILABLE,
)
from mrdc.errors import StructuralValidationError as _bounds_movefloor_StructuralValidationError
BRANCH_EMPTY_SUPPORT = 'empty_support'
BRANCH_CERTIFIED_PAIR_COVER = 'certified_pair_cover'
BRANCH_CERTIFIED_L_COV = 'certified_l_cov'
BRANCH_VERTEX_COVER_FALLBACK = 'vertex_cover_fallback'
MOVE_FLOOR_BRANCHES = (BRANCH_EMPTY_SUPPORT, BRANCH_CERTIFIED_PAIR_COVER, BRANCH_CERTIFIED_L_COV, BRANCH_VERTEX_COVER_FALLBACK)


def _bounds_movefloor_sve(rule_id, detail, *, type_name='MoveFloor'):
    return _bounds_movefloor_StructuralValidationError(type_name=type_name, rule_id=rule_id, detail=detail)


@dataclass(frozen=True)
class MoveFloor:
    """Even MOVE-valued floor with branch provenance.

    Keep certified exact pair-cover optimum separate from its usable lower bound;
    the certified exact vertex-cover fallback is always present.
    """
    branch: str
    m_lb: int
    m_lb_vc: int
    m_lb_cov: int | None
    m_lb_l_cov: int | None

    def __post_init__(self) -> None:
        if self.branch not in MOVE_FLOOR_BRANCHES:
            raise _bounds_movefloor_sve('M8C-BIND-BRANCH', f'{self.branch!r} is not an M8c MOVE-floor branch; the closed enumeration is {MOVE_FLOOR_BRANCHES}')
        for name in ('m_lb', 'm_lb_vc'):
            _bounds_movefloor_require_move_value(getattr(self, name), name)
        for name in ('m_lb_cov', 'm_lb_l_cov'):
            value = getattr(self, name)
            if value is not None:
                _bounds_movefloor_require_move_value(value, name)
        if self.branch == BRANCH_CERTIFIED_PAIR_COVER:
            if self.m_lb_cov is None or self.m_lb_l_cov is not None:
                raise _bounds_movefloor_sve('M8C-INTERNAL-BRANCH-SHAPE', 'the certified-pair-cover branch carries m_lb_cov and no m_lb_l_cov')
        elif self.branch == BRANCH_CERTIFIED_L_COV:
            if self.m_lb_l_cov is None or self.m_lb_cov is not None:
                raise _bounds_movefloor_sve('M8C-INTERNAL-BRANCH-SHAPE', 'the certified-L_cov branch carries m_lb_l_cov and no m_lb_cov: a bounded pair cover has no certified optimum to double')
        elif self.m_lb_cov is not None or self.m_lb_l_cov is not None:
            raise _bounds_movefloor_sve('M8C-INTERNAL-BRANCH-SHAPE', f'the {self.branch!r} branch draws on no pair-cover contribution, so both pair-cover slots are empty')


def _bounds_movefloor_require_move_value(value, what):
    """Require a nonnegative even plain int; every MOVE floor is twice an integer."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise _bounds_movefloor_sve('M8C-BIND-TYPE', f'{what} must be a plain int, not {type(value).__name__}')
    if value < 0:
        raise _bounds_movefloor_sve('M8C-BIND-MOVE-VALUE', f'{what} is {value}; a MOVE floor is never negative')
    if value % 2 != 0:
        raise _bounds_movefloor_sve('M8C-INTERNAL-ODD-FLOOR', f'{what} is {value}, which is odd; every M8c MOVE floor is 2 * an integer cover number, so an odd value means the single tau-to-MOVE conversion site was bypassed')
    return value


def _bounds_movefloor_to_move_units(tau, what):
    """The single tau-to-MOVE conversion site; double only certified cover quantities."""
    if isinstance(tau, bool) or not isinstance(tau, int):
        raise _bounds_movefloor_sve('M8C-BIND-TYPE', f'{what} must be a plain int in tau-units, not {type(tau).__name__}', type_name='_to_move_units')
    if tau < 0:
        raise _bounds_movefloor_sve('M8C-BIND-COVER-VALUE', f'{what} is {tau}; a cover number is never negative', type_name='_to_move_units')
    return 2 * tau


def _bounds_movefloor_certified_tau(outcome, what):
    """Read the certified cover slot only; feasible incumbents are upper bounds."""
    value = outcome.certified_bound
    if value is None:
        raise _bounds_movefloor_sve('M8C-INTERNAL-UNAVAILABLE-ARITHMETIC', f"{what} carries no certified value: 'unavailable' is a state and is never a number, so no arithmetic is performed on it", type_name='_certified_tau')
    return value


def _bounds_movefloor_l_cov_ceiling(cov_outcome):
    """Apply exact integral L_cov ceiling before doubling; no floating conversion."""
    l_cov = _bounds_movefloor_certified_tau(cov_outcome, 'the pair-cover certified bound')
    if isinstance(l_cov, bool) or not isinstance(l_cov, int):
        raise _bounds_movefloor_sve('M8C-BIND-TYPE', f'L_cov must be a plain int in tau-units (U2), not {type(l_cov).__name__}', type_name='_l_cov_ceiling')
    return math.ceil(l_cov)


def _bounds_movefloor_require_outcome(value, what):
    """Require a CoverOutcome carrying separate incumbent and certified-bound evidence."""
    if not isinstance(value, _bounds_movefloor_CoverOutcome):
        raise _bounds_movefloor_sve('M8C-BIND-TYPE', f'{what} must be the CoverOutcome the M8c cover auxiliaries produce, not {type(value).__name__}; move_floor admits no external cover value, so a heuristic cover has no route in')
    return value


def _bounds_movefloor_require_exact_vertex_cover(vc_outcome):
    """Require the exact certified vertex cover needed for the always-available fallback."""
    if vc_outcome.state != _bounds_movefloor_AUX_EXACT:
        raise _bounds_movefloor_sve('M8C-BIND-VC-NOT-EXACT', f"the vertex-cover outcome is {vc_outcome.state!r}; the MOVE floor's fallback branch requires a certified exact tau_VC, and vertex_cover_number never produces anything weaker")
    return vc_outcome


def move_floor(vc_outcome, cov_outcome) -> MoveFloor:
    """Compose the total four-branch floor from certified slots; impossible combinations raise."""
    _bounds_movefloor_require_outcome(vc_outcome, 'vc_outcome')
    _bounds_movefloor_require_outcome(cov_outcome, 'cov_outcome')
    _bounds_movefloor_require_exact_vertex_cover(vc_outcome)
    tau_vc = _bounds_movefloor_certified_tau(vc_outcome, 'the vertex-cover certified bound')
    m_lb_vc = _bounds_movefloor_to_move_units(tau_vc, 'tau_VC')
    if tau_vc == 0:
        if cov_outcome.state != _bounds_movefloor_AUX_UNAVAILABLE:
            tau_cov = _bounds_movefloor_certified_tau(cov_outcome, 'the pair-cover certified bound')
            if tau_cov != 0:
                raise _bounds_movefloor_sve('M8C-INTERNAL-EMPTY-SUPPORT-MISMATCH', f'tau_VC is 0 -- the interaction support is empty -- but the pair cover certifies {tau_cov}; with no edge to cover both cover numbers are 0, so this pair of outcomes cannot describe one instance')
        return _bounds_movefloor_finish(branch=BRANCH_EMPTY_SUPPORT, m_lb=0, m_lb_vc=m_lb_vc, m_lb_cov=None, m_lb_l_cov=None)
    if cov_outcome.state == _bounds_movefloor_AUX_EXACT:
        tau_cov = _bounds_movefloor_certified_tau(cov_outcome, 'the pair-cover certified bound')
        m_lb_cov = _bounds_movefloor_to_move_units(tau_cov, 'tau_cov')
        return _bounds_movefloor_finish(branch=BRANCH_CERTIFIED_PAIR_COVER, m_lb=m_lb_cov, m_lb_vc=m_lb_vc, m_lb_cov=m_lb_cov, m_lb_l_cov=None)
    if cov_outcome.state == _bounds_movefloor_AUX_BOUNDED:
        m_lb_l_cov = _bounds_movefloor_to_move_units(_bounds_movefloor_l_cov_ceiling(cov_outcome), 'L_cov')
        return _bounds_movefloor_finish(branch=BRANCH_CERTIFIED_L_COV, m_lb=max(m_lb_vc, m_lb_l_cov), m_lb_vc=m_lb_vc, m_lb_cov=None, m_lb_l_cov=m_lb_l_cov)
    if cov_outcome.state == _bounds_movefloor_AUX_UNAVAILABLE:
        return _bounds_movefloor_finish(branch=BRANCH_VERTEX_COVER_FALLBACK, m_lb=m_lb_vc, m_lb_vc=m_lb_vc, m_lb_cov=None, m_lb_l_cov=None)
    raise _bounds_movefloor_sve('M8C-INTERNAL-BRANCH-TOTALITY', f'the pair-cover outcome state {cov_outcome.state!r} reaches no MOVE-floor branch; selection is total over the frozen Family-A states and this is an M8c defect, never a result')


def _bounds_movefloor_finish(*, branch, m_lb, m_lb_vc, m_lb_cov, m_lb_l_cov):
    """Build the even-valued envelope and require the floor to dominate its vertex-cover fallback."""
    floor = MoveFloor(branch=branch, m_lb=m_lb, m_lb_vc=m_lb_vc, m_lb_cov=m_lb_cov, m_lb_l_cov=m_lb_l_cov)
    if floor.m_lb < floor.m_lb_vc:
        raise _bounds_movefloor_sve('M8C-INTERNAL-FLOOR-BELOW-FALLBACK', f'the composed floor {floor.m_lb} is below the vertex-cover fallback {floor.m_lb_vc}; every branch is at least as strong as the fallback, so this is an M8c defect')
    return floor
