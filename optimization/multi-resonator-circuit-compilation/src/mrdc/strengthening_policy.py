from __future__ import annotations
from mrdc.errors import StructuralValidationError as _strengthening_vocabulary_StructuralValidationError
HORIZON_SAFE = 't_safe'
HORIZON_ALPHA = 't_alpha'
HORIZON_MOVE = 't_move'
HORIZON_PURE_DEPTH = 't_pure_depth'
HORIZON_MED = 't_med'
HORIZON_SOURCES = (HORIZON_SAFE, HORIZON_ALPHA, HORIZON_MOVE, HORIZON_PURE_DEPTH, HORIZON_MED)


def _strengthening_vocabulary__sve(type_name, rule_id, detail):
    """Construct the frozen M1 structural error with KEYWORD arguments.

    ``StructuralValidationError`` is a ``kw_only`` frozen dataclass, so a
    positional construction raises ``TypeError`` rather than producing a
    structured refusal. Every raise in this package goes through here.
    """
    return _strengthening_vocabulary_StructuralValidationError(type_name=type_name, rule_id=rule_id, detail=detail)


def require_horizon_source(value, *, type_name):
    """Require a closed source without aliases; safe no-op is HORIZON_SAFE, never absence."""
    if not isinstance(value, str):
        raise _strengthening_vocabulary__sve(type_name, 'M8AP-BIND-SOURCE', f"a horizon source must be one of the five frozen M8a+ source strings, not {type(value).__name__}; 'no tightening applied' is HORIZON_SAFE and is never an absence")
    if value not in HORIZON_SOURCES:
        raise _strengthening_vocabulary__sve(type_name, 'M8AP-BIND-SOURCE', f"{value!r} is not an M8a+ horizon source; the closed domain is {HORIZON_SOURCES}. M8a's optimisation statuses and M8c's auxiliary-result states are not members: they describe what was certified, not which rule produced a horizon")
    return value


from bisect import insort
from dataclasses import dataclass
from mrdc.canonical import (
    VSTATE_INCUMBENT_DIAG as _strengthening_seed_VSTATE_INCUMBENT_DIAG,
    VSTATE_NA as _strengthening_seed_VSTATE_NA,
    VSTATE_NO_INCUMBENT as _strengthening_seed_VSTATE_NO_INCUMBENT,
    VSTATE_UNAVAIL as _strengthening_seed_VSTATE_UNAVAIL,
    VSTATE_VAL as _strengthening_seed_VSTATE_VAL,
    VSTATE_VARIANTS as _strengthening_seed_VSTATE_VARIANTS,
)
from mrdc.errors import StructuralValidationError as _strengthening_seed_StructuralValidationError
from mrdc.model_instance import (
    PhysicalQubitId as _strengthening_seed_PhysicalQubitId,
    ResonatorId as _strengthening_seed_ResonatorId,
)
from mrdc.model_instance import (
    GateOp as _strengthening_seed_GateOp,
    Layer as _strengthening_seed_Layer,
    Load as _strengthening_seed_Load,
    Schedule as _strengthening_seed_Schedule,
    Unload as _strengthening_seed_Unload,
)
Schedule = _strengthening_seed_Schedule
from mrdc.replay import Restrictions as _strengthening_seed_Restrictions
from mrdc.replay import (
    METRIC_LABEL_INCUMBENT as _strengthening_seed_METRIC_LABEL_INCUMBENT,
    replay as _strengthening_seed_replay,
)
_strengthening_seed__TYPE_NAME = 'SerialSeed'
_strengthening_seed__SEED_METRIC_M = 0
_strengthening_seed__SEED_METRIC_D_ALL = 1
_strengthening_seed__SEED_METRIC_D_MED = 2
VSTATE_PRESENT = (_strengthening_seed_VSTATE_VAL, _strengthening_seed_VSTATE_INCUMBENT_DIAG)
VSTATE_ABSENT = (_strengthening_seed_VSTATE_UNAVAIL, _strengthening_seed_VSTATE_NO_INCUMBENT, _strengthening_seed_VSTATE_NA)


def _strengthening_seed__sve(rule_id, detail):
    """Construct the frozen M1 structural error with KEYWORD arguments.

    ``StructuralValidationError`` is a ``kw_only`` frozen dataclass, so a
    positional construction raises ``TypeError`` rather than producing a
    structured refusal.
    """
    return _strengthening_seed_StructuralValidationError(type_name=_strengthening_seed__TYPE_NAME, rule_id=rule_id, detail=detail)


@dataclass(frozen=True)
class SeedMetrics:
    """Objective-independent replay slots m/D_all/D_med plus witness layer count; no derived objective is stored."""
    m: int
    d_all: int
    d_med: int
    layers: int


