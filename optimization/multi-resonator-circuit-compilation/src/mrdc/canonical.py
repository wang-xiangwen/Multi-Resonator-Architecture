from __future__ import annotations
import hashlib
from dataclasses import dataclass
from fractions import Fraction
from types import MappingProxyType
from typing import Union
from mrdc.errors import StructuralValidationError as _canonical_StructuralValidationError
StructuralValidationError = _canonical_StructuralValidationError
from mrdc.errors import _is_printable_ascii as _canonical__is_printable_ascii
IDENTIFIER_TYPE_CODES = MappingProxyType({'logical_qubit': 0, 'physical_qubit': 1, 'resonator': 2, 'routed_gate': 3, 'event': 4})
_canonical__VALID_ID_TYPE_CODES = frozenset(IDENTIFIER_TYPE_CODES.values())


def _canonical__sve(type_name: str, rule_id: str, detail: str) -> StructuralValidationError:
    return _canonical_StructuralValidationError(type_name=type_name, rule_id=rule_id, detail=detail)


def _canonical__require_strict_int(type_name: str, rule_id: str, value: object, what: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise _canonical__sve(type_name, rule_id, f'{what} must be int, not {type(value).__name__}')


@dataclass(frozen=True)
class CInt:
    """CSER-1 integer production ``i<DEC>;``."""
    value: int

    def __post_init__(self) -> None:
        _canonical__require_strict_int('CInt', 'CSER1-INT-TYPE', self.value, 'value')


@dataclass(frozen=True)
class CBool:
    """CSER-1 boolean production ``t;`` / ``f;``."""
    value: bool

    def __post_init__(self) -> None:
        if not isinstance(self.value, bool):
            raise _canonical__sve('CBool', 'CSER1-BOOL-TYPE', 'value must be bool')


@dataclass(frozen=True)
class CNull:
    """CSER-1 null production ``n;``.

    Grammar-level value only. M1-D003 makes ``n;`` legal only in
    schema-declared optional positions; position legality is validated by
    the owning type's schema (later checkpoints), not by the encoder.
    """


CNULL = CNull()


@dataclass(frozen=True)
class CStr:
    """CSER-1 string production ``s<LEN>:<BYTES>;`` (LEN = exact byte count)."""
    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str):
            raise _canonical__sve('CStr', 'CSER1-STR-TYPE', 'value must be str')
        if not _canonical__is_printable_ascii(self.value):
            raise _canonical__sve('CStr', 'CSER1-STR-ASCII', 'string content must be printable ASCII (0x20-0x7E); no escaping exists in CSER-1')


@dataclass(frozen=True)
class CFrac:
    """CSER-1 fraction production ``q<DEC>/<UDEC>;`` (reduced, positive den)."""
    value: Fraction

    def __post_init__(self) -> None:
        if not isinstance(self.value, Fraction):
            raise _canonical__sve('CFrac', 'CSER1-FRAC-TYPE', f'value must be Fraction, not {type(self.value).__name__}; binary floats are unrepresentable in scientific preimages')


@dataclass(frozen=True)
class CId:
    """CSER-1 typed identifier production ``d<TYPECODE>:<UDEC>;``."""
    type_code: int
    value: int

    def __post_init__(self) -> None:
        _canonical__require_strict_int('CId', 'CSER1-ID-TYPE', self.type_code, 'type_code')
        _canonical__require_strict_int('CId', 'CSER1-ID-TYPE', self.value, 'value')
        if self.type_code not in _canonical__VALID_ID_TYPE_CODES:
            raise _canonical__sve('CId', 'CSER1-ID-TYPECODE', f'type_code {self.type_code} is not in the frozen identifier type-code registry')
        if self.value < 0:
            raise _canonical__sve('CId', 'CSER1-ID-NEGATIVE', 'identifier value must be >= 0')


@dataclass(frozen=True)
class CHashRef:
    """CSER-1 hash reference production ``h:<64 lowercase hex>;``."""
    digest: str

    def __post_init__(self) -> None:
        if not isinstance(self.digest, str):
            raise _canonical__sve('CHashRef', 'CSER1-HASHREF-TYPE', 'digest must be str')
        if len(self.digest) != 64 or any((ch not in '0123456789abcdef' for ch in self.digest)):
            raise _canonical__sve('CHashRef', 'CSER1-HASHREF-FORMAT', 'digest must be exactly 64 lowercase hex characters')


def _canonical__as_cvalue_tuple(type_name: str, items: object) -> tuple:
    try:
        out = tuple(items)
    except TypeError:
        raise _canonical__sve(type_name, 'CSER1-ITEMS-TYPE', 'items must be an iterable') from None
    for item in out:
        if not isinstance(item, _canonical__CVALUE_TYPES):
            raise _canonical__sve(type_name, 'CSER1-ITEM-TYPE', f'element must be a canonical value, not {type(item).__name__}')
    return out


@dataclass(frozen=True)
class CSeq:
    """CSER-1 ordered sequence production ``l<COUNT>:<values>;`` (order semantic)."""
    items: tuple

    def __init__(self, items) -> None:
        object.__setattr__(self, 'items', _canonical__as_cvalue_tuple('CSeq', items))


