"""Shared builders for the R3 finite corroboration scripts.

Nothing here enters a proof.  The builders follow the frozen v8.8.1 text:
installation  hardware_geometry.tex l.31-58 (centres, edges, collar),
slots/ports   compiler_proofs.tex l.94-111 and canonical_instance.tex l.62-69,
macros        compiler_proofs.tex l.14-142,
routing       compiler_proofs.tex l.144-183,
family        R1 PROOF.md Def. 1-3 (gadget expansion of a (3,8) seed).
"""
import itertools, random
from collections import defaultdict

TYPE_RANK = {"u": 0, "v": 1, "S": 2, "E": 3, "N": 4, "W": 5}


# --------------------------------------------------------------------------
# installation with s = 6 (one carrier homed at each endpoint of every edge)
# --------------------------------------------------------------------------
def build_installation(K):
    centres = {}
    for i in range(1, K + 1):
        for j in range(1, K + 1):
            centres[("u", i, j)] = (4 * i + 0.5, 4 * j + 0.5)
            centres[("v", i, j)] = (4 * i - 0.5, 4 * j - 0.5)
    for i in range(1, K + 1):
        centres[("S", i)] = (4 * i, 2)
        centres[("N", i)] = (4 * i, 4 * K + 2)
    for j in range(1, K + 1):
        centres[("E", j)] = (4 * K + 2, 4 * j)
        centres[("W", j)] = (2, 4 * j)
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
    cyc = [("S", i) for i in range(1, K + 1)] + [("E", j) for j in range(1, K + 1)] \
        + [("N", i) for i in range(K, 0, -1)] + [("W", j) for j in range(K, 0, -1)]
    for a, b in zip(cyc, cyc[1:] + cyc[:1]):
        edges.append((a, b))
    # simple, cubic
    es = set(frozenset(e) for e in edges)
    assert len(es) == len(edges)
    deg = defaultdict(int)
    for a, b in edges:
        deg[a] += 1
        deg[b] += 1
    assert set(deg) == set(centres) and all(d == 3 for d in deg.values())
    B = len(centres)
    assert B == 2 * K * K + 4 * K
    # carriers: (edge index, home endpoint)
    carriers = []
    incid = {}
    home = {}
    for ei, (a, b) in enumerate(edges):
        for hm, other in ((a, b), (b, a)):
            c = ("c", ei, hm)
            carriers.append(c)
            incid[c] = (a, b)
            home[c] = (hm, other)
    N = len(carriers)
    assert N == 6 * (K * K + 2 * K)

    def ckey(z):
        x, y = centres[z]
        return (x, y, TYPE_RANK[z[0]], z[1:])

    order = sorted(carriers, key=lambda c: (ckey(home[c][0]), ckey(home[c][1])))
    # reserved ports
    eidx = {frozenset(e): k for k, e in enumerate(edges)}
    p_port = {}
    c_port = {}
    for i in range(1, K + 1):
        for j in range(1, K + 1):
            ei = eidx[frozenset((("u", i, j), ("v", i, j)))]
            p_port[(i, j)] = ("c", ei, ("u", i, j))
    for i in range(1, K + 1):
        for j in range(1, K + 1):
            if i < K:
                ei = eidx[frozenset((("u", i, j), ("v", i + 1, j)))]
                c_port[((i, j), (i + 1, j))] = ("c", ei, ("v", i + 1, j))
            if j < K:
                ei = eidx[frozenset((("u", i, j), ("v", i, j + 1)))]
                c_port[((i, j), (i, j + 1))] = ("c", ei, ("v", i, j + 1))
    reserved = set(p_port.values()) | set(c_port.values())
    top, bot = {}, {}
    for c in order:
        if c in reserved:
            continue
        hm = home[c][0]
        if hm[0] == "u" and (hm[1], hm[2]) not in top:
            top[(hm[1], hm[2])] = c
        if hm[0] == "v" and (hm[1], hm[2]) not in bot:
            bot[(hm[1], hm[2])] = c
    assert len(top) == K * K and len(bot) == K * K
    assert not (set(top.values()) & set(bot.values()))
    assert not ((set(top.values()) | set(bot.values())) & reserved)
    return dict(K=K, B=B, N=N, centres=centres, edges=edges, carriers=carriers,
                incid=incid, home=home, p=p_port, ce=c_port, top=top, bot=bot)


# --------------------------------------------------------------------------
# codes: R1 gadget expansion of a (3,8) seed, and small toy matrices
# --------------------------------------------------------------------------
def gadget_expand(H0):
    """R1 Definition 2.  H0: list of rows (each a sorted list of column
    indices), every row of length 8, every column of degree 3."""
    l0 = 1 + max(max(r) for r in H0)
    h0 = len(H0)
    cols = [("x", i) for i in range(l0)]
    rows = []
    for c, nb in enumerate(H0):
        nb = sorted(nb)
        assert len(nb) == 8
        ys = [("y", c, p) for p in range(8)]
        ts = [("t", c, k) for k in range(5)]
        cols += ys + ts
        for p in range(8):
            rows.append([("x", nb[p]), ys[p]])
        rows.append([ys[0], ys[1], ts[0]])
        for k in range(1, 5):
            rows.append([ts[k - 1], ys[k + 1], ts[k]])
        rows.append([ts[4], ys[6], ys[7]])
    ci = {c: k for k, c in enumerate(cols)}
    Hrows = [sorted(ci[x] for x in r) for r in rows]
    ell, h = len(cols), len(rows)
    assert ell * 8 == 47 * l0 and h * 8 == 42 * l0
    return Hrows, ell


