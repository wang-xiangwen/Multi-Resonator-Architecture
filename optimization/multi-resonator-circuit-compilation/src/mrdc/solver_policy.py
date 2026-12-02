from __future__ import annotations
from dataclasses import dataclass
from mrdc.errors import _sve as _exact_policy__sve


def _exact_policy__require_strict_int(value, what, rule_id):
    """A strict ``int``: ``bool`` is rejected, since ``True == 1``."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise _exact_policy__sve('SolverSettings', rule_id, f'{what} must be a strict int, not {type(value).__name__}')


@dataclass(frozen=True)
class SolverSettings:
    """Explicit worker count, seed and optional positive whole-millisecond cutoff.

    All fields have no defaults. None means unlimited tier B; a finite cutoff is
    tier C and has no determinism promise. Other parameters stay at the version pin.
    """
    workers: int
    seed: int
    time_limit_ms: int | None

    def __post_init__(self) -> None:
        _exact_policy__require_strict_int(self.workers, 'workers', 'M7-BIND-TYPE')
        if self.workers < 1:
            raise _exact_policy__sve('SolverSettings', 'M7-BIND-WORKERS', "workers must be >= 1; the pinned release reads 0 as 'choose a count', which would make the worker count a property of the machine rather than of the frozen policy")
        _exact_policy__require_strict_int(self.seed, 'seed', 'M7-BIND-TYPE')
        if self.seed < 0:
            raise _exact_policy__sve('SolverSettings', 'M7-BIND-SEED', 'seed must be >= 0')
        if self.time_limit_ms is None:
            return
        _exact_policy__require_strict_int(self.time_limit_ms, 'time_limit_ms', 'M7-BIND-TYPE')
        if self.time_limit_ms < 1:
            raise _exact_policy__sve('SolverSettings', 'M7-BIND-TIME-LIMIT', 'time_limit_ms must be None for no cutoff, or a positive whole number of milliseconds; a nonpositive limit is not a policy this component can express truthfully')


_solver_policy_STATUS_INFEASIBLE = 'infeasible'
_solver_policy_STATUS_UNKNOWN = 'unknown'
from mrdc.errors import _sve as _optimisation_vocabulary_sve
_optimisation_vocabulary_STATUS_INFEASIBLE = _solver_policy_STATUS_INFEASIBLE
_optimisation_vocabulary_STATUS_UNKNOWN = _solver_policy_STATUS_UNKNOWN
STATUS_PROVEN_OPTIMAL = 'proven_optimal'
STATUS_INCUMBENT = 'incumbent'
M8_STATUSES = (STATUS_PROVEN_OPTIMAL, STATUS_INCUMBENT, _optimisation_vocabulary_STATUS_INFEASIBLE, _optimisation_vocabulary_STATUS_UNKNOWN)
FAMILY_MOVE_ENDPOINT = 'move_endpoint'
FAMILY_CENTRAL_OBJECTIVE = 'central_objective'
FAMILY_PURE_DEPTH = 'pure_depth'
M8_OBJECTIVE_FAMILIES = (FAMILY_MOVE_ENDPOINT, FAMILY_CENTRAL_OBJECTIVE, FAMILY_PURE_DEPTH)
LABEL_MOVE_COUNT = 'm'
LABEL_DEPTH_ALL = 'D_all'
LABEL_WEIGHTED_ALL = 'C_lambda_all'


def require_optimisation_status(value, *, type_name='OptimisationStatus'):
    """Refuse anything that is not one of the four frozen M8 statuses.

    Fail-closed and deterministic. A bare unrecognised string is refused
    rather than accepted as a new status: the vocabulary is closed, and
    widening it is an owner's act recorded in ``docs/M8_decisions.md``,
    never something a call site can do by passing a novel literal. A
    non-string is refused as a type error, and M7's ``feasible`` is
    refused like any other non-member -- it is a true M7 concept and not
    an M8 optimisation result.

    Returns the value unchanged so the guard can be used inline.
    """
    if not isinstance(value, str):
        raise _optimisation_vocabulary_sve(type_name, 'M8-BIND-TYPE', f'an optimisation status must be one of the four frozen M8 status strings, not {type(value).__name__}')
    if value not in M8_STATUSES:
        raise _optimisation_vocabulary_sve(type_name, 'M8-BIND-STATUS', f"{value!r} is not an M8 optimisation status; the closed domain is {M8_STATUSES}. M7's 'feasible' is deliberately not a member: under an objective it cannot distinguish a proven optimum from a mere incumbent")
    return value


def require_objective_family(value, *, type_name='OptimisationRequest'):
    """Refuse anything that is not one of the three frozen M8a settings.

    Fail-closed and deterministic, on the same terms as the status guard.
    M8a implements exactly the three ``CODING_PLAN.md`` section M8a
    settings; an alpha-parametric, mediated-depth or location-sensitive
    family is **M8e's** and is refused here rather than silently accepted
    as an unknown name.

    Returns the value unchanged so the guard can be used inline.
    """
    if not isinstance(value, str):
        raise _optimisation_vocabulary_sve(type_name, 'M8-BIND-TYPE', f'objective_family must be one of the three frozen M8a objective-family strings, not {type(value).__name__}')
    if value not in M8_OBJECTIVE_FAMILIES:
        raise _optimisation_vocabulary_sve(type_name, 'M8-BIND-FAMILY', f'{value!r} is not an M8a objective family; the closed set is {M8_OBJECTIVE_FAMILIES}. M8a implements exactly the three CODING_PLAN section M8a settings and no other')
    return value


from fractions import Fraction
from mrdc.errors import StructuralValidationError as _optimisation_request_StructuralValidationError
_optimisation_request_SolverSettings = SolverSettings
_analysis_contracts_SolverSettings = _optimisation_request_SolverSettings
SolverSettings = _analysis_contracts_SolverSettings
_optimisation_request_require_objective_family = require_objective_family
_optimisation_request_TYPE_NAME = 'OptimisationRequest'


def _optimisation_request_sve(rule_id, detail):
    return _optimisation_request_StructuralValidationError(type_name=_optimisation_request_TYPE_NAME, rule_id=rule_id, detail=detail)


@dataclass(frozen=True)
class OptimisationRequest:
    """One exact optimisation problem, stated in full at the call site.

    Four fields and no more: ``objective_family``, ``lam_hat``,
    ``horizon``, ``settings``. **None of them carries a dataclass
    default**, so nothing about the scientific setting can be inherited
    from a signature. See the module docstring for the field-by-field
    contract and for why each rule lives where it does.
    """
    objective_family: str
    lam_hat: Fraction
    horizon: int
    settings: SolverSettings

    def __post_init__(self) -> None:
        _optimisation_request_require_objective_family(self.objective_family, type_name=_optimisation_request_TYPE_NAME)
        if not isinstance(self.lam_hat, Fraction):
            raise _optimisation_request_sve('M8-BIND-TYPE', f'lam_hat must be an exact fractions.Fraction, not {type(self.lam_hat).__name__}; M8a accepts only the frozen rational representation and coerces nothing -- a float cannot represent lambda-hat exactly, and the exactness claim is stated relative to the frozen rational value (M8-D005)')
        if self.lam_hat.denominator < 1:
            raise _optimisation_request_sve('M8-BIND-LAMBDA', 'lam_hat must have a positive denominator b_lambda > 0')
        if self.lam_hat.numerator < 0:
            raise _optimisation_request_sve('M8-BIND-LAMBDA', f'lam_hat must be nonnegative (a_lambda >= 0), not {self.lam_hat}; a negative weight would invert the depth term of m + lambda*D_all and state an objective no frozen setting defines')
        if isinstance(self.horizon, bool) or not isinstance(self.horizon, int):
            raise _optimisation_request_sve('M8-BIND-TYPE', f'horizon must be a strict int, not {type(self.horizon).__name__}')
        if self.horizon < 1:
            raise _optimisation_request_sve('M8-BIND-HORIZON', f"horizon must be >= 1, not {self.horizon}; thesis:620 fixes T in N_{{>0}}, so a zero-layer model is not representable even for the empty instance. The horizon is always the caller's and is never derived from T_safe")
        if not isinstance(self.settings, _optimisation_request_SolverSettings):
            raise _optimisation_request_sve('M8-BIND-TYPE', f'settings must be the frozen M7 SolverSettings, not {type(self.settings).__name__}; M8a reuses the frozen parameter policy unchanged and defines no second one')


_agreement_vocabulary_STATUS_INCUMBENT = STATUS_INCUMBENT
_agreement_vocabulary_STATUS_INFEASIBLE = _optimisation_vocabulary_STATUS_INFEASIBLE
_agreement_vocabulary_STATUS_PROVEN_OPTIMAL = STATUS_PROVEN_OPTIMAL
_agreement_vocabulary_STATUS_UNKNOWN = _optimisation_vocabulary_STATUS_UNKNOWN