def _canonical__check_unordered_key(key: object) -> None:
    if isinstance(key, str):
        if not _canonical__is_printable_ascii(key):
            raise _canonical__sve('CUnordered', 'CSER1-U-KEY-ASCII', 'string sort keys must be printable ASCII for bytewise order')
        return
    if isinstance(key, tuple):
        if len(key) == 0:
            raise _canonical__sve('CUnordered', 'CSER1-U-KEY-EMPTY', 'tuple sort key must be nonempty')
        for part in key:
            if isinstance(part, bool) or not isinstance(part, int):
                raise _canonical__sve('CUnordered', 'CSER1-U-KEY-TYPE', f"tuple sort key components must be int (got {type(part).__name__}); typed identifiers are keyed by their integer value per the owning field's declared key")
        return
    raise _canonical__sve('CUnordered', 'CSER1-U-KEY-TYPE', f'sort key must be str or tuple of int, not {type(key).__name__}')


@dataclass(frozen=True)
class CUnordered:
    """CSER-1 unordered collection production ``u<COUNT>:<values>;``.

    ``pairs`` is an iterable of (declared_key, value). The declared key is
    the owning field's declared canonical key (M1-D003/M1-D008), computed by
    the owning schema; it is mandatory, so byte-order sorting can never act
    as a default. Keys are either ASCII strings (bytewise order) or
    homogeneous equal-length tuples of int (numeric componentwise order).
    Duplicate keys and duplicate values are structural errors.
    """
    pairs: tuple

    def __init__(self, pairs) -> None:
        try:
            raw = tuple(pairs)
        except TypeError:
            raise _canonical__sve('CUnordered', 'CSER1-U-PAIRS', 'pairs must be an iterable') from None
        checked = []
        for entry in raw:
            if not (isinstance(entry, tuple) and len(entry) == 2):
                raise _canonical__sve('CUnordered', 'CSER1-U-PAIRS', 'each entry must be a (key, value) pair')
            key, value = entry
            _canonical__check_unordered_key(key)
            if not isinstance(value, _canonical__CVALUE_TYPES):
                raise _canonical__sve('CUnordered', 'CSER1-U-VALUE-TYPE', f'value must be a canonical value, not {type(value).__name__}')
            checked.append((key, value))
        if checked:
            kinds = {type(k) for k, _ in checked}
            if len(kinds) != 1:
                raise _canonical__sve('CUnordered', 'CSER1-U-KEY-MIXED', 'all sort keys in one collection must have the same kind')
            if isinstance(checked[0][0], tuple):
                lengths = {len(k) for k, _ in checked}
                if len(lengths) != 1:
                    raise _canonical__sve('CUnordered', 'CSER1-U-KEY-SHAPE', 'tuple sort keys in one collection must have equal length')
        seen_keys = set()
        for key, _ in checked:
            if key in seen_keys:
                raise _canonical__sve('CUnordered', 'CSER1-U-DUPKEY', 'duplicate declared sort key')
            seen_keys.add(key)
        ordered = tuple(sorted(checked, key=lambda kv: kv[0]))
        for i in range(len(ordered)):
            for j in range(i + 1, len(ordered)):
                if ordered[i][1] == ordered[j][1]:
                    raise _canonical__sve('CUnordered', 'CSER1-U-DUPLICATE', 'duplicate value in unordered collection')
        object.__setattr__(self, 'pairs', ordered)

    @property
    def items(self) -> tuple:
        return tuple((value for _, value in self.pairs))


@dataclass(frozen=True)
class CMap:
    """CSER-1 mapping production ``m<COUNT>:<key value pairs>;``.

    Keys are CInt, CId, or CStr values of one homogeneous kind (CId keys
    additionally share one type code, since only numeric order is frozen).
    Keys sort numerically (CInt/CId) or bytewise (CStr); duplicate keys are
    a structural error. COUNT is the number of pairs (M1-D017 clause 6).
    """
    pairs: tuple

    def __init__(self, pairs) -> None:
        try:
            raw = tuple(pairs)
        except TypeError:
            raise _canonical__sve('CMap', 'CSER1-M-PAIRS', 'pairs must be an iterable') from None
        checked = []
        for entry in raw:
            if not (isinstance(entry, tuple) and len(entry) == 2):
                raise _canonical__sve('CMap', 'CSER1-M-PAIRS', 'each entry must be a (key, value) pair')
            key, value = entry
            if not isinstance(key, (CInt, CId, CStr)):
                raise _canonical__sve('CMap', 'CSER1-M-KEY-TYPE', f'map key must be CInt, CId, or CStr, not {type(key).__name__}')
            if not isinstance(value, _canonical__CVALUE_TYPES):
                raise _canonical__sve('CMap', 'CSER1-M-VALUE-TYPE', f'map value must be a canonical value, not {type(value).__name__}')
            checked.append((key, value))
        if checked:
            kinds = {type(k) for k, _ in checked}
            if len(kinds) != 1:
                raise _canonical__sve('CMap', 'CSER1-M-KEY-MIXED', 'all map keys must have the same kind')
            if isinstance(checked[0][0], CId):
                codes = {k.type_code for k, _ in checked}
                if len(codes) != 1:
                    raise _canonical__sve('CMap', 'CSER1-M-KEY-MIXED', 'CId map keys must share one identifier type code; no cross-domain numeric order is frozen')
        ordered = tuple(sorted(checked, key=lambda kv: kv[0].value))
        for i in range(1, len(ordered)):
            if ordered[i][0].value == ordered[i - 1][0].value:
                raise _canonical__sve('CMap', 'CSER1-M-DUPKEY', 'duplicate map key')
        object.__setattr__(self, 'pairs', ordered)


