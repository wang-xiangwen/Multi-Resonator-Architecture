"""Deadline-aware single-fault classification (FM1) for steady words.

Each single fault of an absolute source group a is propagated exactly as a
Pauli frame through the noiseless circuit (Clifford conjugation; an X-basis
read flips its record iff the frame anticommutes with X; a PX/RX replacement
clears the frame on its carrier).  The actual deadline of group a is
    d_a = max{ end time of a raw written by absolute group a+1 }.
Classes (all faults are enumerated, so the denominator is explicit):
  current / next : a decoded label of group a / a+1 flips, and every record of
                   that label completes no later than d_a;
  harmless       : no label completed by d_a flips, and the frame at d_a lies in
                   +-Stab of the noiseless state at d_a (compatible memory);
  late           : not detected by d_a, frame not trivial at d_a, detected later;
  bad            : not detected by d_a, frame not trivial at d_a, never detected,
                   flips an encoded observable;
  incompatible   : not detected by d_a, frame not trivial at d_a, later neither
                   detected nor logical (e.g. erased by a PX completing after d_a).
Only current/next/harmless are safe.  Alternatives per record: 3 Paulis after a
one-carrier record (IN, RET, H, S, PX), 15 after a CZ, and for MX the 3
post-read Paulis plus the record flip.

Library: from fm1_deadline import classify"""
import stim
from steady_check import _ordered_events, _logicals

P1 = ['X', 'Y', 'Z']
P2 = [a + b for a in 'IXYZ' for b in 'IXYZ' if a + b != 'II']


def _ops(w, rounds):
    """Noiseless FM1 circuit as an ordered op list with completion times."""
    n = w.n
    H = len(w.helpers)
    G = getattr(w, 'G', 1)
    ref0 = n + H
    nref = n - 2
    nq = ref0 + nref
    lx, lz = _logicals(n)
    ops = []          # dict(t, gate, q, kind, a, rec)
    init = ['*'.join(f'X{q}' for q in range(n)), '*'.join(f'Z{q}' for q in range(n))]
    for j in range(nref):
        init.append('*'.join([f'X{q}' for q in lx[j]] + [f'X{ref0 + j}']))
        init.append('*'.join([f'Z{q}' for q in lz[j]] + [f'Z{ref0 + j}']))
    pre = stim.Circuit('MPP ' + ' '.join(init))
    for kind, q in w.startup:
        pre.append(kind, [w.qidx(q)])
    meas_t = []       # end time of each MX record (index = record order)
    rec_index = {}
    mx_group_end = {}
    for (e, s, k, i, r) in _ordered_events(w, rounds):
        a = k * G + r['group']
        q = [w.qidx(x) for x in r['qubits']]
        kind = r['kind']
        op = dict(t=e, kind=kind, q=q, a=a, rec=None)
        if kind == 'MX':
            op['rec'] = len(meas_t)
            rec_index[(r['name'], k)] = len(meas_t)
            meas_t.append(e)
            mx_group_end[a] = max(mx_group_end.get(a, -1e18), e)
        ops.append(op)
    dets = []
    for k in range(rounds):
        for lab, terms in w.decoder:
            idx, ok = [], True
            for (rn, off) in terms:
                kk = k + off
                if kk < 0:
                    continue
                if (rn, kk) not in rec_index:
                    ok = False
                    break
                idx.append(rec_index[(rn, kk)])
            g = int(lab[1:]) if len(lab) > 1 else 0
            if ok and idx:
                dets.append(dict(a=k * G + g, lab=lab, idx=idx, t=max(meas_t[x] for x in idx)))
    fin = init      # final ideal MPP: S_X, S_Z (residual) and logical (x) ref
    return dict(ops=ops, pre=pre, dets=dets, nq=nq, mx_group_end=mx_group_end, fin=fin, G=G)


def _snapshot(model, d):
    sim = stim.TableauSimulator()
    sim.do(model['pre'])
    for op in model['ops']:
        if op['t'] > d + 1e-9:
            break
        _do(sim, op)
    return sim.canonical_stabilizers()


