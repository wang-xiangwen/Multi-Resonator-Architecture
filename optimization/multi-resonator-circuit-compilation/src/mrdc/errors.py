from __future__ import annotations
from dataclasses import dataclass, fields
from fractions import Fraction
from typing import Union
PayloadValue = Union[str, int, Fraction, None]
RATIONALISATION_STAGE_SELECTION = "selection"
RATIONALISATION_STAGE_DIAGNOSTIC = "diagnostic"


def _check_payload_value(field_name: str, value: object) -> None:
    """Reject payload values whose formatting could be non-deterministic.

    Only ``str``, ``int`` (excluding ``bool``), ``Fraction``, and ``None``
    are admissible; in particular floats and containers are rejected so that
    no message can depend on binary-float formatting or container iteration
    order.
    """
    if value is None or isinstance(value, (str, Fraction)):
        return
    if isinstance(value, bool):
        raise TypeError(
            f"error payload field {field_name} must not be bool; "
            "no M1 error payload field is boolean"
        )
    if isinstance(value, int):
        return
    raise TypeError(
        f"error payload field {field_name} has unsupported type "
        f"{type(value).__name__}; admissible types are str, int, "
        "Fraction, and None"
    )


def _format_payload_value(value: PayloadValue) -> str:
    """Render one admissible payload scalar deterministically."""
    if value is None:
        return "None"
    if isinstance(value, str):
        return value
    if isinstance(value, Fraction):
        return f"{value.numerator}/{value.denominator}"
    return str(value)


@dataclass(frozen=True, kw_only=True)
class MrdcError(Exception):
    """Base class of the mrdc structured error taxonomy.

    Concrete errors are frozen dataclasses; their declared field order is
    the payload order used for deterministic message formatting.
    """

    def __post_init__(self) -> None:
        for f in fields(self):
            _check_payload_value(f.name, getattr(self, f.name))

    @property
    def payload(self) -> tuple[tuple[str, PayloadValue], ...]:
        """Structured payload as (field_name, value) pairs in declared field order."""
        return tuple((f.name, getattr(self, f.name)) for f in fields(self))

    def __str__(self) -> str:
        name = type(self).__name__
        pairs = self.payload
        if not pairs:
            return name
        rendered = "; ".join(
            f"{field_name}={_format_payload_value(value)}"
            for field_name, value in pairs
        )
        return f"{name}: {rendered}"


@dataclass(frozen=True, kw_only=True)
class StructuralValidationError(MrdcError):
    """Structural well-formedness or canonical-serialisation validation failure.

    Raised when a value violates a structural rule of its frozen type schema,
    for example the structural serialisation errors of M1-D003/M1-D017 or
    construction-time structural validation at a semantic boundary.

    ``schema_version`` and ``field_path`` are optional: ``None`` means the
    failure is not attributable to a released per-type schema version or to a
    specific field position.
    """

    type_name: str
    schema_version: int | None = None
    field_path: str | None = None
    rule_id: str
    detail: str


@dataclass(frozen=True, kw_only=True)
class UnresolvedSpecificationError(MrdcError):
    """An interface whose scientific semantics remain unresolved was invoked.

    Realises the CLAUDE.md rule that an underdetermined specification point
    fails with a structured specification-level error naming what remains
    unresolved, instead of being hidden behind a plausible default or a
    generic ``NotImplementedError``.
    """

    unresolved_id: str
    owner_milestone: str
    interface: str
    detail: str


@dataclass(frozen=True, kw_only=True)
class RationalisationUndecidableError(MrdcError):
    """M1-D015 rationalisation failed certification at the precision ceiling.

    ``stage`` names the failed certification: selection certification
    (``RATIONALISATION_STAGE_SELECTION``, M1-D015 clause 3) or
    diagnostic-string certification (``RATIONALISATION_STAGE_DIAGNOSTIC``,
    M1-D015 clause 4). ``lo`` and ``hi`` are the exact rational endpoints of
    the final certified enclosure; ``precision_reached`` is the last
    precision-ladder value P attempted. No value is chosen when this error is
    raised; the case goes to author review.
    """

    stage: str
    formula_id: str
    precision_reached: int
    lo: Fraction
    hi: Fraction

    def __post_init__(self) -> None:
        super().__post_init__()
        if not isinstance(self.lo, Fraction) or not isinstance(self.hi, Fraction):
            raise TypeError(
                "enclosure endpoints lo and hi must be exact Fraction values"
            )
        if self.lo > self.hi:
            raise ValueError("enclosure endpoints must satisfy lo <= hi")


@dataclass(frozen=True, kw_only=True)
class ManifestError(MrdcError):
    """Base class for manifest-registry errors (M1-D014).

    Category base only; concrete manifest failures are represented by
    subclasses. The registry mechanics themselves are owned by
    ``mrdc.manifest`` at its later M1 checkpoint.
    """


@dataclass(frozen=True, kw_only=True)
class ManifestValidationError(ManifestError):
    """A manifest registry validation rule failed (M1-D014).

    Covers structured validation failures of registry operations, for
    example the single registry-enforced cross-row identity of M1-D014
    clause 4. ``key`` is the machine key of the affected registry row, or
    ``None`` for registry-level failures not attributable to one row.
    """

    key: str | None = None
    rule_id: str
    detail: str


def _sve(type_name, rule_id, detail):
    return StructuralValidationError(
        type_name=type_name, rule_id=rule_id, detail=detail
    )


def _is_printable_ascii(text: str) -> bool:
    return all(0x20 <= ord(ch) <= 0x7E for ch in text)