@dataclass(frozen=True)
class SerialSeed:
    """The canonical serial witness and its replayed metrics, together.

    Both later consumers are fed from this one value: ``horizon`` reads
    ``metrics`` and ``cuts`` installs ``witness`` as the solver hint. The
    ``witness`` here is the very object that was replayed.
    """
    witness: Schedule
    metrics: SeedMetrics


def _strengthening_seed__canonical_gate_order(precedence):
    """Kahn order with sorted stable gate ids, taking the smallest ready id at each step."""
    gates = precedence.emission_order()
    count = len(gates)
    remaining = [len(precedence.direct_predecessors(gate)) for gate in gates]
    frontier = [index for index in range(count) if remaining[index] == 0]
    order = []
    while frontier:
        index = frontier.pop(0)
        order.append(index)
        for successor in precedence.direct_successors(gates[index]):
            remaining[successor.value] -= 1
            if remaining[successor.value] == 0:
                insort(frontier, successor.value)
    assert len(order) == count
    return (gates, order)


def _strengthening_seed__legal_pairs(precedence, topology, gate):
    """Enumerate upstream-ordered legal endpoint/resolver pairs from gate support, R_g and compatibility."""
    pairs = []
    for endpoint in precedence.support(gate):
        compatible = topology.compat(endpoint)
        for resolver in precedence.resolver_set(gate):
            if resolver in compatible:
                pairs.append((endpoint.value, resolver.value))
    return pairs


def _strengthening_seed__choose_pair(precedence, topology, gate):
    """Choose the lexicographic minimum stable-id legal pair, using no objective or heuristic ranking."""
    pairs = _strengthening_seed__legal_pairs(precedence, topology, gate)
    if not pairs:
        raise _strengthening_seed__sve('M8AP-SEED-NO-LEGAL-PAIR', f'mediated gate {gate.value} admits no legal (endpoint, resolver) pair: no resonator of its frozen resolver set is compatible with either anchor. This is a broken Stage-2 premise, not an infeasibility -- no model was built and no solve was attempted, so nothing here is a statement about whether a schedule exists')
    return min(pairs)


def _strengthening_seed__serial_witness(precedence, topology):
    """1Q takes one layer; mediated load/gate/unload take three consecutive layers with same-anchor return."""
    gates, order = _strengthening_seed__canonical_gate_order(precedence)
    mediated = [False] * len(gates)
    for gate in precedence.mediated_gates():
        mediated[gate.value] = True
    layers = []
    for index in order:
        gate = gates[index]
        if not mediated[index]:
            layers.append(_strengthening_seed_Layer([_strengthening_seed_GateOp(gate)]))
            continue
        endpoint_id, resolver_id = _strengthening_seed__choose_pair(precedence, topology, gate)
        endpoint = _strengthening_seed_PhysicalQubitId(endpoint_id)
        resolver = _strengthening_seed_ResonatorId(resolver_id)
        layers.append(_strengthening_seed_Layer([_strengthening_seed_Load(endpoint, resolver)]))
        layers.append(_strengthening_seed_Layer([_strengthening_seed_GateOp(gate)]))
        layers.append(_strengthening_seed_Layer([_strengthening_seed_Unload(endpoint, resolver)]))
    return _strengthening_seed_Schedule(layers)


def _strengthening_seed__metric_int(metrics, slot, name):
    """The exact integer inside one present M1-D009 metric slot.

    Fail-closed on both halves: a tag outside the inherited variant set is
    never guessed at, and a structurally payloadless tag is never
    dereferenced or replaced by a substitute value.
    """
    metric = metrics[slot]
    tag = metric.tag
    if tag in VSTATE_PRESENT:
        return metric.payload.value
    if tag not in VSTATE_ABSENT:
        raise _strengthening_seed__sve('M8AP-SEED-METRIC-UNAVAILABLE', f'replayed metric slot {slot} ({name}) carries VState tag {tag!r}, which is outside the frozen M1-D012 variant set {_strengthening_seed_VSTATE_VARIANTS}. A generic accessor over an inherited type never guesses whether an unknown state carries a value')
    raise _strengthening_seed__sve('M8AP-SEED-METRIC-UNAVAILABLE', f'replayed metric slot {slot} ({name}) is {tag!r}, so M4 produced no value for it. The seed reports the state rather than substituting 0, None, a default or a heuristic: a horizon derived from a fabricated metric would be unsound in a way no later check could detect')


