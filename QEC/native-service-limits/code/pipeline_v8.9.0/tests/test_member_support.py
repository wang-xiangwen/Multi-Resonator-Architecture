from fractions import Fraction

from i1v890 import injection, installation, pipeline, support
from i1v890.compiler import compile_cycle
from i1v890.member_energy import Segment, intersect_local_support
from i1v890.member_support import integrated_support_areas, support_envelope, weighted_support
from i1v890.native_support import compressed_bridge, evaluate_window, native_window


def test_support_envelope_against_every_t34_check_at_partial_cross_group_times():
    member, _ = pipeline.load_t34()
    inst = installation.installation_for(member.n)
    inj = injection.canonical_injection(member, inst)
    dur = pipeline.durations_of(("3/4", 1, "5/4"))
    g = 3
    compiled = compile_cycle(member, inst, inj, dur, g)
    groups = []
    for layer in compiled["layers"]:
        kind = layer["layer"]
        if kind == "prep":
            groups.append({"group": layer["group"], "type": layer["type"], "start": layer["start"],
                           "pass": True, "verticals_per_batch": []})
        if kind == "vertical":
            groups[-1]["verticals_per_batch"].append(layer["macros"])
        if kind == "reset":
            groups[-1].update(nu_derived=layer["nu"], end=layer["end"])

    envelope = support_envelope(member, g, groups)
    by_type = {"X": member.x_checks, "Z": member.z_checks}
    checks = [(typ, i) for typ, rows in by_type.items() for i in range(len(rows))]
    x_groups = sum(row["type"] == "X" for row in groups)
    for distant in (False, True):
        layers, probes, _, _ = native_window(member, inst, inj, dur, g, groups, distant=distant)
        bridge = compressed_bridge(member, inj, g, 0, x_groups) if distant else None
        samples = evaluate_window(member, inj, dur, envelope, layers, probes, checks, bridge=bridge)
        assert len(samples) == len(probes) * member.m
        assert {sample["category"] for sample in samples} == {
            "same_vertical", "earlier_vertical", "earlier_route", "complete_boundary",
        }
        assert any(sample["terms"] for sample in samples if sample["name"] == "cross_group_partial_ints")
        for sample in samples:
            typ, i = sample["check"]
            observable = {inj.carriers[d]: typ for d in by_type[typ][i][1]}
            # Full raw compiled word and numerical adjoints are a separate
            # control for the rational endpoint windows and skipped channels.
            expected = support.backward(compiled["ops"], {}, observable,
                                        sample["t"], "R", sample["u"], "R", dur.ints[1])
            assert sorted(expected.support()) == sample["carrier_labels"]
            assert len(expected.terms) == sample["terms"]

    final = compiled["layers"][-1]
    masks = {inj.carriers[d]: mask for d, mask in compiled["masks"][0].items()}
    for typ, i in checks:
        obs = {inj.carriers[d]: typ for d in by_type[typ][i][1]}
        cq = support.CQ.of_pauli(obs, exact=True)
        support.pullback(cq, compiled["ops"], masks, final["end"], "R", final["start"], "R", dur.ints[1])
        assert cq.records() == {f"0:{typ}:{i}"}
        assert list(cq.terms.values()) == [Fraction(1)]
        assert cq.support() == set(obs)

        group = (0 if typ == "X" else x_groups) + i // g
        support.pullback(cq, compiled["ops"], masks, final["start"], "R", groups[group]["start"], "R", dur.ints[1])
        assert cq.terms == {(frozenset(), ()): Fraction(1)}

    stable, after = integrated_support_areas(member, inst, dur, g, groups)
    assert stable[0] == (0, 0)
    assert all(0 < a < b for a, b in zip(after, stable[final["end"]]))


def test_support_error_intersects_but_never_widens_coupling_bounds():
    s = Segment(10, 12, "vertical", 0, 0, 6, 12, 8, 10)
    wide = {key: [0, 10] for key in ("throughout", "start", "end")}
    revised = intersect_local_support(wide, s, Fraction(1, 10))
    assert revised == {
        "throughout": [Fraction(9, 5), Fraction(36, 5)],
        "start": [3, 5],
        "end": [Fraction(19, 5), Fraction(31, 5)],
    }
    assert weighted_support({"nondominated_support_bounds": {
        "test": [{"data": 3, "aux": 6}, {"data": 6, "aux": 3}]}}, 2, 3) == 24

