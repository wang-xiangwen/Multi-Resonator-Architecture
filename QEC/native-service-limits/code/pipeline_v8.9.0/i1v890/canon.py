"""One canonical serialization path and structured rule failures.

Scientific identity uses canonical JSON (sorted keys, compact separators, UTF-8,
rationals as "p/q" strings, no floats in identity objects) prefixed by an
explicit schema name, hashed with SHA-256.  Provenance is kept outside identity.
"""
from __future__ import annotations

import gzip
import hashlib
import json
from fractions import Fraction
from pathlib import Path

import numpy as np


class SpecError(Exception):
    """A scientific rule failed.  ``rule`` names the manuscript rule or check."""

    def __init__(self, rule, message, **detail):
        super().__init__(f"[{rule}] {message}")
        self.rule = rule
        self.message = message
        self.detail = detail

    def as_dict(self):
        return {"rule": self.rule, "message": self.message, "detail": jsonable(self.detail)}


def require(condition, rule, message, **detail):
    """Explicit check that survives ``python -O`` (never use assert for science)."""
    if not condition:
        raise SpecError(rule, message, **detail)


def frac_str(value):
    value = Fraction(value)
    return f"{value.numerator}/{value.denominator}"


def parse_frac(text):
    return Fraction(text)


def jsonable(value):
    if isinstance(value, Fraction):
        return frac_str(value)
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return float(value)
    if isinstance(value, str) or value is None:
        return value
    if isinstance(value, Path):
        return value.as_posix()
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (set, frozenset)):
        return sorted(jsonable(v) for v in value)
    if isinstance(value, np.ndarray):
        return [jsonable(v) for v in value.tolist()]
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    if hasattr(value, "__dict__") and hasattr(value, "as_json"):
        return jsonable(value.as_json())
    raise TypeError(f"Not serializable: {type(value)!r}")


def canonical_bytes(value):
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def identity(schema, value):
    """Domain-separated SHA-256 identity of a scientific object."""
    digest = hashlib.sha256()
    digest.update(schema.encode("utf-8"))
    digest.update(b"\n")
    digest.update(canonical_bytes(value))
    return digest.hexdigest()


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path, value, *, pretty=True):
    """Write JSON with LF newlines; return the SHA-256 of the written bytes."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if pretty:
        text = json.dumps(jsonable(value), sort_keys=True, indent=1, ensure_ascii=False, allow_nan=False) + "\n"
        data = text.encode("utf-8")
    else:
        data = canonical_bytes(value)
    if path.suffix == ".gz":
        data = gzip.compress(data, mtime=0)
    path.write_bytes(data)
    return sha256_bytes(data)


def read_json(path):
    data = Path(path).read_bytes()
    if str(path).endswith(".gz"):
        data = gzip.decompress(data)
    return json.loads(data.decode("utf-8"))
