from __future__ import annotations
from mrdc.errors import StructuralValidationError as _restrictions_vocabulary_StructuralValidationError
LEVEL_A1 = 'A1'
LEVEL_A2 = 'A2'
LEVEL_A3 = 'A3'
ABLATION_LEVELS = (LEVEL_A1, LEVEL_A2, LEVEL_A3)
REASON_BASELINE_INVALID = 'baseline-invalid'
REASON_SERVING_UNAVAILABLE = 'serving-unavailable'
BRANCH_REASONS = (REASON_BASELINE_INVALID, REASON_SERVING_UNAVAILABLE)


def _restrictions_vocabulary_sve(type_name, rule_id, detail):
    """Construct the frozen M1 structural error with KEYWORD arguments.

    ``StructuralValidationError`` is a ``kw_only`` frozen dataclass, so a
    positional construction raises ``TypeError`` rather than producing a
    structured refusal. Every raise in this module goes through here.
    """
    return _restrictions_vocabulary_StructuralValidationError(type_name=type_name, rule_id=rule_id, detail=detail)


def require_ablation_level(value, *, type_name):
    """Require a closed A1/A2/A3 member without normalisation; A0/absence are not levels."""
    if not isinstance(value, str):
        raise _restrictions_vocabulary_sve(type_name, 'M8B-BIND-TYPE', f'an ablation level must be one of the three frozen M8b level strings, not {type(value).__name__}; an absent level is not a level')
    if value not in ABLATION_LEVELS:
        raise _restrictions_vocabulary_sve(type_name, 'M8B-BIND-LEVEL', f"{value!r} is not an M8b ablation level; the closed domain is {ABLATION_LEVELS}. 'A0' is not a member -- it names M6's deterministic repaired point in F_ser, not a feasible-set restriction -- and no spelling variant is accepted as an alias")
    return value


def require_branch_reason(value, *, type_name):
    """Require one closed exclusion reason; absence and implementation defects are not members."""
    if not isinstance(value, str):
        raise _restrictions_vocabulary_sve(type_name, 'M8B-BIND-TYPE', f'a branch reason must be one of the two frozen M8b reason strings, not {type(value).__name__}; a formed branch carries no reason at all rather than an empty one')
    if value not in BRANCH_REASONS:
        raise _restrictions_vocabulary_sve(type_name, 'M8B-BIND-REASON', f'{value!r} is not an M8b branch reason; the closed domain is {BRANCH_REASONS}. A generator validation failure is an implementation defect that blocks RQ2 aggregation, never a qualification reason, and no spelling variant is accepted as an alias')
    return value


from dataclasses import dataclass
from mrdc.canonical import (
    VSTATE_VAL as _restrictions_spec_VSTATE_VAL,
    VSTATE_VARIANTS as _restrictions_spec_VSTATE_VARIANTS,
)
from mrdc.errors import StructuralValidationError as _restrictions_spec_StructuralValidationError
from mrdc.model_instance import (
    ResonatorId as _restrictions_spec_ResonatorId,
    RoutedGateId as _restrictions_spec_RoutedGateId,
)
ResonatorId = _restrictions_spec_ResonatorId
RoutedGateId = _restrictions_spec_RoutedGateId
from mrdc.model_instance import ReplayReport as _restrictions_spec_ReplayReport
from mrdc.replay import (
    ReplayContext as _restrictions_spec_ReplayContext,
    Restrictions as _restrictions_spec_Restrictions,
)
Restrictions = _restrictions_spec_Restrictions
_restrictions_spec_LEVEL_A1 = LEVEL_A1
_restrictions_spec_LEVEL_A2 = LEVEL_A2
_restrictions_spec_LEVEL_A3 = LEVEL_A3
_restrictions_spec_REASON_BASELINE_INVALID = REASON_BASELINE_INVALID
_restrictions_spec_REASON_SERVING_UNAVAILABLE = REASON_SERVING_UNAVAILABLE
_restrictions_spec_require_ablation_level = require_ablation_level
_restrictions_spec_require_branch_reason = require_branch_reason


def _restrictions_spec_sve(type_name, rule_id, detail):
    """The frozen M1 structural error, constructed with KEYWORD arguments."""
    return _restrictions_spec_StructuralValidationError(type_name=type_name, rule_id=rule_id, detail=detail)


@dataclass(frozen=True)
class RestrictionSpec:
    """Level and its validated M4 restriction object by identity; posting and replay share that object."""
    level: str
    restrictions: Restrictions

    def __post_init__(self) -> None:
        _restrictions_spec_require_ablation_level(self.level, type_name='RestrictionSpec')
        if not isinstance(self.restrictions, _restrictions_spec_Restrictions):
            raise _restrictions_spec_sve('RestrictionSpec', 'M8B-BIND-TYPE', f'restrictions must be the frozen M4 Restrictions object itself, not {type(self.restrictions).__name__}')


