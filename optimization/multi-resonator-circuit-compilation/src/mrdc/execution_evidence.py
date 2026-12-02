from __future__ import annotations
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import uuid
import importlib.metadata
import platform
import mrdc.canonical as C
CONTRACT_ID = "r1-shared-budget-contract-v1"
CONTRACT_SHA256 = "af34c91198e7186243cc6ac620b94edb317f1b1dd0d7147981b8bf1da525d00e"
KINDS = (
    "ObjectiveExecutionSpec", "InvocationStart", "StageReturnReceipt",
    "StageAdmissionReceipt", "ObjectiveExecutionResult", "ExecutionObservation",
)


class ExecutionEvidenceError(ValueError):
    """Refused operational evidence; never a scientific solver status."""


def require(condition, message):
    if not condition:
        raise ExecutionEvidenceError(message)


def json_bytes(value):
    """No float, implicit string conversion, or unordered scientific preimage."""
    def check(item):
        if item is None or type(item) in (bool, int, str):
            return
        if type(item) in (list, tuple):
            for child in item:
                check(child)
            return
        if type(item) is dict and all(type(k) is str for k in item):
            for child in item.values():
                check(child)
            return
        raise ExecutionEvidenceError(f"unsupported evidence value: {type(item).__name__}")
    check(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def read_json(data):
    def pairs(values):
        result = {}
        for key, value in values:
            require(key not in result, "duplicate JSON field")
            result[key] = value
        return result
    value = json.loads(data, object_pairs_hook=pairs)
    require(json_bytes(value) == data, "noncanonical JSON inspection bytes")
    return value


def registry():
    result = C.TypeRegistry()
    for kind in KINDS:
        result.register(kind, 1, 1)
    return result


@dataclass(frozen=True)
class ExecutionArtifact:
    kind: str
    payload_bytes: bytes

    def __post_init__(self):
        require(self.kind in KINDS, 'unknown execution artifact type')
        require(type(self.payload_bytes) is bytes, 'artifact bytes must be immutable')
        value = read_json(self.payload_bytes)
        require(type(value) is dict, 'artifact payload must be an object')

    @classmethod
    def create(cls, kind, payload):
        return cls(kind, json_bytes(payload))

    @property
    def payload(self):
        return read_json(self.payload_bytes)

    def to_cser(self):
        return C.CObj(self.kind, 1, (C.CStr(self.payload_bytes.decode('ascii')),))

    def canonical_bytes(self):
        return C._canonical_canonical_bytes(self.to_cser(), registry=registry())

    def content_hash(self):
        return C.content_hash(self.to_cser(), registry=registry())


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def execution_provenance():
    """Measured producing bytes, distinct from every scientific content hash."""
    root = Path(__file__).resolve().parents[2]

    packages = {}
    for name in ('ortools', 'qiskit', 'rustworkx', 'numpy', 'scipy'):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
    require(packages['ortools'] == '9.15.6755', 'R1 backend identity drift')
    sources = {str(p.relative_to(root)).replace('\\', '/'): sha256(p.read_bytes()) for p in sorted((root / 'src/mrdc').rglob('*.py'))}
    return {'distribution': 'MRDC-R30', 'python': platform.python_version(), 'packages': packages, 'source_sha256': sources}


def write_new(path, data):
    with Path(path).open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


class ReceiptStore:
    """Exactly one writer per exclusively created attempt; no resume-to-solve.

    Each numbered directory is the receipt and the append-only head record.
    Temporary directories are never returned as evidence. Explicit sequence
    and predecessor hashes determine reachability, not directory iteration.
    """
    def __init__(self, path, *, create=False):
        self.path = Path(path)
        if create:
            self.path.mkdir(parents=True, exist_ok=False)
        require(self.path.is_dir(), "attempt directory missing")
        self.records = list(self.verify())

    def verify(self):
        names = sorted(p.name for p in self.path.iterdir() if re.fullmatch(r"[0-9]{6}", p.name))
        previous = None
        records = []
        for index, name in enumerate(names):
            require(name == f"{index:06d}", "receipt sequence gap")
            directory = self.path / name
            metadata = read_json((directory / "receipt.json").read_bytes())
            require(set(metadata) == {"kind", "schema_version", "payload", "sha256"}, "receipt schema")
            require(metadata["schema_version"] == 1, "receipt version")
            artifact = ExecutionArtifact.create(metadata["kind"], metadata["payload"])
            require(artifact.content_hash() == metadata["sha256"], "receipt checksum mismatch")
            require((directory / "receipt.cser").read_bytes() == artifact.canonical_bytes(), "receipt canonical-byte mismatch")
            payload = artifact.payload
            require(payload["sequence"] == index and payload["previous"] == previous, "receipt chain mismatch")
            for filename, digest in payload["artifacts"].items():
                require(re.fullmatch(r"[a-zA-Z0-9_.-]+", filename) is not None, "unsafe artifact name")
                require(sha256((directory / filename).read_bytes()) == digest, "artifact checksum mismatch")
            previous = artifact.content_hash()
            records.append(artifact)
        return tuple(records)

    def append(self, kind, payload, *, artifacts=None):
        require(self.verify() == tuple(self.records), "concurrent writer or changed receipt")
        artifacts = {} if artifacts is None else artifacts
        index = len(self.records)
        body = dict(payload)
        require(not ({"sequence", "previous", "artifacts"} & set(body)), "reserved chain fields")
        body.update(sequence=index, previous=self.records[-1].content_hash() if self.records else None,
                    artifacts={name: sha256(data) for name, data in artifacts.items()})
        artifact = ExecutionArtifact.create(kind, body)
        temporary = self.path / (".publishing-" + str(uuid.uuid4()))
        temporary.mkdir(exist_ok=False)
        for filename, data in artifacts.items():
            require(re.fullmatch(r"[a-zA-Z0-9_.-]+", filename) is not None, "unsafe artifact name")
            require(filename not in ("receipt.json", "receipt.cser"), "reserved artifact filename")
            write_new(temporary / filename, data)
        write_new(temporary / "receipt.cser", artifact.canonical_bytes())
        write_new(temporary / "receipt.json", json_bytes({"kind": kind, "schema_version": 1,
                  "payload": body, "sha256": artifact.content_hash()}))
        destination = self.path / f"{index:06d}"
        require(not destination.exists(), "receipt would overwrite prior evidence")
        # rename does not replace a nonempty receipt directory, including on POSIX.
        os.rename(temporary, destination)
        self.records.append(artifact)
        return artifact
