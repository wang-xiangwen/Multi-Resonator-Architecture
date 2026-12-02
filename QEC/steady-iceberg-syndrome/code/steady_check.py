"""Calendar representation, resource checks and event ordering."""

EPS = 1e-9


class Word:
    def __init__(self, n, helpers, modes, records, period, decoder, startup=None,
                 data_frame_note=''):
        self.n = n
        self.helpers = list(helpers)          # helper names
        self.modes = list(modes)
        self.records = records                # list of dicts
        self.P = period
        self.decoder = decoder                # list of (label, [(read, offset), ...])
        self.startup = startup or []          # list of (kind, qubit) applied before round 0
        self.note = data_frame_note

    # qubit indices: data 0..n-1, helpers n.., refs after
    def qidx(self, name):
        if isinstance(name, int):
            return name
        return self.n + self.helpers.index(name)


def legality(w, rounds=4):
    errs = []
    ev = []
    for k in range(rounds):
        for r in w.records:
            s = r['start'] + k * w.P
            e = s + r['dur']
            ev.append((s, e, k, r))
    # per carrier and per mode footprints
    by_res = {}
    for s, e, k, r in ev:
        res = [('q', q) for q in r['qubits']]
        if r['mode'] is not None:
            res.append(('m', r['mode']))
        for x in res:
            by_res.setdefault(x, []).append((s, e, k, r['kind'], r['qubits']))
    for x, lst in by_res.items():
        lst.sort()
        for a, b in zip(lst, lst[1:]):
            if b[0] < a[1] - EPS:
                errs.append(f'overlap on {x}: {a} vs {b}')
    # residence intervals: IN..RET per helper/mode, held owner does only owned CZs
    for k in range(rounds):
        for h in w.helpers + list(range(w.n)):
            seq = sorted([(r['start'] + k * w.P, r) for r in w.records
                          if r['kind'] in ('IN', 'RET') and r['qubits'][0] == h], key=lambda t: t[0])
            for (s1, r1), (s2, r2) in zip(seq[::2], seq[1::2]):
                if r1['kind'] != 'IN' or r2['kind'] != 'RET' or r1['mode'] != r2['mode']:
                    errs.append(f'bad IN/RET pairing for {h} round {k}')
                    continue
                lo, hi = s1 + r1['dur'], s2
                for s, e, kk, r in ev:
                    if h in r['qubits'] and r is not r1 and r is not r2:
                        if s < hi - EPS and e > lo + EPS:
                            if not (r['kind'] == 'CZ' and r['qubits'][0] == h and r['mode'] == r1['mode']):
                                errs.append(f'held {h} used by {r["kind"]}{r["qubits"]} at [{s},{e})')
    # every CZ: owner held in that mode, guest local
    held = {}
    for k in range(rounds):
        for h in w.helpers + list(range(w.n)):
            seq = sorted([(r['start'] + k * w.P, r) for r in w.records
                          if r['kind'] in ('IN', 'RET') and r['qubits'][0] == h], key=lambda t: t[0])
            for (s1, r1), (s2, r2) in zip(seq[::2], seq[1::2]):
                held.setdefault(h, []).append((s1 + r1['dur'], s2, r1['mode'], s1, s2 + r2['dur']))
    for s, e, k, r in ev:
        if r['kind'] != 'CZ':
            continue
        o, g = r['qubits']
        ok = any(lo - EPS <= s and e <= hi + EPS and m == r['mode'] for lo, hi, m, _, _ in held.get(o, []))
        if not ok:
            errs.append(f'CZ owner {o} not held in {r["mode"]} at [{s},{e})')
        bad = any(S < e - EPS and s < E - EPS for _, _, _, S, E in held.get(g, []))
        if bad:
            errs.append(f'CZ guest {g} not local at [{s},{e})')
    # cuts: for each round k, the cut is the end of its last data/mode record;
    # next round's non-helper-local records must start at or after it
    cuts = []
    for k in range(rounds):
        own = [(r['start'] + k * w.P + r['dur'], r) for r in w.records
               if not (r['kind'] in ('MX', 'PX', 'H') and r['qubits'][0] in w.helpers)]
        c = max(t for t, _ in own)
        cuts.append(c)
        if k + 1 < rounds:
            nxt = [r['start'] + (k + 1) * w.P for r in w.records
                   if not (r['kind'] in ('MX', 'PX', 'H') and r['qubits'][0] in w.helpers)]
            if min(nxt) < c - EPS:
                errs.append(f'no cut between rounds {k},{k+1}: next starts {min(nxt)} < cut {c}')
    return errs, cuts


def _logicals(n):
    lx = [[0, j] for j in range(1, n - 1)]          # X_0 X_j
    lz = [[j, n - 1] for j in range(1, n - 1)]      # Z_j Z_{n-1}
    return lx, lz


def _ordered_events(w, rounds):
    ev = []
    for k in range(rounds):
        for i, r in enumerate(w.records):
            s = r['start'] + k * w.P
            ev.append((s + r['dur'], s, k, i, r))
    ev.sort(key=lambda t: (t[0], t[1], t[2], t[3]))
    return ev
