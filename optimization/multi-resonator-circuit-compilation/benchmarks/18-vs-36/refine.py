"""Independently refine a paired input using interval CP-SAT and the registered bounds."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
from intervals import interval_solve
from run import (HERE, Fraction, Restrictions, build_restricted_seed, checked_metrics, restore,
                 restore_context, result, reversals, spec_for, write)


def refine(name,seconds,folder):
    src=json.loads((HERE/"inputs"/(name+".json")).read_bytes())
    ctx=restore_context(src["context"]);rho=restore(src["prescription"]);weight=Fraction(src["weight"])
    baseline=restore(src["heuristic"])
    seed=build_restricted_seed(ctx,spec_for("A1",prescription=rho)).witness
    target=HERE/folder/(name+".json")
    db=json.loads(target.read_bytes()) if target.exists() else {"dag":src["small"]["dag"],"settings":{}}
    out=db["settings"]
    assert db["dag"]==ctx.instance.dag.content_hash()
    for key,cell,prev in (("direct","11",None),("A1","00",None),("choice","10","A1"),("choice_end","11","choice"),
                           ("concurrency","01","A1"),("concurrency_end","11","concurrency")):
        primary=json.loads((HERE/"records"/(name+".json")).read_bytes())["settings"]
        if key in out and out[key]["exact"]:continue
        bounds=[Fraction(0)]
        if key in primary:bounds.append(Fraction(primary[key]["lower"]))
        if key in out:bounds.append(Fraction(out[key]["lower"]))
        if key.endswith("_end") or (cell=="01" and not src["small"]["choice_gates"]):
            bounds.append(Fraction(out["direct"]["lower"]))
        if cell=="10" and not src["small"]["choice_gates"]:bounds.append(Fraction(out["A1"]["lower"]))
        lb=max(bounds)
        previous=restore(out[prev]["witness"]) if prev else None
        rule=Restrictions(cell in ("00","10"),False,rho if cell in ("00","01") else None)
        candidates=[("serial seed",seed),("lookahead",baseline)]
        proof=HERE/"serial"/f"{name}_{cell}.json"
        if proof.exists():
            dp=json.loads(proof.read_bytes())
            assert dp["details"]["dag"]==db["dag"] and dp["exact"] and dp["details"]["cell"]==cell
            optimum=Fraction(dp["cost"]);assert lb<=optimum
            lb=optimum
            if previous is None:
                witness=restore(dp["witness"])
                m,d=checked_metrics(ctx,witness,rule)
                assert m+weight*d==optimum
                out[key]=dp;write(target,db);continue
        if previous is not None:
            m,d=checked_metrics(ctx,previous,rule)
            if m+weight*d==lb:
                out[key]=result((lb,"previous",previous,(m,d)),lb,"carried",{})
                write(target,db);continue
            candidates.append(("previous",previous))
        # Use a previous attempt in the same run as a valid upper bound.
        if key in out:candidates.append(("earlier interval attempt",restore(out[key]["witness"])))
        if key in primary and previous is None:candidates.append(("time-indexed attempt",restore(primary[key]["witness"])))
        out[key]=interval_solve(ctx,rho,weight,cell,candidates,seconds,previous,lb)
        write(target,db)
        print(name,key,out[key]["exact"],out[key]["cost"],out[key]["lower"],flush=True)
    a,b,d=(restore(out[k]["witness"]) for k in ("choice_end","concurrency_end","direct"))
    db["reversed_pairs"]=[reversals(a,b),reversals(a,d),reversals(b,d)]
    write(target,db)
    return name,[k for k,v in out.items() if not v["exact"]]


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("cases",nargs="+")
    p.add_argument("--seconds",type=int,default=80)
    p.add_argument("--outdir",choices=("interval","confirmed-interval"),default="interval")
    args=p.parse_args()
    with ProcessPoolExecutor(min(6,len(args.cases))) as pool:
        for fut in as_completed([pool.submit(refine,i,args.seconds,args.outdir) for i in args.cases]):print(fut.result(),flush=True)