@dataclass(frozen=True)
class CUnion:
    """CSER-1 tagged union production ``v<LEN>:<TAG>:<value>;``.

    LEN counts the ASCII bytes of TAG only (M1-D017 clause 2). Payloadless
    variants carry ``n;`` (pass ``CNULL``). Tag-vocabulary membership is
    validated by the owning type's frozen variant list (schema side).
    """
    tag: str
    payload: object = CNULL

    def __post_init__(self) -> None:
        if not isinstance(self.tag, str) or len(self.tag) == 0:
            raise _canonical__sve('CUnion', 'CSER1-V-TAG', 'variant tag must be a nonempty string')
        if not _canonical__is_printable_ascii(self.tag):
            raise _canonical__sve('CUnion', 'CSER1-V-TAG-ASCII', 'variant tag must be printable ASCII')
        if not isinstance(self.payload, _canonical__CVALUE_TYPES):
            raise _canonical__sve('CUnion', 'CSER1-V-PAYLOAD', f'payload must be a canonical value, not {type(self.payload).__name__}')


@dataclass(frozen=True)
class CObj:
    """CSER-1 object envelope ``o<LEN>:<NAME>@<UDEC>:<fields>;``.

    LEN counts the ASCII bytes of NAME only (M1-D017 clause 3). Fields are
    positional in the frozen declared field order of (NAME, version); field
    names are never serialised; optional fields occupy their position with
    ``n;``. Arity is validated against the type registry at encoding time.
    """
    name: str
    version: int
    fields: tuple

    def __init__(self, name, version, fields) -> None:
        if not isinstance(name, str) or len(name) == 0 or (not _canonical__is_printable_ascii(name)):
            raise _canonical__sve('CObj', 'CSER1-O-NAME', 'type name must be a nonempty printable ASCII string')
        _canonical__require_strict_int('CObj', 'CSER1-O-VERSION', version, 'version')
        if version < 1:
            raise _canonical__sve('CObj', 'CSER1-O-VERSION', 'schema_version must be >= 1; no frozen source defines a version-0 released type')
        object.__setattr__(self, 'name', name)
        object.__setattr__(self, 'version', version)
        object.__setattr__(self, 'fields', _canonical__as_cvalue_tuple('CObj', fields))


_canonical__CVALUE_TYPES = (CInt, CBool, CNull, CStr, CFrac, CId, CHashRef, CSeq, CUnordered, CMap, CUnion, CObj)
CValue = Union[CInt, CBool, CNull, CStr, CFrac, CId, CHashRef, CSeq, CUnordered, CMap, CUnion, CObj]


class TypeRegistry:
    """Append-only (NAME, schema_version) -> declared field count registry.

    Released (name, version) declarations are immutable (M1-D001): a
    conflicting re-registration is a structural error; a byte-identical
    re-registration is an idempotent no-op. The canonical instance is
    ``TYPE_REGISTRY``; model modules register their frozen types at later
    checkpoints.
    """
    __slots__ = ('_arity',)

    def __init__(self) -> None:
        self._arity: dict = {}

    def register(self, name: str, version: int, field_count: int) -> None:
        if not isinstance(name, str) or len(name) == 0 or (not _canonical__is_printable_ascii(name)):
            raise _canonical__sve('TypeRegistry', 'CSER1-REG-NAME', 'type name must be nonempty printable ASCII')
        _canonical__require_strict_int('TypeRegistry', 'CSER1-REG-VERSION', version, 'version')
        if version < 1:
            raise _canonical__sve('TypeRegistry', 'CSER1-REG-VERSION', 'schema_version must be >= 1')
        _canonical__require_strict_int('TypeRegistry', 'CSER1-REG-ARITY', field_count, 'field_count')
        if field_count < 0:
            raise _canonical__sve('TypeRegistry', 'CSER1-REG-ARITY', 'field_count must be >= 0')
        key = (name, version)
        if key in self._arity:
            if self._arity[key] != field_count:
                raise _canonical__sve('TypeRegistry', 'CSER1-REG-CONFLICT', f'released schema {name}@{version} is immutable and already declared with field_count {self._arity[key]}')
            return
        self._arity[key] = field_count

    def is_registered(self, name: str, version: int) -> bool:
        return (name, version) in self._arity

    def field_count(self, name: str, version: int) -> int:
        try:
            return self._arity[name, version]
        except KeyError:
            raise _canonical__sve('TypeRegistry', 'CSER1-OBJ-UNREGISTERED', f'type {name}@{version} is not a registered released schema') from None


