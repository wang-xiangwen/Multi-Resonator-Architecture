"""Solve/replay the 18-site matrix. Each paired input checkpoints after every setting."""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from fractions import Fraction
from functools import lru_cache
import json
from pathlib import Path
from prepare import HERE, write
from solve_fixed import (Schedule, Restrictions, OptimisationRequest, SolverSettings, build_model,
                         build_objective, checked_metrics, install_hint, min_vertex_cover,
                         post_prescription, restore, restore_context, snapshot, solve)
from trace_paths import reversals
from mrdc.model_instance import GateOp, Layer, Load, Unload, PhysicalQubitId, ResonatorId
from mrdc.restrictions import build_restricted_seed, post_serialisation
from mrdc.restriction_spec import spec_for
from mrdc.solver import CutPlan, post_all


def residents_needed(ctx, fixed):
    """Minimum cover of routed CZs by eligible (operand, resonator) residencies."""
    masks = defaultdict(int)
    options = []
    for i, gate in enumerate(ctx.precedence_view.mediated_gates()):
        qs = ctx.precedence_view.support(gate)
        rs = ctx.precedence_view.resolver_set(gate) if fixed is None else (fixed[gate],)
        choices = tuple((q.value,r.value) for r in rs for q in qs)
        options.append(choices)
        for pair in choices:
            masks[pair] |= 1 << i
    @lru_cache(None)
    def cover(left):
        if not left:
            return ()
        i = min((i for i in range(len(options)) if left & (1<<i)), key=lambda i:len(options[i]))
        return min(((qr,)+cover(left & ~masks[qr]) for qr in options[i]),key=lambda a:(len(a),a))
    return cover((1<<len(options))-1), masks


def serial_cover_seed(ctx, cover, masks):
    if ctx.precedence_view.g1:
        return None
    gates = ctx.precedence_view.mediated_gates()
    emitted = set()
    layers = []
    for q,r in cover:
        qr = PhysicalQubitId(q),ResonatorId(r)
        layers.append(Layer((Load(*qr),)))
        for i,gate in enumerate(gates):
            if masks[q,r] & (1<<i) and gate not in emitted:
                layers.append(Layer((GateOp(gate),)))
                emitted.add(gate)
        layers.append(Layer((Unload(*qr),)))
    return Schedule(layers)


