from dataclasses import dataclass
from fractions import Fraction
from mrdc.errors import StructuralValidationError as _production_pipeline_StructuralValidationError
from mrdc.plan import (
    FallbackValidation as _production_pipeline_FallbackValidation,
    validated_fallback as _production_pipeline_validated_fallback,
)
FallbackValidation = _production_pipeline_FallbackValidation
from mrdc.restriction_spec import (
    BaselineBranch as _production_pipeline_BaselineBranch,
    baseline_branch as _production_pipeline_baseline_branch,
)
BaselineBranch = _production_pipeline_BaselineBranch
_production_pipeline_TYPE_NAME = 'MechanismChain'


def _production_pipeline_sve(rule_id, detail, type_name=_production_pipeline_TYPE_NAME):
    return _production_pipeline_StructuralValidationError(type_name=type_name, rule_id=rule_id, detail=detail)


@dataclass(frozen=True)
class BaselineAttempt:
    """One baseline generation, its M4 verdict, and the M8b branch decision.

    Both fields are **relayed by object identity**: `validation` is exactly
    what `validated_fallback` returned and `branch` exactly what
    `baseline_branch` returned. This type restates neither and adds no verdict
    of its own -- validity is `ReplayReport` and nothing else.
    """
    validation: FallbackValidation
    branch: BaselineBranch

    def __post_init__(self) -> None:
        if type(self.validation) is not _production_pipeline_FallbackValidation:
            raise _production_pipeline_sve('M9-PIPE-BASELINE-TYPE', f'validation must be the M5b FallbackValidation, not {type(self.validation).__name__}', type_name='BaselineAttempt')
        if type(self.branch) is not _production_pipeline_BaselineBranch:
            raise _production_pipeline_sve('M9-PIPE-BRANCH-TYPE', f'branch must be the M8b BaselineBranch, not {type(self.branch).__name__}', type_name='BaselineAttempt')

    @property
    def formed(self) -> bool:
        """Whether `baseline -> A0 -> A1` is formed for this instance."""
        return self.branch.formed

    @property
    def generator_failure(self):
        """The thesis:1339 literal, or `None`.

        Relayed from M5b, which is its sole producer. A value here is an
        **implementation defect**, not baseline attrition, and thesis:1338
        keeps the two apart.
        """
        return self.validation.generator_failure

    @property
    def schedule(self):
        """`sigma_canon` -- the canonically layerised baseline, or `None`.

        `None` when M5a failed closed and emitted no schedule (its `G7`
        invariant). It is never a partial or repaired schedule.
        """
        return self.validation.layerisation.schedule


def baseline_attempt(context, *, h_base) -> BaselineAttempt:
    """Run validated_fallback, then baseline_branch over its own replay report.
    
    h_base stays explicit and keyword-only. The branch owner's decision order is
    verdict first, serving availability second; neither is restated or relabelled.
    """
    validation = _production_pipeline_validated_fallback(context, h_base=h_base)
    return BaselineAttempt(validation=validation, branch=_production_pipeline_baseline_branch(context, validation.replay))


from mrdc.canonical import rational_triple as _production_campaign_renderers_rational_triple
from mrdc.production_contracts import (
    LocalRecord as _production_campaign_renderers_LocalRecord,
    integer as _production_campaign_renderers_integer,
    label as _production_campaign_renderers_label,
    require as _production_campaign_renderers_require,
)


@dataclass(frozen=True)
class LambdaReference(_production_campaign_renderers_LocalRecord):
    instance_id: str
    logical_width: int
    tau_med: Fraction
    t_eff: Fraction
    f_mm: Fraction
    device_policy: str
    authority_ref: str
    value: Fraction
    error: str

    def __post_init__(self):
        _production_campaign_renderers_require(_production_campaign_renderers_label(self.instance_id) and _production_campaign_renderers_label(self.device_policy) and _production_campaign_renderers_label(self.authority_ref) and _production_campaign_renderers_integer(self.logical_width, 0), 'lambda input authority')
        _production_campaign_renderers_require(all((type(v) is Fraction for v in (self.tau_med, self.t_eff, self.f_mm, self.value))) and self.tau_med > 0 and (self.t_eff > 0) and (0 < self.f_mm < 1) and _production_campaign_renderers_label(self.error), 'lambda exact constants')
        expected = _production_campaign_renderers_lambda_result(self.logical_width, self.tau_med, self.t_eff, self.f_mm)
        _production_campaign_renderers_require((self.value, self.error) == (expected.value, expected.error_string), 'lambda rational/error mismatch')

    def manifest_value(self):
        return _production_campaign_renderers_rational_triple(_production_campaign_renderers_lambda_result(self.logical_width, self.tau_med, self.t_eff, self.f_mm))


def _production_campaign_renderers_lambda_result(width, tau_med, t_eff, f_mm):
    from mrdc.canonical import RConst, RDiv, RLn, RMul, rationalise
    formula = RDiv(RMul(RConst(Fraction(2 * width)), RConst(tau_med)), RMul(RConst(t_eff), RMul(RConst(Fraction(-1)), RLn(RConst(f_mm)))))
    return rationalise(formula, 'R3-lambda-ref-eq-lambda-general-v1')


def render_lambda_reference(*, instance_id, logical_width, tau_med, t_eff, f_mm, device_policy, authority_ref):
    _production_campaign_renderers_require(_production_campaign_renderers_integer(logical_width, 0) and all((type(v) is Fraction for v in (tau_med, t_eff, f_mm))) and (tau_med > 0) and (t_eff > 0) and (0 < f_mm < 1), 'exact approved lambda inputs required')
    result = _production_campaign_renderers_lambda_result(logical_width, tau_med, t_eff, f_mm)
    return LambdaReference(instance_id, logical_width, tau_med, t_eff, f_mm, device_policy, authority_ref, result.value, result.error_string)