TYPE_REGISTRY = TypeRegistry()


def _canonical__encode_into(value: CValue, out: bytearray, registry: TypeRegistry) -> None:
    if isinstance(value, CInt):
        out += f'i{value.value};'.encode('ascii')
    elif isinstance(value, CBool):
        out += b't;' if value.value else b'f;'
    elif isinstance(value, CNull):
        out += b'n;'
    elif isinstance(value, CStr):
        out += f's{len(value.value)}:{value.value};'.encode('ascii')
    elif isinstance(value, CFrac):
        f = value.value
        out += f'q{f.numerator}/{f.denominator};'.encode('ascii')
    elif isinstance(value, CId):
        out += f'd{value.type_code}:{value.value};'.encode('ascii')
    elif isinstance(value, CHashRef):
        out += f'h:{value.digest};'.encode('ascii')
    elif isinstance(value, CSeq):
        out += f'l{len(value.items)}:'.encode('ascii')
        for item in value.items:
            _canonical__encode_into(item, out, registry)
        out += b';'
    elif isinstance(value, CUnordered):
        out += f'u{len(value.pairs)}:'.encode('ascii')
        for _, item in value.pairs:
            _canonical__encode_into(item, out, registry)
        out += b';'
    elif isinstance(value, CMap):
        out += f'm{len(value.pairs)}:'.encode('ascii')
        for key, item in value.pairs:
            _canonical__encode_into(key, out, registry)
            _canonical__encode_into(item, out, registry)
        out += b';'
    elif isinstance(value, CUnion):
        out += f'v{len(value.tag)}:{value.tag}:'.encode('ascii')
        _canonical__encode_into(value.payload, out, registry)
        out += b';'
    elif isinstance(value, CObj):
        declared = registry.field_count(value.name, value.version)
        if len(value.fields) != declared:
            raise _canonical__sve('CObj', 'CSER1-OBJ-ARITY', f'type {value.name}@{value.version} declares {declared} fields but {len(value.fields)} were supplied')
        out += f'o{len(value.name)}:{value.name}@{value.version}:'.encode('ascii')
        for item in value.fields:
            _canonical__encode_into(item, out, registry)
        out += b';'
    else:
        raise _canonical__sve('canonical_bytes', 'CSER1-VALUE-TYPE', f'not a canonical value: {type(value).__name__}')


def _canonical_canonical_bytes(value: CValue, *, registry: TypeRegistry=TYPE_REGISTRY) -> bytes:
    """The single canonical-byte production path for CSER-1 values."""
    out = bytearray()
    _canonical__encode_into(value, out, registry)
    return bytes(out)


def content_hash(value: CObj, *, registry: TypeRegistry=TYPE_REGISTRY) -> str:
    """SHA256 content hash over an object envelope's canonical bytes.

    Only object envelopes are hashable, so every preimage begins with the
    type name and its per-type schema version (M1-D003).
    """
    if not isinstance(value, CObj):
        raise _canonical__sve('content_hash', 'CSER1-HASH-NOT-OBJECT', 'content hashes are defined over object envelopes only')
    return hashlib.sha256(_canonical_canonical_bytes(value, registry=registry)).hexdigest()


def _canonical_canonical_value_hash(value: CValue, *, registry: TypeRegistry=TYPE_REGISTRY) -> str:
    """M1-D014 clause-5 finest-granule manifest value hash.

    SHA256 over the CSER-1 encoding of a frozen manifest component or
    family-entry value (content only — no envelope, no state markers, no
    timestamps, no provenance). This is a distinct recorded hash role from
    ``content_hash`` (which is envelope-only); both live here so exactly
    one module owns hashing.
    """
    if isinstance(value, CNull) or not isinstance(value, _canonical__CVALUE_TYPES):
        raise _canonical__sve('canonical_value_hash', 'CSER1-VALUE-HASH', 'manifest value hashes are defined over non-null canonical values')
    return hashlib.sha256(_canonical_canonical_bytes(value, registry=registry)).hexdigest()


VSTATE_VAL = 'val'
VSTATE_NA = 'na'
VSTATE_UNAVAIL = 'unavail'
VSTATE_NO_INCUMBENT = 'no_incumbent'
VSTATE_INCUMBENT_DIAG = 'incumbent_diag'
VSTATE_VARIANTS = (VSTATE_VAL, VSTATE_NA, VSTATE_UNAVAIL, VSTATE_NO_INCUMBENT, VSTATE_INCUMBENT_DIAG)


def _canonical__vstate_carrying(tag: str, payload: CValue) -> CUnion:
    if isinstance(payload, CNull) or not isinstance(payload, _canonical__CVALUE_TYPES):
        raise _canonical__sve('VState', 'VSTATE-PAYLOAD', f'variant {tag} must carry a canonical value; numeric zero is val(0), an ordinary present value (M1-D012)')
    return CUnion(tag=tag, payload=payload)


