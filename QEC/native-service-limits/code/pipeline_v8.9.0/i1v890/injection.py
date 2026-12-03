"""DATA injections iota: code coordinate -> persistent carrier.

ct:code-summary: the converse holds for every injection into the persistent
carriers; a legal bottom placement uses distinct bottom slots; the upper bound
fixes iota_star(n): VV then CC coordinates, in order, into the first n bottom
slots in coarse-site lexicographic order.  Injection identity covers the
member, installation and carrier list; provenance (rule, generator seed) is
recorded beside it and does not enter the identity.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .canon import SpecError, identity, read_json, require, write_json

INJECTION_SCHEMA = "i1-v8.9.0-injection-v1"


@dataclass(frozen=True)
class Injection:
    member_sha256: str
    installation_sha256: str
    carriers: tuple
    sha256: str
    provenance: dict = field(default_factory=dict, compare=False)

    def as_json(self):
        return {"schema": INJECTION_SCHEMA, "member_sha256": self.member_sha256,
                "installation_sha256": self.installation_sha256, "carriers": list(self.carriers),
                "sha256": self.sha256, "provenance": self.provenance}


def make_injection(member, inst, carriers, provenance):
    carriers = tuple(int(c) for c in carriers)
    validate(member, inst, carriers)
    body = {"member_sha256": member.sha256, "installation_sha256": inst.sha256, "carriers": list(carriers)}
    return Injection(member.sha256, inst.sha256, carriers, identity(INJECTION_SCHEMA, body), dict(provenance))


def validate(member, inst, carriers, *, bottom_only=False):
    require(len(carriers) == member.n, "ct:code-summary", "an injection lists one carrier per code coordinate",
            length=len(carriers), n=member.n)
    bad = [k for k, c in enumerate(carriers) if not (0 <= c < inst.N)]
    require(not bad, "ct:code-summary", "carrier index out of range", first=bad[:5], N=inst.N)
    seen = {}
    for k, c in enumerate(carriers):
        if c in seen:
            raise SpecError("ct:code-summary", "injection is not injective", carrier=c, coordinates=[seen[c], k])
        seen[c] = k
    if bottom_only:
        slots = set(inst.bottom.values())
        off = [k for k, c in enumerate(carriers) if c not in slots]
        require(not off, "ct:code-summary", "a legal bottom placement uses bottom slots only", first=off[:5])


def canonical_injection(member, inst):
    """iota_star(n): coordinate k -> bottom slot of the k-th coarse site (lexicographic)."""
    require(member.n <= len(inst.sites), "ct:code-summary", "not enough bottom slots", n=member.n)
    carriers = [inst.bottom[inst.sites[k]] for k in range(member.n)]
    inj = make_injection(member, inst, carriers, {"rule": "iota_star: VV then CC into first n bottom slots",
                                                  "labeling": member.labeling})
    validate(member, inst, inj.carriers, bottom_only=True)
    return inj


def from_sites(member, inst, site_indices, provenance):
    """Bottom-slot injection from a list of coarse-site indices (lexicographic numbering)."""
    carriers = [inst.bottom[inst.sites[int(s)]] for s in site_indices]
    return make_injection(member, inst, carriers, provenance)


def save(path, inj):
    return write_json(path, inj.as_json())


def load(path, member, inst):
    data = read_json(path)
    require(data.get("schema") == INJECTION_SCHEMA, "D3", "unknown injection schema", path=str(path))
    require(data["member_sha256"] == member.sha256, "D3", "injection belongs to another member", path=str(path))
    require(data["installation_sha256"] == inst.sha256, "D3", "injection belongs to another installation")
    inj = make_injection(member, inst, data["carriers"], data.get("provenance", {}))
    require(inj.sha256 == data["sha256"], "D3", "stored injection identity does not match its carriers",
            stored=data["sha256"], recomputed=inj.sha256)
    return inj
