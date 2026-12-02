"""Build the paired 18-qubit routes from the frozen logical inputs and mapping rules."""
from fractions import Fraction
import json
from pathlib import Path
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
BENCHMARK_36 = HERE.parent / "36-qubit"
sys.path.insert(0, str(BENCHMARK_36))
from solve_fixed import CASES, DATA, INDEX_SHA256, TOPOLOGIES, archive_input, read_pinned, selected_rows
from mrdc.execution import context_snapshot, snapshot
from mrdc.model_instance import Architecture, PhysicalQubitId, ResonatorId
from mrdc.production import baseline_attempt
from mrdc.production_layouts import standard
from mrdc.study import build_context, logical_circuit, placement_projections, reference_weight
from mrdc.topology import ExpectedTopologyValues, retained_patch, validate_patch, view


def architecture(code, size):
    faces = []
    if code == "HC":
        a, b = (4, 3) if size == 36 else (2, 3)
        def vertex(x, y, side):
            return 2*((x % a)*b + y % b) + side
        for x in range(a):
            for y in range(b):
                for dx, dy in ((0,0),(1,0),(0,1)):
                    faces.append((vertex(x,y,1), vertex(x+dx,y+dy,0)))
    elif code == "TR":
        a, b = 3, size//6
        def vertex(x,y):
            return x%a*b + y%b
        for x in range(a):
            for y in range(b):
                u, v, w, z = vertex(x,y), vertex(x+1,y), vertex(x,y+1), vertex(x+1,y+1)
                faces.extend(((u,v,w),(v,w,z)))
    else:
        n = size//2
        for i in range(n):
            for offset in ((1,1) if code=="RI" else (1,2)):
                faces.append((i,(i+offset)%n))
    faces = sorted(tuple(sorted(f)) for f in faces)
    links = [(PhysicalQubitId(q), ResonatorId(r)) for q, face in enumerate(faces) for r in face]
    return Architecture(n_qubits=len(faces), n_resonators=1+max(r.value for _,r in links), incidence=links)


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf8")
    tmp.replace(path)


def route_stats(ctx):
    v = ctx.precedence_view
    return dict(swaps=v.g_swap//3, h=v.g1, cz=v.g2, horizon=v.t_safe, active_qubits=len({
        q.value for g in v.emission_order() for q in v.support(g)}), resonators=len(v.r_route()),
        choice_gates=sum(len(v.resolver_set(g))>1 for g in v.mediated_gates()), dag=ctx.instance.dag.content_hash())


def prepare():
    projections = placement_projections()
    inputs = json.loads((DATA/"inputs.json").read_bytes())
    desc = {d["case"]:d for d in inputs["circuits"]}
    specs = dict(HC=(3,2,0,4,12),RI=(4,2,1,5,9),TR=(6,3,1,12,9),CT=(4,2,0,6,9))
    small = {}
    for name, patch in TOPOLOGIES.items():
        assert architecture(name,36) == retained_patch(patch).architecture
        arch = architecture(name,18)
        s,d,t,degree,nr = specs[name]
        validation = validate_patch(arch,claimed_family=(s,d,t),study_seed=True,
            expected=ExpectedTopologyValues(n_qubits=18,n_resonators=nr,cell_size=s,degree=d,overlap=t,n_q=degree))
        # The 36-qubit topology density threshold is size-dependent.
        # Keep its observed result for the smaller size-control architecture.
        expected_failures = ("V12-DENSITY-SCREEN",) if name == "TR" else ()
        assert validation.failed_codes() == expected_failures, validation.failed_codes()
        write(HERE/"architectures"/f"{name}.json",dict(sites=18,resonators=nr,family=[s,d,t],
              neighbours=degree,density=str(Fraction(degree,17)),original_screen_failures=expected_failures,
              architecture=snapshot(arch)))
        small[name] = view(arch)
    index=read_pinned(DATA/"archive-index.json",INDEX_SHA256)["jobs"]
    with ZipFile(DATA/"receipts.zip") as archive:
        for original in selected_rows():
            case, top=original["short"],original["topology"]
            logical, circuit=logical_circuit(desc[case],inputs["generator_provenance"])
            topo=small[top]
            layout=standard(circuit,topo,declared=projections[0],measured=projections[1],observe=lambda *_:None)
            place=layout.reload(circuit,topo,checksum=layout.checksum)
            location=tuple((q.value,p.value) for q,p in place.pairs)
            ctx=build_context(logical,topo,location)
            base=baseline_attempt(ctx,h_base=2)
            assert base.branch.formed
            old,*_=archive_input(original,archive,index)
            weight=reference_weight(logical.n_logical_qubits)
            assert weight==Fraction(original["weight"])
            record=dict(case=case,top=top,circuit_id=circuit.content_hash(),logical_width=logical.n_logical_qubits,
                        placement=location,weight=str(weight),small=route_stats(ctx),large=route_stats(old),
                        context=context_snapshot(ctx),prescription=snapshot(base.branch.prescription),
                        heuristic=snapshot(base.validation.layerisation.schedule))
            write(HERE/"inputs"/f"{case}_{top}.json",record)
            print(case,top,record["small"]["swaps"],record["small"]["horizon"],record["small"]["choice_gates"],flush=True)


if __name__ == "__main__":
    prepare()