@dataclass(frozen=True)
class BaselineBranch:
    """Formed iff a prescription is present and reason absent; unformed is the converse.

    Require exact bool and one lawful reason for unformed branches. No third
    combination, missing reason or truthy substitute is accepted.
    """
    formed: bool
    prescription: tuple[tuple[RoutedGateId, ResonatorId], ...] | None
    reason: str | None

    def __post_init__(self) -> None:
        if type(self.formed) is not bool:
            raise _restrictions_spec_sve('BaselineBranch', 'M8B-BIND-TYPE', f'formed must be an exact bool, not {type(self.formed).__name__}')
        if self.formed:
            if self.prescription is None:
                raise _restrictions_spec_sve('BaselineBranch', 'M8B-BIND-TYPE', 'a formed branch carries the derived prescription; A1 is never formed from an absent rho_base')
            _restrictions_spec_require_prescription_shape(self.prescription, 'BaselineBranch')
            if self.reason is not None:
                raise _restrictions_spec_sve('BaselineBranch', 'M8B-BIND-TYPE', 'a formed branch carries no reason; a reason records why a branch was NOT formed')
        else:
            if self.prescription is not None:
                raise _restrictions_spec_sve('BaselineBranch', 'M8B-BIND-TYPE', 'an unformed branch carries no prescription; there is nothing to prescribe when rho_base is unobtainable')
            if self.reason is None:
                raise _restrictions_spec_sve('BaselineBranch', 'M8B-BIND-TYPE', 'an unformed branch records exactly one lawful reason; an unexplained absence is not a lawful outcome')
            _restrictions_spec_require_branch_reason(self.reason, type_name='BaselineBranch')


def _restrictions_spec_require_prescription_shape(prescription, type_name):
    """Require an immutable tuple of typed gate/resonator pairs; independent binding owns semantic validation."""
    if not isinstance(prescription, tuple):
        raise _restrictions_spec_sve(type_name, 'M8B-BIND-TYPE', f'a prescription is a tuple of (RoutedGateId, ResonatorId) pairs, not {type(prescription).__name__}')
    for entry in prescription:
        if not (isinstance(entry, tuple) and len(entry) == 2):
            raise _restrictions_spec_sve(type_name, 'M8B-BIND-TYPE', 'each prescription entry is a (RoutedGateId, ResonatorId) pair')
        gate, resonator = entry
        if not isinstance(gate, _restrictions_spec_RoutedGateId) or not isinstance(resonator, _restrictions_spec_ResonatorId):
            raise _restrictions_spec_sve(type_name, 'M8B-BIND-TYPE', f'prescription pairs are typed (RoutedGateId, ResonatorId) values, not ({type(gate).__name__}, {type(resonator).__name__})')


def _restrictions_spec_serving_is_available(report):
    """Read the reported VState presence tag; refuse unknown tags without reconstructing replay tiers."""
    tag = report.serving.tag
    if tag not in _restrictions_spec_VSTATE_VARIANTS:
        raise _restrictions_spec_sve('resolver_prescription', 'M8B-BIND-TYPE', f'serving carries the unrecognised VState tag {tag!r}; the frozen M1 variants are {_restrictions_spec_VSTATE_VARIANTS}')
    return tag == _restrictions_spec_VSTATE_VAL


def _restrictions_spec_require_qualified_baseline(context, report, entry_point):
    """Type-guard the pair and require the qualified-baseline premise."""
    if not isinstance(context, _restrictions_spec_ReplayContext):
        raise _restrictions_spec_sve(entry_point, 'M8B-BIND-TYPE', f'context must be a frozen M4 ReplayContext, not {type(context).__name__}')
    if not isinstance(report, _restrictions_spec_ReplayReport):
        raise _restrictions_spec_sve(entry_point, 'M8B-BIND-TYPE', f'report must be a frozen M4 ReplayReport, not {type(report).__name__}')


