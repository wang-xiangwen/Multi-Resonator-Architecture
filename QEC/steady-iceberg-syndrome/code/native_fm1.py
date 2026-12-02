"""Exact native dates and Pauli-frame propagation for six data qubits."""

from dataclasses import dataclass
from fractions import Fraction


DATA = tuple(range(6))
HELPERS = (6, 7)
PAULIS = ((0, 0), (1, 0), (0, 1), (1, 1))


@dataclass(frozen=True)
class Record:
    group: int
    kind: str
    qubits: tuple
    start: Fraction
    end: Fraction
    mode: int | None

    @property
    def resources(self):
        return frozenset(self.qubits + (() if self.mode is None else (self.mode,)))


def calendar(t, b, a, read, groups=5):
    assert 0 < a <= t and 2 * a <= b and read > 0
    period = 3 * t + 7 * b + max(a, read)
    events = []
    for g in range(groups):
        owner, guest = HELPERS[g % 2], HELPERS[1 - g % 2]
        base = g * period

        def add(kind, qubits, start, duration, mode=None):
            events.append(Record(g, kind, qubits, base + start, base + start + duration, mode))

        add("IN", (owner,), 0, t, owner + 2)
        add("IN", (guest,), a, t, guest + 2)
        z = [t] + [t + j * b + 2 * a for j in range(1, 6)]
        q_order = (1, 0, 4, 5, 2, 3)
        x = {d: t + a + j * b for j, d in enumerate(q_order)}
        for d in DATA:
            add("CZ", (owner, d), z[d], b, owner + 2)
            add("CZ", (guest, d), x[d], b, guest + 2)
            first_h = z[d] + b if z[d] < x[d] else x[d] - a
            add("H", (d,), first_h, a)
            add("H", (d,), x[d] + b, a)
        h = 2 * t + 6 * b + a
        add("RETURN", (guest,), h - t, t, guest + 2)
        add("CZ", (owner, guest), h, b, owner + 2)
        add("RETURN", (owner,), h + b, t, owner + 2)
        add("MX", (guest,), h + b, read)
        add("MX", (owner,), h + b + t, read)
    return period, sorted(events, key=lambda r: (r.end, r.start, r.group, r.qubits))


def propagate(events, source, pattern=None, flip=False):
    # Store an error frame relative to the nominal |+> pointers on code input.
    x, z = [0] * 8, [0] * 8
    raw = {}
    for record in events:
        qubits = record.qubits
        if record.kind == "H":
            q, = qubits
            x[q], z[q] = z[q], x[q]
        elif record.kind == "CZ":
            q, r = qubits
            z[q] ^= x[r]
            z[r] ^= x[q]
        elif record.kind == "MX":
            q, = qubits
            raw[(record.group, q)] = z[q] ^ int(record is source and flip)
            x[q] = 0  # X acts as a scalar on the projected X eigenstate.
        if record is source and pattern:
            for q, (dx, dz) in zip(qubits, pattern):
                x[q] ^= dx
                z[q] ^= dz
    return x, z, raw


def classify(frame, group):
    x, z, raw = frame
    for g in range(group, group + 2):
        if any(raw[(g, h)] ^ raw.get((g - 1, h), 0) for h in HELPERS):
            return "current" if g == group else "next"
    data_stabilizer = len(set(x[:6])) == len(set(z[:6])) == 1
    compatible = all(z[h] == raw[(group + 1, h)] for h in HELPERS)
    return "harmless" if data_stabilizer and compatible else "unsafe"
