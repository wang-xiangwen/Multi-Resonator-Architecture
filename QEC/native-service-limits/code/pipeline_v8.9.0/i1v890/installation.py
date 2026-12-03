"""Square installation with s = 6 (mod:installation, Appendix geo) and its slots (up:slots).

Centres are stored with doubled integer coordinates (all manuscript coordinates
are half-integral).  Mediators are ordered by (x, y, type rank, indices) and
carriers by (home centre, other centre), exactly as up:slots prescribes.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .canon import identity, require

INSTALLATION_SCHEMA = "i1-v8.9.0-installation-v1"
TYPE_RANK = {"u": 0, "v": 1, "S": 2, "E": 3, "N": 4, "W": 5}


@dataclass(frozen=True)
class Installation:
    K: int
    names: tuple            # mediator names, canonical order
    x2: np.ndarray          # doubled x coordinate per mediator
    y2: np.ndarray
    neighbors: tuple        # per mediator: tuple of 3 neighbour mediator indices
    home: np.ndarray        # per carrier: home mediator index
    other: np.ndarray       # per carrier: other incident mediator index
    ports: dict             # site (i,j) -> carrier p_ij
    bridges: dict           # (site A, site B) -> carrier c_e
    top: dict               # site -> top slot carrier
    bottom: dict            # site -> bottom slot carrier
    sites: tuple            # coarse sites (i,j), 1-based, lexicographic
    sha256: str

    @property
    def B(self):
        return len(self.names)

    @property
    def N(self):
        return len(self.home)

    def mediator(self, name):
        return self._index[name]

    def incident(self, carrier, mediator):
        return mediator == self.home[carrier] or mediator == self.other[carrier]

    def as_json(self):
        return {"K": self.K, "B": self.B, "N": self.N, "sha256": self.sha256}


def _centres(K):
    centres = {}
    for i in range(1, K + 1):
        for j in range(1, K + 1):
            centres[("u", i, j)] = (8 * i + 1, 8 * j + 1)
            centres[("v", i, j)] = (8 * i - 1, 8 * j - 1)
    for i in range(1, K + 1):
        centres[("S", i)] = (8 * i, 4)
        centres[("N", i)] = (8 * i, 8 * K + 4)
    for j in range(1, K + 1):
        centres[("E", j)] = (8 * K + 4, 8 * j)
        centres[("W", j)] = (4, 8 * j)
    return centres


def _edges(K):
    edges = []
    for i in range(1, K + 1):
        for j in range(1, K + 1):
            edges.append((("u", i, j), ("v", i, j)))
            edges.append((("u", i, j), ("v", i + 1, j)) if i < K else (("u", i, j), ("E", j)))
            edges.append((("u", i, j), ("v", i, j + 1)) if j < K else (("u", i, j), ("N", i)))
    for i in range(1, K + 1):
        edges.append((("S", i), ("v", i, 1)))
    for j in range(1, K + 1):
        edges.append((("W", j), ("v", 1, j)))
    cycle = ([("S", i) for i in range(1, K + 1)] + [("E", j) for j in range(1, K + 1)]
             + [("N", i) for i in range(K, 0, -1)] + [("W", j) for j in range(K, 0, -1)])
    for a, b in zip(cycle, cycle[1:] + cycle[:1]):
        edges.append((a, b))
    return edges


def build_installation(K):
    require(K >= 1, "mod:installation", "K >= 1")
    centres = _centres(K)
    key = lambda name: (centres[name][0], centres[name][1], TYPE_RANK[name[0]], name[1:])
    names = tuple(sorted(centres, key=key))
    index = {name: k for k, name in enumerate(names)}
    edges = _edges(K)
    simple = {frozenset(e) for e in edges}
    require(len(simple) == len(edges) and all(len(e) == 2 for e in simple), "mod:installation", "simple graph")
    nbr = [[] for _ in names]
    for a, b in edges:
        nbr[index[a]].append(index[b])
        nbr[index[b]].append(index[a])
    require(all(len(v) == 3 for v in nbr), "mod:installation", "cubic graph")
    B = len(names)
    require(B == 2 * K * K + 4 * K, "mod:installation", "B = 2K^2 + 4K", B=B)
    carriers = []
    for a, b in edges:
        carriers.append((index[a], index[b]))
        carriers.append((index[b], index[a]))
    carriers.sort(key=lambda hc: (key(names[hc[0]]), key(names[hc[1]])))
    home = np.array([h for h, _ in carriers], dtype=np.int64)
    other = np.array([o for _, o in carriers], dtype=np.int64)
    N = len(carriers)
    require(N == 6 * (K * K + 2 * K), "mod:installation", "N = 6(K^2 + 2K)", N=N)
    lookup = {(int(h), int(o)): c for c, (h, o) in enumerate(carriers)}
    ports, bridges = {}, {}
    for i in range(1, K + 1):
        for j in range(1, K + 1):
            ports[(i, j)] = lookup[(index[("u", i, j)], index[("v", i, j)])]
            if i < K:
                bridges[((i, j), (i + 1, j))] = lookup[(index[("v", i + 1, j)], index[("u", i, j)])]
            if j < K:
                bridges[((i, j), (i, j + 1))] = lookup[(index[("v", i, j + 1)], index[("u", i, j)])]
    reserved = set(ports.values()) | set(bridges.values())
    top, bottom = {}, {}
    for c in range(N):
        if c in reserved:
            continue
        name = names[home[c]]
        if name[0] == "u" and name[1:] not in top:
            top[name[1:]] = c
        if name[0] == "v" and name[1:] not in bottom:
            bottom[name[1:]] = c
    require(len(top) == K * K and len(bottom) == K * K, "up:slots", "one top and one bottom slot per site")
    require(not (set(top.values()) & set(bottom.values())), "up:slots", "top and bottom slots are distinct")
    sites = tuple((i, j) for i in range(1, K + 1) for j in range(1, K + 1))
    x2 = np.array([centres[n][0] for n in names], dtype=np.int64)
    y2 = np.array([centres[n][1] for n in names], dtype=np.int64)
    body = {"K": K, "s": 6, "names": [list(n) for n in names], "x2": x2.tolist(), "y2": y2.tolist(),
            "carriers": [[int(h), int(o)] for h, o in carriers],
            "ports": sorted([list(s), c] for s, c in ports.items()),
            "bridges": sorted([[list(a), list(b)], c] for (a, b), c in bridges.items()),
            "top": sorted([list(s), c] for s, c in top.items()),
            "bottom": sorted([list(s), c] for s, c in bottom.items())}
    inst = Installation(K, names, x2, y2, tuple(tuple(v) for v in nbr), home, other, ports, bridges,
                        top, bottom, sites, identity(INSTALLATION_SCHEMA, body))
    object.__setattr__(inst, "_index", index)
    return inst


def installation_for(n):
    """Square installation with K = ceil(sqrt n) (ct:code-summary)."""
    from math import isqrt
    K = isqrt(n - 1) + 1 if n > 1 else 1
    return build_installation(K)


def sigma_home(inst):
    """Sum over mediators of the x- and y-spans of {b} and its neighbours (place:certificate)."""
    total2 = 0
    for b in range(inst.B):
        group = [b] + list(inst.neighbors[b])
        xs = inst.x2[group]
        ys = inst.y2[group]
        total2 += int(xs.max() - xs.min() + ys.max() - ys.min())
    return total2  # doubled units; Sigma_home = total2 / 2
