from hashlib import sha256


class AuthorityRefusal(ValueError):
    """Structured refusal at an additive, non-scientific admission boundary."""

    def __init__(self, code, detail):
        self.code = code
        super().__init__(f'{code}: {detail}')


def _production_authority_require(condition, code, detail):
    if not condition:
        raise AuthorityRefusal(code, detail)


def require_declared_match(declared, measured):
    """Exact immutable bytes; never fill a missing declaration from measurement.

    Caller chooses a reviewed identity projection (package/source/producer/etc.).
    This function chooses neither the projection nor its production authority.
    """
    _production_authority_require(type(declared) is bytes and bool(declared), 'R2-DECLARATION-PENDING', 'an independently frozen declaration is required')
    _production_authority_require(type(measured) is bytes and bool(measured), 'R2-MEASUREMENT-MISSING', 'measurement must be available')
    _production_authority_require(declared == measured, 'R2-PROVENANCE-MISMATCH', 'exact declared/measured identity differs')


from mrdc.canonical import (
    CNULL as _production_authority_closure_CNULL,
    CBool as _production_authority_closure_CBool,
    CInt as _production_authority_closure_CInt,
    CMap as _production_authority_closure_CMap,
    CSeq as _production_authority_closure_CSeq,
    CStr as _production_authority_closure_CStr,
    _canonical_canonical_bytes as _production_authority_closure_canonical_bytes,
)
_production_authority_closure_AuthorityRefusal = AuthorityRefusal
_production_authority_closure_require_declared_match = require_declared_match


def authority_value(value):
    """JSON-shaped operational data -> existing CSER-1 values; floats refuse.

    Dict key order is nonsemantic; list order is semantic. Bool and integer
    remain distinct. The object owning this data supplies type/schema_version.
    This is not a new scientific serialization or a global type registration.
    """
    if value is None:
        return _production_authority_closure_CNULL
    if type(value) is bool:
        return _production_authority_closure_CBool(value)
    if type(value) is int:
        return _production_authority_closure_CInt(value)
    if type(value) is str:
        return _production_authority_closure_CStr(value)
    if type(value) is list:
        return _production_authority_closure_CSeq(tuple((authority_value(v) for v in value)))
    if type(value) is dict and all((type(k) is str for k in value)):
        return _production_authority_closure_CMap(tuple(((_production_authority_closure_CStr(k), authority_value(v)) for k, v in value.items())))
    raise _production_authority_closure_AuthorityRefusal('R2-DECLARATION-SCHEMA', 'unsupported or floating authority value')


def projection_bytes(projection):
    if type(projection) is not dict or not projection or type(projection.get('type')) is not str or (type(projection.get('schema_version')) is not int) or (projection['schema_version'] != 1):
        raise _production_authority_closure_AuthorityRefusal('R2-DECLARATION-SCHEMA', 'versioned projection required')
    return _production_authority_closure_canonical_bytes(authority_value(projection))


def require_projection_match(declared, measured):
    """Compare whole projections; missing keys/extra keys/order-sensitive lists differ."""
    if declared is None:
        raise _production_authority_closure_AuthorityRefusal('R2-DECLARATION-PENDING', 'author-frozen declaration missing')
    if measured is None:
        raise _production_authority_closure_AuthorityRefusal('R2-MEASUREMENT-MISSING', 'measured projection missing')
    _production_authority_closure_require_declared_match(projection_bytes(declared), projection_bytes(measured))


from dataclasses import fields
from fractions import Fraction
import json
_production_pairs_projection_bytes = projection_bytes


class PairRefusal(ValueError):

    def __init__(self, detail, code='REFUSED_PAIR_IDENTITY'):
        self.code = code
        super().__init__(f'{code}: {detail}')


def require(condition, detail, code='REFUSED_PAIR_IDENTITY'):
    if not condition:
        raise PairRefusal(detail, code)


def label(value):
    return type(value) is str and bool(value) and all((32 <= ord(c) < 127 for c in value))


def integer(value, minimum=None):
    return type(value) is int and (minimum is None or value >= minimum)


def _production_pairs_pack(value):
    if isinstance(value, LocalRecord):
        return {'type': type(value).__name__, 'schema_version': 1, 'fields': {f.name: _production_pairs_pack(getattr(value, f.name)) for f in fields(value)}}
    if type(value) is Fraction:
        return {'fraction': f'{value.numerator}/{value.denominator}'}
    if type(value) is tuple:
        return [_production_pairs_pack(v) for v in value]
    require(value is None or type(value) in (str, int, bool), 'nonimmutable/local evidence value')
    return value


class LocalRecord:

    def to_data(self):
        return _production_pairs_pack(self)

    def canonical_bytes(self):
        return _production_pairs_projection_bytes(self.to_data())

    def content_hash(self):
        return sha256(self.canonical_bytes()).hexdigest()

    def json_bytes(self):
        return json.dumps(self.to_data(), sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('ascii')
