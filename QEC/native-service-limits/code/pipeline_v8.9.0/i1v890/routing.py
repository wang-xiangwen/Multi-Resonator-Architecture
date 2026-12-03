"""Deterministic routing choices (ct:a2-proof "Fix the edge colors, permutation extensions,
and routing choices deterministically for this member").

The rules are ported unchanged from code/placement_checks/R3/check_r3_common.py
(konig_colour, regular_multigraph_matchings, odd_even_rounds, route_permutation)
so that the R3 archived toy counts are a field-by-field regression oracle.
Assertion statements of the original became explicit checks.
"""
from __future__ import annotations

from collections import defaultdict

from .canon import require


def konig_colour(edges):
    """Bipartite edge colouring with Delta colours by alternating-path flips."""
    degL, degR = defaultdict(int), defaultdict(int)
    for a, b in edges:
        degL[a] += 1
        degR[b] += 1
    D = max(list(degL.values()) + list(degR.values()))
    atL = defaultdict(dict)
    atR = defaultdict(dict)
    for a, b in edges:
        alpha = next(c for c in range(D) if c not in atL[a])
        beta = next(c for c in range(D) if c not in atR[b])
        if alpha not in atR[b]:
            atL[a][alpha] = b
            atR[b][alpha] = a
            continue
        path = []
        node, side, col = b, "R", alpha
        while True:
            nxt = atR[node].get(col) if side == "R" else atL[node].get(col)
            if nxt is None:
                break
            path.append((node, side, nxt, col))
            node, side = nxt, ("L" if side == "R" else "R")
            col = beta if col == alpha else alpha
        for node, side, nxt, col in path:
            if side == "R":
                del atR[node][col]
                del atL[nxt][col]
            else:
                del atL[node][col]
                del atR[nxt][col]
        for node, side, nxt, col in path:
            new = beta if col == alpha else alpha
            if side == "R":
                atR[node][new] = nxt
                atL[nxt][new] = node
            else:
                atL[node][new] = nxt
                atR[nxt][new] = node
        require(alpha not in atR[b] and alpha not in atL[a], "up:routing", "Konig flip failed")
        atL[a][alpha] = b
        atR[b][alpha] = a
    colour = {}
    for a in atL:
        for c, b in atL[a].items():
            colour[(a, b)] = c
    require(len(colour) == len(edges), "up:routing", "every Tanner edge receives one colour")
    return colour, D


def regular_multigraph_matchings(K, edges):
    remaining = list(edges)
    out = []
    for _ in range(K):
        adj = defaultdict(list)
        for k, (a, b, it) in enumerate(remaining):
            adj[a].append((b, k))
        matchR = {}

        def try_aug(a, seen):
            for b, k in adj[a]:
                if b in seen:
                    continue
                seen.add(b)
                if b not in matchR or try_aug(remaining[matchR[b]][0], seen):
                    matchR[b] = k
                    return True
            return False

        lefts = sorted(set(a for a, _, _ in remaining))
        for a in lefts:
            require(try_aug(a, set()), "ct:a2-proof", "K-regular multigraph has a perfect matching")
        ks = set(matchR.values())
        require(len(lefts) == K and len(ks) == K, "ct:a2-proof", "perfect matching size K")
        out.append([remaining[k][2] for k in sorted(ks)])
        remaining = [e for k, e in enumerate(remaining) if k not in ks]
    require(not remaining, "ct:a2-proof", "K matchings exhaust the multigraph")
    return out


def odd_even_rounds(targets):
    K = len(targets)
    t = list(targets)
    rounds = []
    for r in range(K):
        sw = []
        for p in range(r % 2, K - 1, 2):
            if t[p] > t[p + 1]:
                t[p], t[p + 1] = t[p + 1], t[p]
                sw.append(p)
        rounds.append(sw)
    require(t == sorted(t), "up:routing", "odd-even transposition sorts in K rounds")
    return rounds


def route_permutation(K, dest):
    """Three coarse-path blocks (columns, rows, columns); returns 3K rounds of coarse edges (A,B)."""
    items = [(s[0], dest[s][0], s) for s in dest]
    mats = regular_multigraph_matchings(K, items)
    phase1 = {}
    for r, matching in enumerate(mats, start=1):
        for s in matching:
            phase1[s] = (s[0], r)
    allrounds = []
    cur = {s: s for s in dest}

    def run_block(target_of, axis):
        rounds_all = [[] for _ in range(K)]
        lines = defaultdict(dict)
        for cid, site in cur.items():
            line = site[0] if axis == "col" else site[1]
            pos = site[1] if axis == "col" else site[0]
            tgt = target_of[cid]
            tl = tgt[0] if axis == "col" else tgt[1]
            require(tl == line, "ct:a2-proof", "path block preserves its line")
            lines[line][pos] = (cid, tgt[1] if axis == "col" else tgt[0])
        for line, posmap in lines.items():
            order = [posmap[p] for p in range(1, K + 1)]
            tg = [x[1] - 1 for x in order]
            rds = odd_even_rounds(tg)
            for r, sw in enumerate(rds):
                for p in sw:
                    A = (line, p + 1) if axis == "col" else (p + 1, line)
                    Bs = (line, p + 2) if axis == "col" else (p + 2, line)
                    rounds_all[r].append((A, Bs))
        for cid in cur:
            cur[cid] = target_of[cid]
        return rounds_all

    allrounds += run_block({cid: phase1[cid] for cid in cur}, "col")
    allrounds += run_block({cid: (dest[cid][0], cur[cid][1]) for cid in cur}, "row")
    allrounds += run_block({cid: dest[cid] for cid in cur}, "col")
    for cid in cur:
        require(cur[cid] == dest[cid], "ct:a2-proof", "routing reaches the destination permutation")
    return allrounds