def vstate_val(payload: CValue) -> CUnion:
    """VState variant val(x): an ordinary present value."""
    return _canonical__vstate_carrying(VSTATE_VAL, payload)


def vstate_na() -> CUnion:
    """VState variant na: mathematically not applicable."""
    return CUnion(tag=VSTATE_NA, payload=CNULL)


def vstate_unavail() -> CUnion:
    """VState variant unavail: not produced."""
    return CUnion(tag=VSTATE_UNAVAIL, payload=CNULL)


def vstate_incumbent_diag(payload: CValue) -> CUnion:
    """VState variant incumbent_diag(x): present but from an uncertified incumbent."""
    return _canonical__vstate_carrying(VSTATE_INCUMBENT_DIAG, payload)


from mrdc.errors import (
    RATIONALISATION_STAGE_DIAGNOSTIC as _rational_RATIONALISATION_STAGE_DIAGNOSTIC,
    RATIONALISATION_STAGE_SELECTION as _rational_RATIONALISATION_STAGE_SELECTION,
    RationalisationUndecidableError as _rational_RationalisationUndecidableError,
    StructuralValidationError as _rational_StructuralValidationError,
    UnresolvedSpecificationError as _rational_UnresolvedSpecificationError,
)
StructuralValidationError = _rational_StructuralValidationError
from mrdc.errors import _is_printable_ascii as _rational__is_printable_ascii
PRECISION_LADDER = (60, 120, 240, 480, 960)
DENOMINATOR_BOUND = 10 ** 6
_rational__TWO_THIRDS = Fraction(2, 3)
_rational__FOUR_THIRDS = Fraction(4, 3)


def _rational__sve(type_name: str, rule_id: str, detail: str) -> StructuralValidationError:
    return _rational_StructuralValidationError(type_name=type_name, rule_id=rule_id, detail=detail)


def _rational__require_fraction(type_name: str, value: object, what: str) -> None:
    if not isinstance(value, Fraction):
        raise _rational__sve(type_name, 'RAT-FRACTION-TYPE', f'{what} must be Fraction, not {type(value).__name__}; binary float never enters the normative path')


class RExpr:
    """Base class of the recorded-formula expression forms."""
    __slots__ = ()


@dataclass(frozen=True)
class RConst(RExpr):
    """A recorded constant, parsed digit-exactly as an exact Fraction."""
    value: Fraction

    def __post_init__(self) -> None:
        _rational__require_fraction('RConst', self.value, 'value')


def _rational__require_expr(type_name: str, value: object, side: str) -> None:
    if not isinstance(value, RExpr):
        raise _rational__sve(type_name, 'RAT-OPERAND-TYPE', f'{side} operand must be an RExpr, not {type(value).__name__}')


@dataclass(frozen=True)
class RAdd(RExpr):
    left: RExpr
    right: RExpr

    def __post_init__(self) -> None:
        _rational__require_expr('RAdd', self.left, 'left')
        _rational__require_expr('RAdd', self.right, 'right')


@dataclass(frozen=True)
class RSub(RExpr):
    left: RExpr
    right: RExpr

    def __post_init__(self) -> None:
        _rational__require_expr('RSub', self.left, 'left')
        _rational__require_expr('RSub', self.right, 'right')


@dataclass(frozen=True)
class RMul(RExpr):
    left: RExpr
    right: RExpr

    def __post_init__(self) -> None:
        _rational__require_expr('RMul', self.left, 'left')
        _rational__require_expr('RMul', self.right, 'right')


@dataclass(frozen=True)
class RDiv(RExpr):
    left: RExpr
    right: RExpr

    def __post_init__(self) -> None:
        _rational__require_expr('RDiv', self.left, 'left')
        _rational__require_expr('RDiv', self.right, 'right')


def _rational__eval_rational(expr: RExpr) -> Fraction:
    """Exact evaluation of a purely rational subexpression (clause 1)."""
    if isinstance(expr, RConst):
        return expr.value
    if isinstance(expr, RLn):
        raise _rational__sve('RLn', 'RAT-LN-NESTED', 'M1-D015 defines ln only for a positive rational argument; a transcendental subexpression under ln is outside the frozen rule')
    if isinstance(expr, (RAdd, RSub, RMul, RDiv)):
        a = _rational__eval_rational(expr.left)
        b = _rational__eval_rational(expr.right)
        if isinstance(expr, RAdd):
            return a + b
        if isinstance(expr, RSub):
            return a - b
        if isinstance(expr, RMul):
            return a * b
        if b == 0:
            raise _rational__sve('RDiv', 'RAT-DIV-ZERO', 'division by an exact zero divisor')
        return a / b
    raise _rational__sve('RExpr', 'RAT-EXPR-TYPE', f'not a formula expression: {type(expr).__name__}')


@dataclass(frozen=True)
class RLn(RExpr):
    """Natural logarithm of a positive purely rational subexpression."""
    arg: RExpr

    def __post_init__(self) -> None:
        _rational__require_expr('RLn', self.arg, 'arg')
        value = _rational__eval_rational(self.arg)
        if value <= 0:
            raise _rational__sve('RLn', 'RAT-LN-DOMAIN', 'ln is defined only for a positive rational argument')