def build_serial_seed(context):
    """Construct/replay one witness; missing legal pairs, invalid replay or unavailable metrics raise."""
    witness = _strengthening_seed__serial_witness(context.precedence_view, context.topology_view)
    report = _strengthening_seed_replay(context, witness, _strengthening_seed_Restrictions(False, False, None), metric_label=_strengthening_seed_METRIC_LABEL_INCUMBENT)
    if report.verdict.tag != 'valid':
        codes = ', '.join((item.value for item in report.verdict.payload.items))
        raise _strengthening_seed__sve('M8AP-SEED-REPLAY-INVALID', f"the canonical serial witness failed frozen M4 replay validation: {codes}. Replay-validity is the seed's acceptance condition, so this is an M8a+ construction defect -- it is never returned as an invalid seed, never converted into a solver status, and never repaired heuristically")
    metrics = report.metrics
    return SerialSeed(witness=witness, metrics=SeedMetrics(m=_strengthening_seed__metric_int(metrics, _strengthening_seed__SEED_METRIC_M, 'm'), d_all=_strengthening_seed__metric_int(metrics, _strengthening_seed__SEED_METRIC_D_ALL, 'D_all'), d_med=_strengthening_seed__metric_int(metrics, _strengthening_seed__SEED_METRIC_D_MED, 'D_med'), layers=len(witness.layers)))


from fractions import Fraction
from mrdc.errors import StructuralValidationError as _strengthening_horizon_StructuralValidationError
from mrdc.solver_policy import (
    FAMILY_CENTRAL_OBJECTIVE as _strengthening_horizon_FAMILY_CENTRAL_OBJECTIVE,
    FAMILY_MOVE_ENDPOINT as _strengthening_horizon_FAMILY_MOVE_ENDPOINT,
    FAMILY_PURE_DEPTH as _strengthening_horizon_FAMILY_PURE_DEPTH,
)
_strengthening_horizon_HORIZON_ALPHA = HORIZON_ALPHA
_strengthening_horizon_HORIZON_MOVE = HORIZON_MOVE
_strengthening_horizon_HORIZON_PURE_DEPTH = HORIZON_PURE_DEPTH
_strengthening_horizon_HORIZON_SAFE = HORIZON_SAFE
_strengthening_horizon_require_horizon_source = require_horizon_source
_strengthening_horizon__TYPE_NAME = 'TightenedHorizon'
_strengthening_horizon__CENTRAL_ALPHA = Fraction(1)


def _strengthening_horizon__sve(rule_id, detail, *, type_name=_strengthening_horizon__TYPE_NAME):
    """Build a keyword-only structured error, attributing refusal to the named surface."""
    return _strengthening_horizon_StructuralValidationError(type_name=type_name, rule_id=rule_id, detail=detail)


def _strengthening_horizon__require_alpha(alpha_hat, *, type_name):
    """``alpha_hat`` is a genuine ``Fraction`` in ``[0, 1]``.

    A ``float`` is refused rather than converted: an inexact layer-duration
    parameter would put a binary rounding error inside an exact horizon.
    """
    if not isinstance(alpha_hat, Fraction):
        raise _strengthening_horizon__sve('M8AP-BIND-ALPHA', f'alpha_hat must be an exact fractions.Fraction, not {type(alpha_hat).__name__}; M8a+ horizon arithmetic is exact and converts nothing to float', type_name=type_name)
    if not Fraction(0) <= alpha_hat <= Fraction(1):
        raise _strengthening_horizon__sve('M8AP-BIND-ALPHA', f'alpha_hat must satisfy 0 <= alpha_hat <= 1, not {alpha_hat}; alpha interpolates between the mediated endpoint D_med at 0 and D_all at 1, and no value outside that closed interval names a layer-duration convention', type_name=type_name)
    return alpha_hat


def _strengthening_horizon__require_positive_lambda(lam_hat, *, type_name):
    """Require an exact positive Fraction; t_alpha divides by lambda and never changes the rule on zero."""
    if not isinstance(lam_hat, Fraction):
        raise _strengthening_horizon__sve('M8AP-BIND-LAMBDA-POSITIVE', f'lam_hat must be an exact fractions.Fraction, not {type(lam_hat).__name__}', type_name=type_name)
    if lam_hat <= Fraction(0):
        raise _strengthening_horizon__sve('M8AP-BIND-LAMBDA-POSITIVE', f"t_alpha divides by lam_hat, so its frozen domain is lam_hat > 0; {lam_hat} is outside it. This is refused rather than divided (a ZeroDivisionError is not a scientific answer) and rather than redirected to T_MOVE: selecting a different horizon rule is tighten's decision, case 2, not a pure formula's", type_name=type_name)
    return lam_hat


def d_alpha(metrics, alpha_hat):
    """Return exact D_med+alpha*(D_all-D_med): alpha=1 gives D_all, alpha=0 gives D_med."""
    _strengthening_horizon__require_alpha(alpha_hat, type_name='d_alpha')
    d_med = Fraction(metrics.d_med)
    d_all = Fraction(metrics.d_all)
    return d_med + alpha_hat * (d_all - d_med)


def u_inc(metrics, lam_hat, alpha_hat):
    """Derive m+lambda*D_alpha from replayed seed metrics; at lambda=0 it is well-defined m."""
    _strengthening_horizon__require_alpha(alpha_hat, type_name='u_inc')
    return Fraction(metrics.m) + lam_hat * d_alpha(metrics, alpha_hat)


