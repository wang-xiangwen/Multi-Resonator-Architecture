from fractions import Fraction

from i1v890 import injection, installation, pipeline, support
from i1v890.compiler import CycleCompiler
from i1v890.first_vertical import ideal_points, pure_css_expectation


def test_first_vertical_rational_points_match_full_native_prefix():
    member, _ = pipeline.load_t34()
    inst = installation.installation_for(member.n)
    inj = injection.canonical_injection(member, inst)
    dur = pipeline.durations_of((5, 3, 2))
    _, _, _, points, shape = ideal_points(member, inst, inj, dur, 3)
    assert shape[3] > 0 and sum(shape[2].values()) > 0
    all_raw = []
    for meta, ops in CycleCompiler(member, inst, inj, dur, 3).layers(0, 0, only_groups=[0]):
        all_raw.extend(ops)
        if meta["layer"] == "vertical":
            break
    data = {c: d for d, c in enumerate(inj.carriers)}
    expected_state = pure_css_expectation(member)
    for point in points:
        sum_checks = 0.0
        for typ, original in (("X", member.x_checks), ("Z", member.z_checks)):
            for _, coords in original:
                obs = {inj.carriers[d]: typ for d in coords}
                cq = support.backward(all_raw, {}, obs, point["tick"], point["side"], 0, "R", dur.ints[1])
                for (_, paulis), coefficient in cq.terms.items():
                    if any(c not in data and p != "Z" for c, p in paulis):
                        continue
                    d_paulis = {data[c]: p for c, p in paulis if c in data}
                    sum_checks += coefficient.real * expected_state(d_paulis)
        assert abs(float(point["ideal_energy"]) - (member.m - sum_checks)/2) < 1e-10
    assert points[0]["ideal_energy"] == 0
    assert any(point["ideal_energy"] > Fraction(0) for point in points[1:])