def _do(sim, op):
    k, q = op['kind'], op['q']
    if k == 'CZ':
        sim.cz(q[0], q[1])
    elif k == 'H':
        sim.h(q[0])
    elif k == 'S':
        sim.s(q[0])
    elif k == 'MX':
        sim.do(stim.Circuit(f'MX {q[0]}'))
    elif k == 'PX':
        sim.do(stim.Circuit(f'RX {q[0]}'))
    # IN / RET: identity on the logical level


def _px(nq, q, p):
    s = stim.PauliString(nq)
    s[q] = p
    return s


def classify(w, rounds=6, k0=2, group=0, return_examples=4):
    model = _ops(w, rounds)
    ops, dets, nq, G = model['ops'], model['dets'], model['nq'], model['G']
    a0 = k0 * G + group
    if a0 + 1 not in model['mx_group_end']:
        raise ValueError('horizon too short for the next pair')
    d = model['mx_group_end'][a0 + 1]
    stab = _snapshot(model, d)
    fin_ps = [_mpp_ps(s, nq) for s in model['fin']]
    cls = dict(current=0, next=0, harmless=0, late=0, bad=0, incompatible=0)
    examples = []
    total = 0
    for pos, op in enumerate(ops):
        if op['a'] != a0:
            continue
        alts = []
        if op['kind'] == 'CZ':
            for p in P2:
                F = stim.PauliString(nq)
                F[op['q'][0]] = p[0]
                F[op['q'][1]] = p[1]
                alts.append((F, None, p))
        else:
            for p in P1:
                alts.append((_px(nq, op['q'][0], p), None, p))
            if op['kind'] == 'MX':
                alts.append((stim.PauliString(nq), op['rec'], 'flip'))
        for (F, flip_rec, lab) in alts:
            total += 1
            flips = set()
            if flip_rec is not None:
                flips.add(flip_rec)
            F_at_d = None
            if op['t'] > d + 1e-9:
                raise ValueError('fault after its own deadline')
            for nxt in ops[pos + 1:]:
                if F_at_d is None and nxt['t'] > d + 1e-9:
                    F_at_d = F.copy()
                k, q = nxt['kind'], nxt['q']
                if k == 'CZ':
                    F = F.after(stim.CircuitInstruction('CZ', q))
                elif k in ('H', 'S'):
                    F = F.after(stim.CircuitInstruction(k, q))
                elif k == 'MX':
                    if F[q[0]] in (2, 3):
                        flips.add(nxt['rec'])
                elif k == 'PX':
                    F[q[0]] = 0
            if F_at_d is None:
                F_at_d = F.copy()
            det_hits = [dd for dd in dets if len(flips.intersection(dd['idx'])) % 2 == 1]
            early = [dd for dd in det_hits if dd['t'] <= d + 1e-9]
            trivial = all(F_at_d.commutes(s) for s in stab)
            if early:
                first = min(early, key=lambda dd: (dd['a'], dd['t']))
                c = 'current' if first['a'] == a0 else ('next' if first['a'] == a0 + 1 else 'current')
            elif trivial:
                c = 'harmless'
            else:
                resid = [not F.commutes(fp) for fp in fin_ps[:2]]
                logical = any(not F.commutes(fp) for fp in fin_ps[2:])
                if det_hits or any(resid):
                    c = 'late'
                elif logical:
                    c = 'bad'
                else:
                    c = 'incompatible'
                if len(examples) < return_examples:
                    examples.append(dict(cls=c, kind=op['kind'], qubits=op['q'], t_end=op['t'], pauli=lab,
                                         deadline=d, frame_at_deadline=str(F_at_d)))
            cls[c] += 1
    return dict(group=a0, deadline=d, total=total, classes=cls, unsafe=cls['late'] + cls['bad'] + cls['incompatible'],
                examples=examples)


def _mpp_ps(s, nq):
    F = stim.PauliString(nq)
    for t in s.split('*'):
        F[int(t[1:])] = t[0]
    return F