def t_alpha(*, metrics, lam_hat, alpha_hat, t_safe, g1, m_lb):
    """Return max(1,min(T_safe,floor((U_inc-m_lb)/lambda+(1-alpha)*g1))) exactly.

    Require positive Fraction lambda and alpha in [0,1]. Use rational numerator//
    denominator for the floor. Alpha=0 supplies the T_med formula only; family
    dispatch does not reach HORIZON_MED. Return an integer, not a provenance label.
    """
    _strengthening_horizon__require_alpha(alpha_hat, type_name='t_alpha')
    _strengthening_horizon__require_positive_lambda(lam_hat, type_name='t_alpha')
    exact = (u_inc(metrics, lam_hat, alpha_hat) - Fraction(m_lb)) / lam_hat + (Fraction(1) - alpha_hat) * Fraction(g1)
    floored = exact.numerator // exact.denominator
    return max(1, min(t_safe, floored))


@dataclass(frozen=True)
class TightenedHorizon:
    """Used horizon, source, T_safe baseline and strictly-tighter flag.

    Never enlarge the domain. No tightening means HORIZON_SAFE and applied=False,
    not absence or zero; a source label is distinct from the horizon number.
    """
    value: int
    source: str
    t_safe: int
    applied: bool


def _strengthening_horizon__resolve(candidate, t_safe, source):
    """Apply the derived bound iff it is STRICTLY below ``t_safe``.

    A candidate equal to ``t_safe`` is not a tightening and is never
    labelled as one. Everything is clamped into ``[1, t_safe]`` first, so
    every returned value satisfies ``1 <= value <= t_safe``.
    """
    clamped = max(1, min(t_safe, candidate))
    if clamped < t_safe:
        return TightenedHorizon(value=clamped, source=_strengthening_horizon_require_horizon_source(source, type_name=_strengthening_horizon__TYPE_NAME), t_safe=t_safe, applied=True)
    return TightenedHorizon(value=t_safe, source=_strengthening_horizon_require_horizon_source(_strengthening_horizon_HORIZON_SAFE, type_name=_strengthening_horizon__TYPE_NAME), t_safe=t_safe, applied=False)


def _strengthening_horizon__t_move(metrics, g1, g2):
    """Return g1+g2+replayed m before safe-horizon clamping; no lambda or division participates."""
    return g1 + g2 + metrics.m


def tighten(*, family, lam_hat, t_safe, g1, g2, m_lb, metrics):
    """Totally dispatch the four lawful family/lambda cases; bind alpha from objective-family semantics."""
    if family == _strengthening_horizon_FAMILY_CENTRAL_OBJECTIVE:
        if isinstance(lam_hat, Fraction) and lam_hat > Fraction(0):
            return _strengthening_horizon__resolve(t_alpha(metrics=metrics, lam_hat=lam_hat, alpha_hat=_strengthening_horizon__CENTRAL_ALPHA, t_safe=t_safe, g1=g1, m_lb=m_lb), t_safe, _strengthening_horizon_HORIZON_ALPHA)
        if isinstance(lam_hat, Fraction) and lam_hat == Fraction(0):
            return _strengthening_horizon__resolve(_strengthening_horizon__t_move(metrics, g1, g2), t_safe, _strengthening_horizon_HORIZON_MOVE)
        raise _strengthening_horizon__sve('M8AP-INTERNAL-DISPATCH-UNHANDLED', f'lam_hat {lam_hat!r} is outside the lawful M8a domain (an exact Fraction with lam_hat >= 0), which a constructed OptimisationRequest cannot produce. This is an M8a+ internal defect and is refused rather than routed to a horizon rule: silently treating it as the zero-lambda case would accept an unlawful input as a scientific answer')
    if family == _strengthening_horizon_FAMILY_MOVE_ENDPOINT:
        return _strengthening_horizon__resolve(_strengthening_horizon__t_move(metrics, g1, g2), t_safe, _strengthening_horizon_HORIZON_MOVE)
    if family == _strengthening_horizon_FAMILY_PURE_DEPTH:
        return _strengthening_horizon__resolve(metrics.d_all, t_safe, _strengthening_horizon_HORIZON_PURE_DEPTH)
    raise _strengthening_horizon__sve('M8AP-INTERNAL-DISPATCH-UNHANDLED', f'objective family {family!r} is none of the three frozen M8a families {(_strengthening_horizon_FAMILY_MOVE_ENDPOINT, _strengthening_horizon_FAMILY_CENTRAL_OBJECTIVE, _strengthening_horizon_FAMILY_PURE_DEPTH)}. An unrecognised family is impossible on a constructed OptimisationRequest, so this is an M8a+ internal defect and raises rather than returning a horizon')
