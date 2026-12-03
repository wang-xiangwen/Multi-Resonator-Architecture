from fractions import Fraction

import numpy as np

from i1v890 import gf2, injection, installation, member, pipeline, stock


def test_systematic_cut_entropies_match_direct_restriction_ranks():
    member, _ = pipeline.load_t34()
    inst = installation.installation_for(member.n)
    inj = injection.canonical_injection(member, inst)
    carriers = [0] * inst.N
    for d, c in enumerate(inj.carriers):
        carriers[c] = (d * 3 + d // 5) % 4
    pure = stock.pure_cut_stock(member, carriers, inj.carriers)
    native = gf2.rows_to_ints([s for _, s in member.x_checks])
    full_rank = gf2.rank(native)
    assert full_rank == len(member.x_checks)
    for result in pure:
        mask = sum(1 << d for d, c in enumerate(inj.carriers) if carriers[c] == result["cut"])
        expected = gf2.rank(x & mask for x in native) + gf2.rank(x & ~mask for x in native) - full_rank
        assert result["entropy"] == expected
    assert len(pure) == 4


def test_pure_input_bracket_collapses_to_exact_stock_without_noise():
    assert stock.corrected_stock_interval(5, 10, 2, Fraction(0), 4) == [5, 5]
    lo, hi = stock.corrected_stock_interval(5, 10, 2, Fraction(1, 1000), 4)
    assert 4 < lo < 5 < hi == Fraction(5005, 1000)



def test_cut_entropy_against_an_explicit_pure_css_state():
    tiny = member.make_member("tiny", [[0, 1]], 2, kind="toy")
    generators = gf2.rows_to_ints([s for _, s in tiny.x_checks])
    words = [0]
    for g in generators:
        words += [u ^ g for u in words]
    vector = np.zeros(1 << tiny.n)
    for word in words:
        vector[word] = len(words) ** -0.5
    split = 2
    singular = np.linalg.svd(vector.reshape(1 << (tiny.n - split), 1 << split), compute_uv=False)
    probs = singular[singular > 1e-12]**2
    entropy = -sum(probs * np.log2(probs))
    labels = [0] * split + [1] * (tiny.n - split)
    rows = stock.pure_cut_stock(tiny, labels, list(range(tiny.n)))
    assert all(abs(row["entropy"] - entropy) < 1e-12 for row in rows)
