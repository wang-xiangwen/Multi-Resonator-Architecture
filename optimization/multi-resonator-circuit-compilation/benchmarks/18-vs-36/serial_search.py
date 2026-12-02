"""Exact shortest-path check for a serialized benchmark corner (H and mediated CZ)."""
import argparse
import heapq
from functools import lru_cache
from itertools import product
import json
from prepare import HERE, write
from run import (Fraction, GateOp, Layer, Load, Unload, PhysicalQubitId, ResonatorId, Restrictions,
                 Schedule, checked_metrics, result, restore, restore_context)


def certify(case,cell):
    meta=json.loads((HERE/"inputs"/(case+".json")).read_bytes())
    ctx=restore_context(meta["context"]); v=ctx.precedence_view
    rho=restore(meta["prescription"]);fixed=dict(rho)
    weight=Fraction(meta["weight"]); a,b=weight.numerator,weight.denominator
    rule=Restrictions(True,False,rho if cell=="00" else None)
    gates=list(v.emission_order());n=len(gates)
    ids={g.value:g for g in gates}
    assert set(ids)==set(range(n))
    pred=[sum(1<<p.value for p in v.direct_predecessors(ids[g])) for g in range(n)]
    qs=[tuple(q.value for q in v.support(ids[g])) for g in range(n)]
    czs=[g for g in range(n) if len(qs[g])==2]
    singles=[g for g in range(n) if len(qs[g])==1]
    pairs=sorted({(q,r.value) for g in czs for q in qs[g]
                  for r in ((fixed[ids[g]],) if cell=="00" else v.resolver_set(ids[g]))})
    options={g:[i for i,(q,r) in enumerate(pairs) if q in qs[g] and
                r in [z.value for z in ((fixed[ids[g]],) if cell=="00" else v.resolver_set(ids[g]))]] for g in czs}
    serve=[sum(1<<g for g in czs if i in options[g]) for i in range(len(pairs))]
    czmask=sum(1<<g for g in czs); full=(1<<n)-1; start=(0,-1,False)
    @lru_cache(None)
    def cover(mask):
        if not mask:return 0
        g=(mask & -mask).bit_length()-1
        return 1+min(cover(mask & ~serve[i]) for i in options[g])
    def estimate(done,slot):
        left=czmask & ~done
        moves=(slot>=0)+2*cover(left if slot<0 else left & ~serve[slot])
        return moves*b + (left.bit_count()+moves)*a
    @lru_cache(None)
    def ready(done):
        usable=[g for g in range(n) if not done>>g&1 and pred[g]&done==pred[g]]
        return tuple(g for g in usable if len(qs[g])==1), tuple(g for g in usable if len(qs[g])==2)
    key="A1" if cell=="00" else "choice"
    record=json.loads((HERE/"records"/(case+".json")).read_bytes())["settings"][key]
    old=restore(record["witness"]);m,d=checked_metrics(ctx,old,rule)
    limit=int((m+weight*d)*b)
    best={start:0}; parents={};queue=[(estimate(0,-1),0,start)]
    visits=0
    while queue:
        _,cost,state=heapq.heappop(queue)
        if cost!=best[state]:continue
        visits+=1
        done,slot,used=state
        if done==full and slot<0:break
        hs,cz=ready(done)
        blocked=frozenset() if slot<0 else frozenset([pairs[slot][0]])
        # In a serialized layer there is at most one bus action plus compatible H gates.
        actions=[(None,slot,used,0,blocked,0)]
        if slot<0:
            for i,(q,r) in enumerate(pairs):
                if serve[i]&~done:
                    actions.append((("load",i),i,False,0,{q},1))
        else:
            if used:actions.append((("unload",slot),-1,False,0,blocked,1))
            for g in cz:
                if slot in options[g]:
                    actions.append((("cz",g),slot,True,1<<g,set(qs[g]),0))
        for bus,ns,nu,mask,unavailable,moves in actions:
            by_q={}
            for h in hs:
                q=qs[h][0]
                if q not in unavailable:by_q.setdefault(q,[None]).append(h)
            for pick in product(*by_q.values()):
                hh=tuple(g for g in pick if g is not None)
                if bus is None and not hh:continue
                nxt=(done|mask|sum(1<<g for g in hh),ns,nu);nc=cost+a+b*moves
                if nc>=best.get(nxt,limit+1):continue
                priority=nc+estimate(nxt[0],nxt[1])
                if priority>limit:continue
                best[nxt]=nc; parents[nxt]=(state,bus,hh)
                heapq.heappush(queue,(priority,nc,nxt))
    else:raise RuntimeError("Upper-bound witness was not reachable")
    layers=[]
    while state!=start:
        state,bus,hs=parents[state];ops=[GateOp(ids[g]) for g in hs]
        if bus:
            kind,i=bus
            if kind=="cz":ops.append(GateOp(ids[i]))
            else:
                q,r=pairs[i];ops.append((Load if kind=="load" else Unload)(PhysicalQubitId(q),ResonatorId(r)))
        layers.append(Layer(ops))
    witness=Schedule(reversed(layers))
    m,d=checked_metrics(ctx,witness,rule);opt=Fraction(cost,b)
    assert m+weight*d==opt and d<=v.t_safe
    data=result((opt,"shortest path",witness,(m,d)),opt,"serialized shortest path",
                {"popped_states":visits,"reached_states":len(best),"initial_upper":str(Fraction(limit,b)),
                 "dag":meta["small"]["dag"],"cell":cell})
    write(HERE/"serial"/f"{case}_{cell}.json",data)
    print(case,cell,m,d,opt,visits,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("case");p.add_argument("cell",choices=("00","10"))
    args=p.parse_args();certify(args.case,args.cell)
