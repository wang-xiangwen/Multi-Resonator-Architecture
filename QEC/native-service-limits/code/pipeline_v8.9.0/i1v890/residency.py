"""Whole-window residency counting replay (Theorem ct:renewal, ct:episode-capacity).

A residency episode at mediator b starts at an IN completion (or at time 0 for an
initial resident) and ends at an OUT completion (or at H for a remaining resident).
P_b(H) counts episodes at b containing a cross-part INT; P_i(H) counts episodes with
an INT crossing cut i (exactly one operand in part i).  Each relevant episode is
counted once, including boundary episodes.  Every counted INT must be complete in
[0, H].  Checks: sum_i P_i <= sum_{b in Q} m_b P_b, crossing use only at b in Q,
and delta (P_b - 2) <= H.
"""
from __future__ import annotations

from collections import defaultdict
from fractions import Fraction

from .canon import require


class ResidencyCounter:
    """Streaming counter: an episode is folded into the aggregates when it closes (no episode list kept)."""

    def __init__(self, carrier_part, m_b, horizon, delta, initial_residents=None):
        self.part = [int(x) for x in carrier_part]
        self.m_b = m_b
        self.H = horizon
        self.delta = delta
        self.open = {}                      # mediator -> [carrier, initial flag, cuts set or None]
        self.P_b = defaultdict(int)
        self.P_i = defaultdict(int)
        self.episodes = 0
        self.initial = 0
        self.terminal = 0
        self.errors = []
        self.int_window = (float("inf"), float("-inf"))
        for b, c in (initial_residents or {}).items():
            self.open[b] = [c, True, None]

    def _close(self, med, ep, terminal=False):
        self.episodes += 1
        if ep[1]:
            self.initial += 1
        if terminal:
            self.terminal += 1
        if ep[2]:
            self.P_b[med] += 1
            for i in ep[2]:
                self.P_i[i] += 1

    def feed(self, ops):
        """Ops in any order within a layer; events are processed by completion time."""
        part = self.part
        for op in sorted(ops, key=lambda o: o[0] + o[1]):
            kind = op[2]
            if kind == "ACT":
                continue
            med = op[4]
            if kind == "IN":
                if med in self.open:
                    self.errors.append({"rule": "ct:episode-capacity", "message": "IN into an occupied mediator",
                                        "mediator": med})
                self.open[med] = [op[3][0], False, None]
            elif kind == "OUT":
                ep = self.open.pop(med, None)
                if ep is None:
                    self.errors.append({"rule": "ct:episode-capacity", "message": "OUT without episode",
                                        "mediator": med})
                    continue
                self._close(med, ep)
            elif kind == "INT":
                x, y = op[3]
                start, end = op[0], op[0] + op[1]
                if start < self.int_window[0] or end > self.int_window[1]:
                    self.int_window = (min(self.int_window[0], start), max(self.int_window[1], end))
                ep = self.open.get(med)
                if ep is None or ep[0] != x:
                    self.errors.append({"rule": "ct:episode-capacity", "message": "INT outside a residency of x",
                                        "mediator": med})
                    continue
                px, py = part[x], part[y]
                if px != py:
                    if ep[2] is None:
                        ep[2] = set()
                    ep[2].add(px)
                    ep[2].add(py)

    def aggregates(self):
        """Partial counters of a closed history segment (all episodes closed), for merging."""
        return {"P_b": dict(self.P_b), "P_i": dict(self.P_i), "episodes": self.episodes, "initial": self.initial,
                "terminal": self.terminal, "open": len(self.open), "errors": self.errors[:20],
                "int_window": list(self.int_window)}

    def finish(self):
        for b, ep in list(self.open.items()):
            self._close(b, ep, terminal=True)
        self.open = {}
        return report_from(self.aggregates(), self.m_b, self.H, self.delta)