def run_cell(ctx,prescription,weight,cell,hints,limit,previous=None,cert=None):
    serial = cell in ("00","10")
    fixed = cell in ("00","01")
    rule = Restrictions(serial,False,prescription if fixed else None)
    view = ctx.precedence_view
    has_map = dict(prescription) if fixed else None
    cover, masks = residents_needed(ctx,has_map)
    floor = 2*len(cover)
    candidates = []
    def add(label,w):
        if w is not None:
            m = checked_metrics(ctx,w,rule)
            if m is not None:
                candidates.append((m[0]+weight*m[1],label,w,m))
    add("previous",previous)
    if candidates and cert is not None and candidates[0][0]==cert:
        return result(candidates[0],cert,"carried",{})
    for label,w in hints:
        add(label,w)
    add("serial-cover",serial_cover_seed(ctx,cover,masks))
    upper,label,seed,metrics=min(candidates,key=lambda x:(x[0],x[1]))
    prior=(upper,label,seed,metrics)
    forced=defaultdict(list)
    for gate,r in prescription:
        if fixed or len(view.resolver_set(gate))==1:
            forced[r.value].append({q.value for q in view.support(gate)})
    per_res={r:len(pairs)+2*min_vertex_cover(pairs) for r,pairs in forced.items()}
    depth_lb=max(1,*per_res.values()) if per_res else 1
    if serial:
        depth_lb=max(depth_lb,view.g2+floor)
    lower=floor+weight*depth_lb
    assert lower<=upper
    if lower==upper and cell!="11" and (previous is None or previous==seed):
        return result(prior,lower,"cover and layer bound",{"move_floor":floor,"depth_floor":depth_lb})
    horizon=min(view.t_safe,(upper-floor)//weight)
    model=build_model(ctx,horizon=horizon)
    post_all(model,plan=CutPlan(True,True,True),precedence_view=view,m_lb=floor)
    if serial:
        post_serialisation(model)
        model.handle.add(model.depth_all_expr()>=view.g2+model.move_count_expr())
    if fixed:
        post_prescription(model,prescription)
    model.handle.add(model.move_count_expr()>=floor)
    model.handle.add(model.depth_all_expr()>=depth_lb)
    # A residency that cannot mediate any gate can be removed without increasing depth.
    for qr in model.incidence:
        if qr not in masks:
            for t in range(horizon):
                model.handle.add(model.load(*qr,t)==0)
    # Equal CZs with identical boundary constraints can be named in ascending ID order.
    classes=defaultdict(list)
    for g in view.mediated_gates():
        key=(tuple(q.value for q in view.support(g)),tuple(i.value for i in view.direct_predecessors(g)),
             tuple(i.value for i in view.direct_successors(g)),has_map[g].value if fixed else None)
        classes[key].append(g.value)
    for group in classes.values():
        if len(group)>1:
            times=[sum(t*model.gate_layer(g,t) for t in range(horizon)) for g in sorted(group)]
            for a,b in zip(times,times[1:]):
                model.handle.add(a<b)
    req=OptimisationRequest("central_objective",weight,horizon,SolverSettings(workers=1,seed=0,time_limit_ms=limit))
    component,=build_objective(model,req)
    model.handle.add(component.expression<=int(upper*component.scale))
    install_hint(model,previous if previous is not None else seed)
    out=solve(model,req,component)
    witness=out.witness
    if witness is not None:
        m=checked_metrics(ctx,witness,rule)
        assert m and m[0]+weight*m[1]==Fraction(out.incumbent_value.payload.value,component.scale)
        prior=(m[0]+weight*m[1],"CP-SAT",witness,m)
    if out.certified_lb.tag=="val":
        lower=max(lower,Fraction(out.certified_lb.payload.value,component.scale))
    if cert is not None:
        lower=max(lower,cert)
    return result(prior,lower,"CP-SAT",dict(status=out.status,ms=out.runtime_ms,horizon=horizon,
             limit_ms=limit,seed_cost=str(upper),move_floor=floor,depth_floor=depth_lb,seed=label))


def result(prior,lower,method,details):
    cost,source,witness,(m,d)=prior
    assert lower<=cost
    compact=Schedule(l for l in witness.layers if l.operations)
    return dict(cost=str(cost),lower=str(lower),moves=m,depth=d,exact=(lower==cost),method=method,
                witness_source=source,details=details,witness=snapshot(compact))


def run_one(name,limit):
    meta=json.loads((HERE/"inputs"/name).read_bytes())
    ctx=restore_context(meta["context"])
    rho=restore(meta["prescription"])
    weight=Fraction(meta["weight"])
    target=HERE/"records"/name
    db=json.loads(target.read_bytes()) if target.exists() else {"dag":meta["small"]["dag"],"settings":{}}
    cells=db["settings"]
    assert db["dag"]==ctx.instance.dag.content_hash()
    heuristic=restore(meta["heuristic"])
    seed=build_restricted_seed(ctx,spec_for("A1",prescription=rho)).witness
    hints=[("A1-serial-seed",seed),("two-gate-lookahead",heuristic)]
    for key,cell,prev in (("direct","11",None),("A1","00",None),("choice","10","A1"),("choice_end","11","choice"),
                          ("concurrency","01","A1"),("concurrency_end","11","concurrency")):
        if key in cells and cells[key]["exact"]:
            continue
        prior=restore(cells[prev]["witness"]) if prev else None
        cert=None
        if key.endswith("_end"):
            cert=Fraction(cells["direct"]["lower"])
        if cell=="10" and not meta["small"]["choice_gates"]:
            cert=Fraction(cells["A1"]["lower"])
        if cell=="01" and not meta["small"]["choice_gates"]:
            cert=Fraction(cells["direct"]["lower"])
        retry=hints.copy()
        if key in cells:retry.append(("previous-attempt",restore(cells[key]["witness"])))
        record=run_cell(ctx,rho,weight,cell,retry,limit,prior,cert)
        if key in cells:
            record["lower"]=str(max(Fraction(record["lower"]),Fraction(cells[key]["lower"])))
            record["exact"]=record["cost"]==record["lower"]
            if record["witness"]!=cells[key]["witness"]:
                children={"A1":("choice","choice_end","concurrency","concurrency_end"),
                          "choice":("choice_end",),"concurrency":("concurrency_end",)}
                for child in children.get(key,()):
                    cells.pop(child,None)
        cells[key]=record
        write(target,db)
    ws=[restore(cells[key]["witness"]) for key in ("choice_end","concurrency_end","direct")]
    db["reversed_pairs"]=[reversals(ws[i],ws[j]) for i,j in ((0,1),(0,2),(1,2))]
    write(target,db)
    return name, [k for k,v in cells.items() if not v["exact"]]


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers",type=int,default=6)
    parser.add_argument("--seconds",type=int,default=60)
    parser.add_argument("--only",nargs="*")
    args=parser.parse_args()
    paths=sorted((HERE/"inputs").glob("*.json"))
    paths=[p for p in paths if not args.only or p.stem in args.only]
    with ProcessPoolExecutor(args.workers) as executor:
        pending=[executor.submit(run_one,p.name,1000*args.seconds) for p in paths]
        for fut in as_completed(pending):
            print(fut.result(),flush=True)