def _rational__range_reduce(x: Fraction) -> tuple[int, Fraction]:
    """x = 2^n * y with y in [2/3, 4/3), chosen by exact comparisons."""
    n = x.numerator.bit_length() - x.denominator.bit_length()
    if n >= 0:
        y = Fraction(x.numerator, x.denominator << n)
    else:
        y = Fraction(x.numerator << -n, x.denominator)
    while y >= _rational__FOUR_THIRDS:
        y = y / 2
        n += 1
    while y < _rational__TWO_THIRDS:
        y = y * 2
        n -= 1
    return (n, y)


def _rational__atanh_series(z: Fraction, K: int) -> tuple[Fraction, Fraction]:
    """Exact partial sum S_K of 2*sum z^(2k+1)/(2k+1) and tail bound B_K."""
    z2 = z * z
    power = z
    total = Fraction(0)
    for k in range(K + 1):
        total += power / (2 * k + 1)
        power *= z2
    s_k = 2 * total
    b_k = 2 * abs(power) / ((2 * K + 3) * (1 - z2))
    return (s_k, b_k)


def _rational__series_enclosure(z: Fraction, K: int) -> tuple[Fraction, Fraction]:
    if z == 0:
        return (Fraction(0), Fraction(0))
    s_k, b_k = _rational__atanh_series(z, K)
    if z > 0:
        return (s_k, s_k + b_k)
    return (s_k - b_k, s_k)


def _rational__ln_enclosure_at_terms(x: Fraction, K: int, cache: dict) -> tuple[Fraction, Fraction]:
    """Certified enclosure of ln x with K series terms (containment proved)."""
    key = (x.numerator, x.denominator, K)
    hit = cache.get(key)
    if hit is not None:
        return hit
    n, y = _rational__range_reduce(x)
    lo, hi = _rational__series_enclosure((y - 1) / (y + 1), K)
    if n != 0:
        ln2_key = ('ln2', K)
        ln2 = cache.get(ln2_key)
        if ln2 is None:
            ln2 = _rational__series_enclosure(Fraction(1, 3), K)
            cache[ln2_key] = ln2
        lo2, hi2 = ln2
        if n > 0:
            lo, hi = (lo + n * lo2, hi + n * hi2)
        else:
            lo, hi = (lo + n * hi2, hi + n * lo2)
    result = (lo, hi)
    cache[key] = result
    return result


def _rational__k0(digits: int) -> int:
    """Deterministic a-priori term count for width <= 10^-digits (clause 2)."""
    return 21 * (digits + 1) // 20 + 2


_rational__MAX_ATTEMPTS = 5


class _DivisorStraddle(Exception):
    """Internal signal: a divisor enclosure contains zero at this precision."""

    def __init__(self, lo: Fraction, hi: Fraction) -> None:
        super().__init__()
        self.lo = lo
        self.hi = hi


def _rational__eval_interval(expr: RExpr, K: int, cache: dict) -> tuple[Fraction, Fraction]:
    if isinstance(expr, RConst):
        return (expr.value, expr.value)
    if isinstance(expr, RLn):
        return _rational__ln_enclosure_at_terms(_rational__eval_rational(expr.arg), K, cache)
    if isinstance(expr, (RAdd, RSub, RMul, RDiv)):
        a_lo, a_hi = _rational__eval_interval(expr.left, K, cache)
        b_lo, b_hi = _rational__eval_interval(expr.right, K, cache)
        if isinstance(expr, RAdd):
            return (a_lo + b_lo, a_hi + b_hi)
        if isinstance(expr, RSub):
            return (a_lo - b_hi, a_hi - b_lo)
        if isinstance(expr, RMul):
            products = (a_lo * b_lo, a_lo * b_hi, a_hi * b_lo, a_hi * b_hi)
            return (min(products), max(products))
        if b_lo == 0 and b_hi == 0:
            raise _rational__sve('RDiv', 'RAT-DIV-ZERO', 'division by an exact zero divisor')
        if b_lo <= 0 <= b_hi:
            raise _DivisorStraddle(b_lo, b_hi)
        quotients = (a_lo / b_lo, a_lo / b_hi, a_hi / b_lo, a_hi / b_hi)
        return (min(quotients), max(quotients))
    raise _rational__sve('RExpr', 'RAT-EXPR-TYPE', f'not a formula expression: {type(expr).__name__}')


def _rational__evaluate_at(expr: RExpr, digits: int):
    """One precision-ladder rung: a-priori-plus-doubling until the width test.

    Returns ("enclosure", lo, hi), ("straddle", lo, hi) with the divisor
    enclosure already tighter than the rung target (escalate the ladder), or
    ("insufficient", None, None) if the width test cannot be met at K_cap.
    """
    target = Fraction(1, 10 ** digits)
    k = _rational__k0(digits)
    for _ in range(_rational__MAX_ATTEMPTS):
        try:
            lo, hi = _rational__eval_interval(expr, k, {})
        except _DivisorStraddle as signal:
            if signal.hi - signal.lo > target:
                k *= 2
                continue
            return ('straddle', signal.lo, signal.hi)
        if hi - lo <= target:
            return ('enclosure', lo, hi)
        k *= 2
    return ('insufficient', None, None)