def random_38_seed(l0, rng):
    """configuration-model (3,8) biregular simple seed (rejection sampling)."""
    h0 = 3 * l0 // 8
    while True:
        stubs = [i for i in range(l0) for _ in range(3)]
        rng.shuffle(stubs)
        rows = [stubs[8 * c:8 * c + 8] for c in range(h0)]
        if all(len(set(r)) == 8 for r in rows):
            return [sorted(r) for r in rows]


def toy_matrix(h, ell, rng, maxrow=3, maxcol=3):
    """random binary h x ell matrix, row/col weights in [1,3], no zero row/col."""
    while True:
        rows = [set() for _ in range(h)]
        colw = [0] * ell
        ok = True
        for r in range(h):
            k = rng.randint(2, maxrow)
            cand = [c for c in range(ell) if colw[c] < maxcol]
            if len(cand) < k:
                ok = False
                break
            for c in rng.sample(cand, k):
                rows[r].add(c)
                colw[c] += 1
        if ok and all(w >= 1 for w in colw):
            return [sorted(r) for r in rows]


def hgp(Hrows, ell):
    """complete unsigned self-HGP lists (hgp.tex (C1)); DATA order VV(i,j)
    lex then CC(u,v) lex; X rows (u,j) lex then Z rows (i,v) lex."""
    h = len(Hrows)
    colnb = [[] for _ in range(ell)]
    for u, r in enumerate(Hrows):
        for i in r:
            colnb[i].append(u)
    data = [("VV", i, j) for i in range(ell) for j in range(ell)] + \
           [("CC", u, v) for u in range(h) for v in range(h)]
    didx = {d: k for k, d in enumerate(data)}
    X = []
    for u in range(h):
        for j in range(ell):
            s = [didx[("VV", i, j)] for i in Hrows[u]] + [didx[("CC", u, v)] for v in colnb[j]]
            X.append((("X", u, j), sorted(s)))
    Z = []
    for i in range(ell):
        for v in range(h):
            s = [didx[("VV", i, j)] for j in Hrows[v]] + [didx[("CC", u, v)] for u in colnb[i]]
            Z.append((("Z", i, v), sorted(s)))
    return data, X, Z


# --------------------------------------------------------------------------
# bipartite edge colouring with Delta colours (Konig), alternating paths
# --------------------------------------------------------------------------
def konig_colour(edges):
    """edges: list of (left, right).  Returns colour per edge, colours < Delta."""
    degL, degR = defaultdict(int), defaultdict(int)
    for a, b in edges:
        degL[a] += 1
        degR[b] += 1
    D = max(list(degL.values()) + list(degR.values()))
    atL = defaultdict(dict)   # left -> colour -> right
    atR = defaultdict(dict)   # right -> colour -> left
    for a, b in edges:
        alpha = next(c for c in range(D) if c not in atL[a])
        beta = next(c for c in range(D) if c not in atR[b])
        if alpha not in atR[b]:
            atL[a][alpha] = b
            atR[b][alpha] = a
            continue
        # flip alpha/beta path starting at b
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
        assert alpha not in atR[b] and alpha not in atL[a]
        atL[a][alpha] = b
        atR[b][alpha] = a
    colour = {}
    for a in atL:
        for c, b in atL[a].items():
            colour[(a, b)] = c
    assert len(colour) == len(edges)
    return colour, D


def regular_multigraph_matchings(K, edges):
    """edges: list of (left col, right col, item); K-regular bipartite
    multigraph on [K] x [K].  Returns K perfect matchings (lists of items)."""
    remaining = list(edges)
    out = []
    for r in range(K):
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
            assert try_aug(a, set())
        ks = set(matchR.values())
        assert len(lefts) == K and len(ks) == K
        out.append([remaining[k][2] for k in sorted(ks)])
        remaining = [e for k, e in enumerate(remaining) if k not in ks]
    assert not remaining
    return out


def odd_even_rounds(targets):
    """targets: list of target positions (a permutation of 0..K-1) along a
    path.  Returns list of K rounds, each a list of left positions p that swap
    (p, p+1), and checks sortedness."""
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
    assert t == sorted(t)
    return rounds


def route_permutation(K, dest):
    """dest: dict site -> destination site (a permutation of [1..K]^2).
    Three blocks: columns (vary j), rows (vary i), columns.  Returns list of
    3*K rounds; each round is a list of positive coarse edges (A, B)."""
    # phase-1 assignment by Konig on source column -> destination column
    items = [((s[0], dest[s][0], s)) for s in dest]
    mats = regular_multigraph_matchings(K, items)
    phase1 = {}
    for r, M in enumerate(mats, start=1):
        for s in M:
            phase1[s] = (s[0], r)
    allrounds = []
    cur = {s: s for s in dest}            # content id (= original site) -> current site

    def run_block(target_of, axis):
        # target_of: content -> target site in this block (same line)
        rounds_all = [[] for _ in range(K)]
        lines = defaultdict(dict)
        for cid, site in cur.items():
            line = site[0] if axis == "col" else site[1]
            pos = site[1] if axis == "col" else site[0]
            tgt = target_of[cid]
            tl = tgt[0] if axis == "col" else tgt[1]
            assert tl == line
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
        assert cur[cid] == dest[cid]
    return allrounds
