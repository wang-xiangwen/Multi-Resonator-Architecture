"""Build and check the two-slot schedule with exchanged helpers."""

from collections import Counter
from dataclasses import replace
from fractions import Fraction
from itertools import combinations, product

import native_fm1 as native
from choi import check_choi
from fm1_deadline import classify as stim_classify
from steady_check import Word


def replay(m, b, a, r):
    assert a <= m and 2*a <= b and r >= m > 0
    owner_end = 3*m + 7*b + a
    guest_end = owner_end - m
    reflect = owner_end + guest_end + r
    period = reflect + r - a
    _, first = native.calendar(m, b, a, r, groups=1)
    pair = first.copy()
    for event in first:
        if event.kind == "MX":
            continue
        swap = {6: 7, 7: 6, 8: 9, 9: 8}
        pair.append(native.Record(1, {"RETURN":"IN","IN":"RETURN"}.get(event.kind,event.kind),
                    tuple(swap.get(q,q) for q in event.qubits),
                    reflect-event.end, reflect-event.start, swap.get(event.mode,event.mode)))
    for h in native.HELPERS:
        start = max(e.end for e in pair if e.group == 1 and h in e.qubits)
        pair.append(native.Record(1, "MX", (h,), start, start+r, None))
    events = sorted((replace(e, group=2*k+e.group, start=e.start+k*period, end=e.end+k*period)
                     for k in range(3) for e in pair), key=lambda e:(e.end,e.start,e.group,e.qubits))
    cuts = {}
    for g in range(6):
        body = [e for e in events if e.group == g and e.kind != "MX"]
        cuts[g] = min(e.start for e in body), max(e.end for e in body)
        for e in (x for x in body if x.kind == "CZ"):
            held = set()
            for h in native.HELPERS:
                enter, = [x for x in body if x.kind == "IN" and x.qubits==(h,)]
                leave, = [x for x in body if x.kind == "RETURN" and x.qubits==(h,)]
                if enter.end <= e.start and e.end <= leave.start:
                    held.add(h)
            assert held & set(e.qubits) == {e.qubits[0]} and e.mode == e.qubits[0]+2
    assert all(cuts[g][1] <= cuts[g+1][0] for g in range(5))
    for u,v in combinations(events,2):
        if u.resources & v.resources:
            assert u.end <= v.start or v.end <= u.start
    fm1 = []
    for g in (2,3):
        deadline = max(e.end for e in events if e.group==g+1 and e.kind=="MX")
        prefix = [e for e in events if e.end<=deadline]
        extra = [e for e in prefix if e.group>=g+2]
        assert all(e.kind=="IN" for e in extra)
        counts = Counter()
        for e in (e for e in prefix if e.group==g):
            for fault in product(native.PAULIS, repeat=len(e.qubits)):
                if any(p != native.PAULIS[0] for p in fault):
                    counts[native.classify(native.propagate(prefix,e,fault),g)] += 1
            if e.kind=="MX":
                counts[native.classify(native.propagate(prefix,e,flip=True),g)] += 1
        assert sum(counts.values())==251 and not counts["unsafe"], (g,counts)
        fm1.append(dict(slot=g%2, deadline=str(deadline), later_IN=len(extra), classes=dict(counts)))
    startup = Counter()
    deadline = max(e.end for e in events if e.group==1 and e.kind=="MX")
    prefix = [e for e in events if e.end<=deadline]
    for h in native.HELPERS:
        prep = native.Record(-1, "RX", (h,), -1, 0, None)
        for fault in native.PAULIS[1:]:
            startup[native.classify(native.propagate([prep,*prefix],prep,(fault,)),0)] += 1
    assert startup=={"current":4,"harmless":2}
    labels = {6:"A",7:"B",8:"mA",9:"mB"}
    records = [dict(kind="RET" if e.kind=="RETURN" else e.kind,
                    qubits=tuple(labels.get(q,q) for q in e.qubits),mode=labels.get(e.mode),
                    group=e.group, start=e.start, dur=e.end-e.start,
                    name=(("u" if e.qubits==(6,) else "v")+str(e.group)) if e.kind=="MX" else None)
               for e in pair]
    decoder = [(axis+str(g),[(raw+str(1-g),g-1),(raw+str(g),0)])
               for g in (0,1) for axis,raw in (("z","uv"[g]),("x","vu"[g]))]
    w = Word(6,["A","B"],["mA","mB"],records,period,decoder,startup=[("RX","A"),("RX","B")])
    w.G = 2
    choi = check_choi(w)
    for g in (0,1):
        independent = stim_classify(w,rounds=6,k0=2,group=g)
        assert independent["unsafe"]==0 and independent["total"]==251
        assert +Counter(independent["classes"])==Counter(fm1[g]["classes"])
    result = dict(prices=list(map(str,(m,b,a,r))),superperiod=str(period),mean=str(period/2),
                  ns=float(period/2),cuts=[[str(x) for x in cuts[g]] for g in range(2)],
                  fm1=fm1,startup=dict(startup),choi=choi)
    if (m,b,a,r) == tuple(map(Fraction,("89.33","90.67","40","800"))):
        def tick(t):
            assert (100*t).denominator == 1
            return int(100*t)
        result["device_calendar"] = {
            "unit_ns": "1/100", "superperiod_ticks": tick(period),
            "columns": ["group","kind","operands","mode","start_tick","end_tick","raw"],
            "records": [[e["group"],e["kind"],e["qubits"],e["mode"],tick(e["start"]),
                         tick(e["start"]+e["dur"]),e["name"]]
                        for e in sorted(records,key=lambda e:(e["start"],e["group"],e["kind"]))]}
    return result
