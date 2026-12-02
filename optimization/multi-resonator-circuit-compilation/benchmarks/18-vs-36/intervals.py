"""Exact interval formulation for routes with long time-indexed searches."""
from collections import defaultdict
from fractions import Fraction
from ortools.sat.python import cp_model
from run import (GateOp, Layer, Load, Unload, PhysicalQubitId, ResonatorId, Restrictions,
                 Schedule, checked_metrics, residents_needed, result)


def interval_solve(ctx, rho, weight, cell, seeds, limit, inherited=None, external_lower=Fraction(0)):
    fixed = cell in ("00","01")
    serial = cell in ("00","10")
    rule=Restrictions(serial,False,rho if fixed else None)
    view=ctx.precedence_view
    candidates=[]
    for label,w in seeds:
        metrics=checked_metrics(ctx,w,rule)
        if metrics:
            m,d=metrics
            candidates.append((m+weight*d,label,w,(m,d)))
    incumbent=min(candidates,key=lambda x:(x[0],x[1]))
    upper=incumbent[0]
    floor=2*len(residents_needed(ctx,dict(rho) if fixed else None)[0])
    horizon=min(view.t_safe,(upper-floor)//weight)
    model=cp_model.CpModel()
    depth=model.new_int_var(1,horizon,"depth")
    before={}; starts={}; units={}; at_local=defaultdict(list); touching=defaultdict(list)
    for gate in view.emission_order():
        g=gate.value
        starts[g]=model.new_int_var(0,horizon-1,f"gate{g}")
        units[g]=model.new_fixed_size_interval_var(starts[g],1,f"unit{g}")
        model.add(depth>=starts[g]+1)
        before[g]=tuple(parent.value for parent in view.direct_predecessors(gate))
        for q in view.support(gate):
            touching[q.value].append(units[g])
        if len(view.support(gate))==1:
            at_local[view.support(gate)[0].value].append(units[g])
    for g,preds in before.items():
        for p in preds:model.add(starts[g]>starts[p])
    # A used residency is indexed by the lowest gate ID it serves, irrespective of time.
    groups={}
    by_pair=defaultdict(list); by_res=defaultdict(list); all_intervals=[]
    pmap=dict(rho)
    for gate in sorted(view.mediated_gates(),key=lambda g:g.value):
        g=gate.value
        pair=[q.value for q in view.support(gate)]
        res=[pmap[gate]] if fixed else view.resolver_set(gate)
        alternatives=[]
        for q in pair:
            opts=[]
            for resolver in res:
                r=resolver.value;key=(g,q,r)
                active=model.new_bool_var(f"resident{key}")
                lo=model.new_int_var(0,horizon-1,"load")
                end=model.new_int_var(0,horizon,"after_unload")
                duration=model.new_int_var(3,max(3,horizon),"residency_length")
                period=model.new_optional_interval_var(lo,duration,end,active,"residency")
                model.add(end<=depth).only_enforce_if(active)
                at_local[q].append(period);by_res[r].append(period);all_intervals.append(period)
                by_pair[q,r].append(key);groups[key]=(lo,end,active)
                for previous in by_pair[q,r]:
                    load,end_of_interval,used=groups[previous]
                    assigned=active if previous==key else model.new_bool_var("member")
                    if previous!=key:model.add_implication(assigned,used)
                    model.add(starts[g]>=load+1).only_enforce_if(assigned)
                    model.add(starts[g]<=end_of_interval-2).only_enforce_if(assigned)
                    opts.append(assigned)
            host=model.new_bool_var("host")
            model.add(sum(opts)==host)
            # When this operand is hosted, the OTHER operand must stay local.
            other=pair[1] if q==pair[0] else pair[0]
            at_local[other].append(model.new_optional_fixed_size_interval_var(starts[g],1,host,"local_CZ"))
            alternatives.extend(opts)
        model.add_exactly_one(alternatives)
    for intervals in (*at_local.values(),*by_res.values(),*touching.values()):
        model.add_no_overlap(intervals)
    if serial:model.add_no_overlap(all_intervals)
    moves=2*sum(a for _,_,a in groups.values())
    model.add(moves>=floor)
    if serial:model.add(depth>=view.g2+moves)
    objective=weight.denominator*moves+weight.numerator*depth
    model.add(objective<=int(upper*weight.denominator))
    model.minimize(objective)
    hint=inherited if inherited is not None else incumbent[2]
    # Use gate layers as non-binding hints. Memberships are decisions of this solve.
    for t,l in enumerate(l for l in hint.layers if l.operations):
        for op in l.operations:
            if isinstance(op,GateOp) and t<horizon:model.add_hint(starts[op.gate_id.value],t)
    solver=cp_model.CpSolver()
    solver.parameters.num_search_workers=1;solver.parameters.random_seed=0
    solver.parameters.max_time_in_seconds=limit
    status=solver.solve(model)
    details=dict(status=solver.status_name(status),limit_seconds=limit,horizon=horizon,
                 upper=str(upper),floor=floor,solver_bound_scaled=int(solver.response_proto.inner_objective_lower_bound))
    assert status not in (cp_model.INFEASIBLE,cp_model.MODEL_INVALID),details
    lb=max(external_lower,Fraction(details["solver_bound_scaled"],weight.denominator))
    if status in (cp_model.OPTIMAL,cp_model.FEASIBLE):
        ops=defaultdict(list)
        for gate in view.emission_order():
            ops[solver.value(starts[gate.value])].append(GateOp(gate))
        for (_,q,r),(lo,end,active) in groups.items():
            if solver.value(active):
                qr=PhysicalQubitId(q),ResonatorId(r)
                ops[solver.value(lo)].append(Load(*qr))
                ops[solver.value(end)-1].append(Unload(*qr))
        witness=Schedule(Layer(ops[t]) for t in sorted(ops))
        m,d=checked_metrics(ctx,witness,rule)
        assert m+weight*d<=Fraction(solver.value(objective),weight.denominator)
        if m+weight*d<=incumbent[0]:incumbent=(m+weight*d,"interval CP-SAT",witness,(m,d))
    return result(incumbent,lb,"interval CP-SAT",details)
