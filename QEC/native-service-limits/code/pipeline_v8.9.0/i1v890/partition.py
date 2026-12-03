"""The geometry-only partition P_n (place:certificate, "A partition of small capacity").

a_tile = floor(sqrt(n)/8); half-open square tiles of side a_tile; each carrier
sits in the tile of its home centre.  Shifts run over the half-integer grid
modulo the tile side; the scan is x-major (decision D3, as R1 check3) and the
first shift with |Q| <= (8 B_hw - 12)/a_tile is selected.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import isqrt

import numpy as np

from .canon import identity, require
from .installation import sigma_home

PARTITION_SCHEMA = "i1-v8.9.0-partition-v1"


@dataclass(frozen=True)
class Partition:
    a: int
    shift2: tuple            # doubled shift (sx2, sy2); shift = (sx2/2, sy2/2)
    mediator_part: np.ndarray
    carrier_part: np.ndarray
    m_b: np.ndarray
    Q: np.ndarray            # mediator indices with m_b >= 2
    M: int
    parts: int
    sha256: str

    def as_json(self):
        return {"a_tile": self.a, "shift": [Fraction(self.shift2[0], 2), Fraction(self.shift2[1], 2)],
                "Q_size": int(len(self.Q)), "M": self.M, "parts": self.parts, "sha256": self.sha256}


def tile_side(n):
    return isqrt(n) // 8


def _tiles(inst, a, sx2, sy2):
    tx = (inst.x2 - sx2) // (2 * a)
    ty = (inst.y2 - sy2) // (2 * a)
    return tx * 1_000_003 + ty


def _mb(inst, tid):
    nb = np.array(inst.neighbors, dtype=np.int64)
    four = np.stack([tid, tid[nb[:, 0]], tid[nb[:, 1]], tid[nb[:, 2]]], axis=1)
    four.sort(axis=1)
    return 1 + (np.diff(four, axis=1) != 0).sum(axis=1)


def shift_stats(inst, a, sx2, sy2):
    tid = _tiles(inst, a, sx2, sy2)
    mb = _mb(inst, tid)
    q = mb >= 2
    return tid, mb, int(q.sum()), int(mb[q].sum())


def build_partition(inst, n, *, full_scan=False):
    a = tile_side(n)
    require(a >= 1, "place:certificate", "a_tile = floor(sqrt(n)/8) is zero; tile accounting undefined",
            n=n, a_tile=a)
    B = inst.B
    limit = 8 * B - 12          # |Q| <= limit / a
    chosen = None
    scan = []
    for sx2 in range(2 * a):
        for sy2 in range(2 * a):
            tid, mb, q, m = shift_stats(inst, a, sx2, sy2)
            if full_scan:
                scan.append((sx2, sy2, q, m, int(mb.max())))
            if chosen is None and a * q <= limit:
                chosen = (sx2, sy2, tid, mb, q, m)
                if not full_scan:
                    break
        if chosen is not None and not full_scan:
            break
    require(chosen is not None, "place:certificate", "no half-integer shift satisfies |Q| <= (8B-12)/a")
    sx2, sy2, tid, mb, q, m = chosen
    uniq, mediator_part = np.unique(tid, return_inverse=True)
    carrier_part = mediator_part[inst.home]
    body = {"a": a, "shift2": [sx2, sy2], "carrier_part": carrier_part.tolist(), "installation": inst.sha256}
    part = Partition(a, (sx2, sy2), mediator_part, carrier_part, mb, np.nonzero(mb >= 2)[0], m, len(uniq),
                     identity(PARTITION_SCHEMA, body))
    centres_per_tile = np.bincount(mediator_part)
    report = {
        "a_tile": a, "shift": [Fraction(sx2, 2), Fraction(sy2, 2)], "scan_order": "x-major half-integer grid",
        "Q_size": q, "M": m, "limit_8B_minus_12_over_a": Fraction(limit, a), "parts": len(uniq),
        "max_m_b": int(mb.max()), "max_centres_per_tile": int(centres_per_tile.max()),
        "max_carriers_per_tile": int(np.bincount(carrier_part).max()), "cap_3a2": 3 * a * a,
        "M_over_sqrt_n": m / n ** 0.5, "bound_1536_sqrt_n": 1536 * n ** 0.5, "sha256": part.sha256,
    }
    require(int(mb.max()) <= 4, "place:certificate", "m_b <= 4")
    require(int(centres_per_tile.max()) <= a * a, "place:certificate", "each tile has at most a^2 centres")
    require(m < Fraction(32 * B, a), "place:certificate", "M <= 4|Q| < 32 B_hw / a_tile", M=m)
    if n >= 3973:
        require(Fraction(m) ** 2 <= 1536 ** 2 * n, "place:certificate", "M <= 1536 sqrt n", M=m, n=n)
    sig2 = sigma_home(inst)
    report["Sigma_home"] = Fraction(sig2, 2)
    if inst.K >= 2:
        require(Fraction(sig2, 2) == 8 * B - 12, "place:certificate", "Sigma_home = 8 B_hw - 12")
    if full_scan:
        mean_q = Fraction(sum(s[2] for s in scan), len(scan))
        require(mean_q <= Fraction(sig2, 2) / a, "place:certificate", "mean |Q| over shifts <= Sigma_home / a")
        report.update({"full_scan_shifts": len(scan), "mean_Q": mean_q, "min_M": min(s[3] for s in scan),
                       "max_M": max(s[3] for s in scan)})
    return part, report