def resolver_prescription(context, report):
    """Derive a sorted, total, duplicate-free rho_base from qualified serving evidence.

    Requires valid baseline replay and available serving; violations refuse at
    binding. Once qualified, malformed/inadmissible derived evidence is a defect.
    """
    _restrictions_spec_require_qualified_baseline(context, report, 'resolver_prescription')
    if report.verdict.tag != 'valid':
        raise _restrictions_spec_sve('resolver_prescription', 'M8B-BIND-TYPE', 'rho_base is derived only from a replay-VALID baseline; an invalid baseline is the missing-baseline OUTCOME that baseline_branch reports, never an input here')
    if not _restrictions_spec_serving_is_available(report):
        raise _restrictions_spec_sve('resolver_prescription', 'M8B-BIND-TYPE', 'rho_base is derived only when the M4 serving evidence is available; an unavailable one is the missing-baseline OUTCOME that baseline_branch reports, never an input here')
    pairs = []
    for key, value in report.serving.payload.pairs:
        if key.type_code != _restrictions_spec_RoutedGateId.type_code:
            raise _restrictions_spec_sve('resolver_prescription', 'M8B-INTERNAL-PRESCRIPTION-DEFECT', 'a serving key is not a routed-gate id, which the frozen M4 serving shape guarantees')
        resonator = value.items[1]
        if resonator.type_code != _restrictions_spec_ResonatorId.type_code:
            raise _restrictions_spec_sve('resolver_prescription', 'M8B-INTERNAL-PRESCRIPTION-DEFECT', 'serving component 1 is not a resonator id, which the frozen M4 embedded-interval shape guarantees')
        pairs.append((_restrictions_spec_RoutedGateId(key.value), _restrictions_spec_ResonatorId(resonator.value)))
    pairs.sort(key=lambda pair: pair[0].value)
    prescription = tuple(pairs)
    gates = [gate for gate, _ in prescription]
    if len(set(gates)) != len(gates):
        raise _restrictions_spec_sve('resolver_prescription', 'M8B-INTERNAL-PRESCRIPTION-DEFECT', 'a routed gate is served twice; thesis:758 admits exactly one serving interval per mediated gate under the tiers this premise already established')
    mediated = context.precedence_view.mediated_gates()
    prescribed = dict(prescription)
    if set(prescribed) != set(mediated):
        raise _restrictions_spec_sve('resolver_prescription', 'M8B-INTERNAL-PRESCRIPTION-DEFECT', f'the derived rho_base is not total over the routed mediated gates: prescribed {sorted((g.value for g in prescribed))} against G_2 {sorted((g.value for g in mediated))}')
    for gate in mediated:
        resonator = prescribed[gate]
        if resonator not in context.precedence_view.resolver_set(gate):
            raise _restrictions_spec_sve('resolver_prescription', 'M8B-INTERNAL-PRESCRIPTION-DEFECT', f'the baseline resolver r{resonator.value} for gate g{gate.value} is not in its compatible set R_g, which M4-V-CZ-RESOLVER already guarantees on a valid baseline')
    return prescription


def baseline_branch(context, report) -> BaselineBranch:
    """Classify invalid baseline first, then unavailable serving; otherwise form A1 from its rho_base."""
    _restrictions_spec_require_qualified_baseline(context, report, 'baseline_branch')
    if report.verdict.tag != 'valid':
        return BaselineBranch(formed=False, prescription=None, reason=_restrictions_spec_REASON_BASELINE_INVALID)
    if not _restrictions_spec_serving_is_available(report):
        return BaselineBranch(formed=False, prescription=None, reason=_restrictions_spec_REASON_SERVING_UNAVAILABLE)
    return BaselineBranch(formed=True, prescription=resolver_prescription(context, report), reason=None)


_restrictions_spec_LEVEL_TRIPLE = {_restrictions_spec_LEVEL_A1: (True, False, True), _restrictions_spec_LEVEL_A2: (True, False, False), _restrictions_spec_LEVEL_A3: (False, False, False)}


def spec_for(level, *, prescription) -> RestrictionSpec:
    """Map A1 to serial+rho, A2 to serial, and A3 to unrestricted core.

    A1 requires a prescription; A2/A3 forbid one. Refuse mismatches rather than
    fabricate an A1-shaped A2 or discard requested freezing. Independent binding
    owns canonical prescription order and semantic validation.
    """
    _restrictions_spec_require_ablation_level(level, type_name='RestrictionSpec')
    serialised, separated, needs_prescription = _restrictions_spec_LEVEL_TRIPLE[level]
    if needs_prescription and prescription is None:
        raise _restrictions_spec_sve('RestrictionSpec', 'M8B-BIND-TYPE', f"level {level} is F_ser ∩ F_res(rho_base) and requires the baseline prescription; forming it from an absent rho_base would yield A2's triple under A1's name. Ask baseline_branch whether A1 can be formed at all")
    if not needs_prescription and prescription is not None:
        raise _restrictions_spec_sve('RestrictionSpec', 'M8B-BIND-TYPE', f'level {level} carries no resolver prescription; passing one would either freeze resolvers at a level that must not, or discard a value the caller believed was applied')
    return RestrictionSpec(level=level, restrictions=_restrictions_spec_Restrictions(serialised, separated, prescription))