def _rational__tie_break(a: Fraction, b: Fraction) -> Fraction:
    """Frozen tie rule: smaller denominator, then smaller numerator."""
    if a.denominator != b.denominator:
        return a if a.denominator < b.denominator else b
    return a if a.numerator < b.numerator else b


def nearest_bounded_fraction(value: Fraction, max_denominator: int) -> Fraction:
    """Nearest fraction with denominator <= max_denominator (own algorithm).

    Direct continued-fraction / semiconvergent construction with exact
    rational comparisons; never ``Fraction.limit_denominator`` or any other
    library nearest-fraction routine (M1-D015 clause 3). An exact tie is
    resolved by the frozen rule: smaller denominator, then smaller numerator.
    """
    _rational__require_fraction('nearest_bounded_fraction', value, 'value')
    if isinstance(max_denominator, bool) or not isinstance(max_denominator, int) or max_denominator < 1:
        raise _rational__sve('nearest_bounded_fraction', 'RAT-DEN-BOUND', 'max_denominator must be int >= 1')
    if value.denominator <= max_denominator:
        return value
    p_prev, q_prev, p_cur, q_cur = (0, 1, 1, 0)
    n, d = (value.numerator, value.denominator)
    while True:
        a = n // d
        q_next = q_prev + a * q_cur
        if q_next > max_denominator:
            break
        p_prev, q_prev, p_cur, q_cur = (p_cur, q_cur, p_prev + a * p_cur, q_next)
        n, d = (d, n - a * d)
    t = (max_denominator - q_prev) // q_cur
    candidate_a = Fraction(p_cur, q_cur)
    candidate_b = Fraction(p_prev + t * p_cur, q_prev + t * q_cur)
    dist_a = abs(value - candidate_a)
    dist_b = abs(value - candidate_b)
    if dist_a < dist_b:
        return candidate_a
    if dist_b < dist_a:
        return candidate_b
    return _rational__tie_break(candidate_a, candidate_b)


def _rational__farey_neighbours(f: Fraction, max_denominator: int) -> tuple[Fraction, Fraction]:
    """Adjacent fractions of f in the Farey sequence of the given order."""
    p, q = (f.numerator, f.denominator)
    if q == 1:
        b = max_denominator
        return (Fraction(p * b - 1, b), Fraction(p * b + 1, b))
    inverse = pow(p % q, -1, q)
    b_left = inverse + (max_denominator - inverse) // q * q
    a_left = (p * b_left - 1) // q
    b_right_seed = q - inverse
    b_right = b_right_seed + (max_denominator - b_right_seed) // q * q
    a_right = (p * b_right + 1) // q
    return (Fraction(a_left, b_left), Fraction(a_right, b_right))


def _rational__certify_selection(lo: Fraction, hi: Fraction):
    """Return the certified fraction, or None to escalate (clause 3)."""
    f_lo = nearest_bounded_fraction(lo, DENOMINATOR_BOUND)
    f_hi = nearest_bounded_fraction(hi, DENOMINATOR_BOUND)
    if f_lo != f_hi:
        return None
    certified = f_lo
    left, right = _rational__farey_neighbours(certified, DENOMINATOR_BOUND)
    mid_left = (left + certified) / 2
    mid_right = (certified + right) / 2
    if mid_left < lo and hi < mid_right:
        return certified
    if lo == hi and (lo == mid_left or lo == mid_right):
        return certified
    return None


def _rational__pow10(exponent: int) -> Fraction:
    if exponent >= 0:
        return Fraction(10 ** exponent)
    return Fraction(1, 10 ** (-exponent))


def canonical_error_string(error: Fraction) -> str:
    """The frozen canonical formatting of an absolute approximation error.

    "0" for a provable exact zero; otherwise normalised scientific notation
    with exactly 12 significant digits (round-half-even by exact integer
    arithmetic), one leading digit 1-9, trailing zeros retained, uppercase E,
    explicit exponent sign, no unnecessary exponent leading zeros, and no
    mantissa sign.
    """
    _rational__require_fraction('canonical_error_string', error, 'error')
    if error < 0:
        raise _rational__sve('canonical_error_string', 'RAT-ERR-NEGATIVE', 'the approximation error is an absolute value and must be >= 0')
    if error == 0:
        return '0'
    exponent = len(str(error.numerator)) - len(str(error.denominator))
    while error < _rational__pow10(exponent):
        exponent -= 1
    while error >= _rational__pow10(exponent + 1):
        exponent += 1
    scaled = error * _rational__pow10(11 - exponent)
    quotient, remainder = divmod(scaled.numerator, scaled.denominator)
    doubled = 2 * remainder
    if doubled > scaled.denominator:
        mantissa = quotient + 1
    elif doubled < scaled.denominator:
        mantissa = quotient
    else:
        mantissa = quotient if quotient % 2 == 0 else quotient + 1
    if mantissa == 10 ** 12:
        mantissa = 10 ** 11
        exponent += 1
    digits = str(mantissa)
    sign = '+' if exponent >= 0 else '-'
    return f'{digits[0]}.{digits[1:]}E{sign}{abs(exponent)}'