def report_from(agg, m_b, H, delta):
    P_b, P_i = agg["P_b"], agg["P_i"]
    errors = list(agg["errors"])
    lo, hi = agg["int_window"]
    if lo != float("inf") and not (0 <= lo and hi <= H):
        errors.append({"rule": "ct:episode-capacity", "message": "a counted INT is not complete in [0, H]"})
    sum_pi = sum(P_i.values())
    weighted = sum(int(m_b[b]) * p for b, p in P_b.items())
    outside_q = [b for b in P_b if int(m_b[b]) < 2]
    max_pb = max(P_b.values()) if P_b else 0
    capacity_ok = all(delta * (p - 2) <= H for p in P_b.values())
    report = {
        "episodes": agg["episodes"], "episodes_with_cross_part_INT": sum(P_b.values()),
        "mediators_used_for_crossing": len(P_b), "sum_P_i": sum_pi, "sum_m_b_P_b": weighted,
        "sum_P_i_le_sum_m_b_P_b": sum_pi <= weighted, "crossing_only_at_Q": not outside_q,
        "max_P_b": max_pb, "H": H, "delta": delta,
        "H_over_delta_plus_2": Fraction(H) / delta + 2, "P_b_le_H_over_delta_plus_2": capacity_ok,
        "initial_episodes": agg["initial"], "terminal_episodes": agg["terminal"], "errors": errors[:20],
    }
    report["status"] = "PASS" if (report["sum_P_i_le_sum_m_b_P_b"] and report["crossing_only_at_Q"]
                                  and capacity_ok and not errors) else "FAIL"
    return report


def merge_aggregates(parts):
    P_b, P_i = defaultdict(int), defaultdict(int)
    out = {"episodes": 0, "initial": 0, "terminal": 0, "open": 0, "errors": [],
           "int_window": [float("inf"), float("-inf")]}
    for a in parts:
        for b, v in a["P_b"].items():
            P_b[int(b)] += v
        for i, v in a["P_i"].items():
            P_i[int(i)] += v
        for k in ("episodes", "initial", "terminal", "open"):
            out[k] += a[k]
        out["errors"] += a["errors"]
        out["int_window"] = [min(out["int_window"][0], a["int_window"][0]),
                             max(out["int_window"][1], a["int_window"][1])]
    out["P_b"], out["P_i"] = dict(P_b), dict(P_i)
    return out


def boundary_controls():
    """Synthetic histories with an initial resident, a terminal resident and back-to-back episodes.

    Four carriers in three parts share mediator 0 (m_b = 3); every interior episode pays IN, INT, OUT.
    delta = z + 2 mu with mu = 1, z = 2, so delta = 4; window H = 14.
    """
    part = [0, 1, 2, 1]
    m_b = {0: 3}
    mu, z = 1, 2
    delta = z + 2 * mu
    H = 14
    ops = [
        (0, z, "INT", (0, 1), 0),          # initial resident 0 crosses parts 0|1 at once
        (z, mu, "OUT", (0,), 0),
        (3, mu, "IN", (2,), 0), (4, z, "INT", (2, 3), 0), (6, mu, "OUT", (2,), 0),     # parts 2|1
        (7, mu, "IN", (3,), 0), (8, z, "INT", (3, 1), 0), (10, mu, "OUT", (3,), 0),    # same part: not crossing
        (11, mu, "IN", (1,), 0), (12, z, "INT", (1, 2), 0),                              # terminal resident 1|2
    ]
    ops = [o + ("", (), "", 0) for o in ops]
    counter = ResidencyCounter(part, m_b, H, delta, initial_residents={0: 0})
    counter.feed(ops)
    report = counter.finish()
    expected = {"episodes": 4, "episodes_with_cross_part_INT": 3, "sum_P_i": 6, "initial_episodes": 1,
                "terminal_episodes": 1}
    report["expected"] = expected
    report["matches_expected"] = all(report[k] == v for k, v in expected.items())
    require(report["matches_expected"], "ct:episode-capacity", "boundary control counts", report=report)
    # tight capacity: back-to-back episodes of length delta fill the window, plus two boundary episodes
    ops2 = []
    t = 0
    episodes = 0
    ops2.append((0, z, "INT", (0, 1), 0))
    ops2.append((z, mu, "OUT", (0,), 0))
    t = z + mu
    while t + delta <= H - z:
        ops2 += [(t, mu, "IN", (2,), 0), (t + mu, z, "INT", (2, 1), 0), (t + mu + z, mu, "OUT", (2,), 0)]
        t += delta
        episodes += 1
    ops2 += [(t, mu, "IN", (3,), 0), (t + mu, z, "INT", (3, 0), 0)]
    ops2 = [o + ("", (), "", 0) for o in ops2]
    c2 = ResidencyCounter(part, m_b, H, delta, initial_residents={0: 0})
    c2.feed(ops2)
    tight = c2.finish()
    return {"boundary_control": report, "tight_capacity_control": tight}