def _rational__error_interval(certified: Fraction, lo: Fraction, hi: Fraction) -> tuple[Fraction, Fraction]:
    """Exact rational interval for the absolute error (clause 4)."""
    if certified <= lo:
        return (lo - certified, hi - certified)
    if certified >= hi:
        return (certified - hi, certified - lo)
    return (Fraction(0), max(certified - lo, hi - certified))


def _rational__certify_diagnostic(certified: Fraction, lo: Fraction, hi: Fraction):
    """Return the certified error string, or None to escalate (clause 4)."""
    err_lo, err_hi = _rational__error_interval(certified, lo, hi)
    s_lo = canonical_error_string(err_lo)
    s_hi = canonical_error_string(err_hi)
    return s_lo if s_lo == s_hi else None


@dataclass(frozen=True)
class RationalisationResult:
    """Selected exact fraction plus its certified diagnostic error string.

    The scientific identity is numerator/denominator alone (M1-D015 clause
    5); the error string is a diagnostic stored beside it and never feeds
    back into any scientific preimage outside the Appendix-A row-4 triple.
    """
    value: Fraction
    error_string: str

    @property
    def numerator(self) -> int:
        return self.value.numerator

    @property
    def denominator(self) -> int:
        return self.value.denominator


def rationalise(formula: RExpr, formula_id: str) -> RationalisationResult:
    """The frozen Appendix-A rationalisation of one recorded formula."""
    if not isinstance(formula, RExpr):
        raise _rational__sve('rationalise', 'RAT-EXPR-TYPE', f'formula must be an RExpr, not {type(formula).__name__}')
    if not isinstance(formula_id, str) or len(formula_id) == 0 or (not _rational__is_printable_ascii(formula_id)):
        raise _rational__sve('rationalise', 'RAT-FORMULA-ID', 'formula_id must be nonempty printable ASCII')
    last_state = None
    for digits in PRECISION_LADDER:
        outcome, lo, hi = _rational__evaluate_at(formula, digits)
        if outcome != 'enclosure':
            last_state = (outcome, lo, hi)
            continue
        certified = _rational__certify_selection(lo, hi)
        if certified is None:
            last_state = ('selection', lo, hi)
            continue
        error_string = _rational__certify_diagnostic(certified, lo, hi)
        if error_string is None:
            last_state = ('diagnostic', lo, hi)
            continue
        return RationalisationResult(value=certified, error_string=error_string)
    ceiling = PRECISION_LADDER[-1]
    kind, lo, hi = last_state
    if kind == 'selection':
        raise _rational_RationalisationUndecidableError(stage=_rational_RATIONALISATION_STAGE_SELECTION, formula_id=formula_id, precision_reached=ceiling, lo=lo, hi=hi)
    if kind == 'diagnostic':
        raise _rational_RationalisationUndecidableError(stage=_rational_RATIONALISATION_STAGE_DIAGNOSTIC, formula_id=formula_id, precision_reached=ceiling, lo=lo, hi=hi)
    if kind == 'straddle':
        raise _rational_UnresolvedSpecificationError(unresolved_id='M1-D015-DIVISOR-ZERO-STRADDLE', owner_milestone='M1', interface='mrdc.rational.rationalise', detail=f'formula {formula_id}: a divisor enclosure still straddles zero at the 960-digit ceiling; M1-D015 does not specify this outcome and no default is chosen')
    raise _rational_UnresolvedSpecificationError(unresolved_id='M1-D015-WIDTH-UNATTAINABLE', owner_milestone='M1', interface='mrdc.rational.rationalise', detail=f'formula {formula_id}: the enclosure width test could not be met at the 960-digit ceiling within the deterministic term-count cap; M1-D015 does not specify this outcome and no default is chosen')


_manifest_CInt = CInt
_manifest_CSeq = CSeq
_manifest_CStr = CStr
CSeq = _manifest_CSeq
from mrdc.errors import ManifestValidationError as _manifest_ManifestValidationError
ManifestValidationError = _manifest_ManifestValidationError
_manifest_RationalisationResult = RationalisationResult
RationalisationResult = _manifest_RationalisationResult


def _manifest__mve(key, rule_id: str, detail: str) -> ManifestValidationError:
    return _manifest_ManifestValidationError(key=key, rule_id=rule_id, detail=detail)


def rational_triple(result: RationalisationResult) -> CSeq:
    """The frozen row-4 (numerator, denominator, error) l3 triple from a
    C3 rationalisation result (M1-D015 clause 5, M1-D020)."""
    if not isinstance(result, _manifest_RationalisationResult):
        raise _manifest__mve('r04_rational_reps', 'MANIFEST-TRIPLE', f'row-4 triples are built from a C3 RationalisationResult, not {type(result).__name__}')
    return _manifest_CSeq([_manifest_CInt(result.numerator), _manifest_CInt(result.denominator), _manifest_CStr(result.error_string)])
