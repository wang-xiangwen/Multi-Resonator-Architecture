"""A verified good seed at the first sufficient-construction size.

Numerical Cholesky only proposes an integer congruence witness. The
verification uses exact integer arithmetic and strict diagonal dominance.
The gadget seed is materialized; the native word is certified by applying
the sufficient theorem's hypotheses and is not expanded by this command.
"""
from fractions import Fraction
from math import isqrt
from pathlib import Path

import numpy as np
from scipy.linalg import LinAlgError, cholesky, solve_triangular

from . import gf2, member, pipeline, service
from .canon import file_sha256, identity, read_json, require, write_json
from .constants import G0, N_CONSTRUCTION, S_F
from .rules import Durations

RULE = "seed:admission-example"
SCHEMA = "i1-v8.9.0-admission-seed-v1"
SEED = 20261203
ATTEMPTS = 50000
GAMMA = Fraction(1, 10**28)


def first_admitted_length():
    """The first multiple of eight satisfying 3973 (l0/8)^2 >= 72/eta."""
    return 8 * (1 + isqrt((int(N_CONSTRUCTION) - 1) // 3973))


def spectral_matrix(rows, l0):
    """Integer test on H0 H0^T, shifted only on the all-ones eigenspace."""
    h0 = len(rows)
    h = np.zeros((h0, l0), dtype=np.int64)
    h[np.arange(h0)[:, None], np.asarray(rows, dtype=np.int64)] = 1
    gram = h @ h.T
    require(bool(np.all(gram.sum(axis=1) == 24)), RULE, "Gram row sums must be 24")
    threshold = 24 * (1 - G0)**2
    numerator, denominator = threshold.numerator, threshold.denominator
    return h0 * (numerator * np.eye(h0, dtype=np.int64) - denominator * gram) + 24 * denominator


def diagonal_margin(matrix, witness):
    """Exact minimum Gershgorin margin of Q A Q^T with checked int64 products."""
    size = matrix.shape[0]
    require(len(witness) == size and all(len(row) == size for row in witness),
            RULE, "integer congruence witness has the wrong shape")
    require(all(type(value) is int for row in witness for value in row),
            RULE, "integer congruence witness must contain integers")
    row_norm = max(sum(abs(value) for value in row) for row in witness)
    peak = int(np.abs(matrix).max())
    require(peak * row_norm * max(1, row_norm) <= (1 << 63) - 1, RULE,
            "integer congruence products could overflow")
    q = np.asarray(witness, dtype=np.int64)
    congruence = q @ matrix @ q.T
    # Python integer row sums preserve exactness even if the absolute sums
    # exceed int64, after the matrix products have been bounded.
    return min(2 * int(row[i]) - sum(abs(int(value)) for value in row)
               for i, row in enumerate(congruence))


def find_seed(l0):
    """Bounded deterministic socket matching search on simple regular seeds."""
    rng = np.random.default_rng(SEED)
    sockets = np.repeat(np.arange(l0, dtype=np.int64), 3)
    h0 = 3 * l0 // 8
    for attempt in range(1, ATTEMPTS + 1):
        block = rng.permutation(sockets).reshape(h0, 8)
        block.sort(axis=1)
        if np.any(block[:, 1:] == block[:, :-1]):
            continue
        rows = block.tolist()
        if gf2.rank(gf2.rows_to_ints(rows)) != h0:
            continue
        matrix = spectral_matrix(rows, l0)
        try:
            lower = cholesky(matrix, lower=True)
        except LinAlgError:
            continue
        proposal = np.rint((1 << 20) * solve_triangular(lower, np.eye(h0), lower=True))
        witness = [[int(value) for value in row] for row in proposal]
        if diagonal_margin(matrix, witness) > 0:
            return {"schema": SCHEMA, "l0": l0, "rows": rows, "integer_congruence": witness,
                    "search": {"seed": SEED, "socket_matching_attempt": attempt}}
    require(False, RULE, "no seed found within the bounded socket-matching search", attempts=ATTEMPTS)


def verify_seed(seed):
    l0 = first_admitted_length()
    h0 = 3 * l0 // 8
    rows = seed["rows"]
    require(seed["schema"] == SCHEMA and seed["l0"] == l0 and len(rows) == h0
            and all(len(row) == len(set(row)) == 8 and
                    all(type(c) is int and 0 <= c < l0 for c in row) for row in rows),
            RULE, "seed is not a simple check-degree-eight graph of the required size")
    require(bool(np.all(np.bincount(np.concatenate(rows), minlength=l0) == 3)),
            RULE, "variable degree must equal three")
    rank = gf2.rank(gf2.rows_to_ints(rows))
    require(rank == h0, RULE, "H0 is not full row rank")

    # Degree three is odd, so every nonzero codeword has even weight.
    # alpha*l0 = l0 / (256 e^5) < l0 / 8192 because e>2.
    alpha_upper = Fraction(l0, 8192)
    require(alpha_upper < 2, RULE, "even-weight lower bound cannot certify the requested distance")
    margin = diagonal_margin(spectral_matrix(rows, l0), seed["integer_congruence"])
    require(margin > 0, RULE, "integer congruence is not strictly diagonally dominant")
    return {"l0": l0, "h0": h0, "gf2_rank": rank, "distance_lower_bound": 2,
            "alpha_l0_strict_upper_bound": alpha_upper, "minimum_spectral_margin": margin,
            "spectral_test": "Q [h0(10584 I - 625 H0 H0^T) + 15000 J] Q^T is strictly diagonally dominant",
            "seed_sha256": identity(member.SEED_SCHEMA, {"l0": l0, "rows": rows})}


def run(out, witness=None):
    """Certify a finite good-seed instance and its sufficient energy budget."""
    out = Path(out)
    seed = read_json(witness) if witness is not None else find_seed(first_admitted_length())
    facts = verify_seed(seed)
    hs, ell, h, _, _ = member.gadget_expand(seed["rows"], facts["l0"])
    gadget = member.check_gadget_graph(hs, ell, facts["l0"])
    theorem = service.assess(facts["l0"], 5, 3, 2, GAMMA, 2 * GAMMA)
    require(theorem["construction"]["status"] == "SUFFICIENT_ENERGY_BOUND_MET",
            RULE, "the admitted graph does not meet the numerical energy budget")
    construction = theorem["construction"]
    dims = theorem["dimensions"]
    require(construction["group_size"] == 1, RULE, "the symbolic count expects singleton groups")
    n_groups = construction["groups"]
    n_batches = 2 * (h + ell) * gadget["edges"]
    dur = Durations.of(5, 3, 2)
    T = (3 * n_groups + 1) * dur.a + n_batches * ((15 * dims["grid_side"] + 2) * dur.delta_sw + dur.tau_cnot)
    require(T <= Fraction(construction["Tbar"]["lower"]), RULE, "exact cycle exceeds the charged duration bound")
    hs_sha = identity("i1-v8.9.0-admitted-gadget-v1", {"h": h, "ell": ell, "rows": hs})
    out.mkdir(parents=True, exist_ok=False)
    write_json(out / "seed.json.gz", seed, pretty=False)
    write_json(out / "receipt.json", {
        "schema": "i1-v8.9.0-admission-example-v1", "status": "PASS",
        "scope": "A verified good seed and instantiated sufficient-theorem conditions. "
                 "The self-HGP installation and native schedule were not expanded.",
        "code_sha256": pipeline.code_fingerprint(),
        "seed_artifact_sha256": file_sha256(out / "seed.json.gz"),
        "good_seed": facts, "gadget": {**gadget, "ell": ell, "h": h, "sha256": hs_sha},
        "theorem_evaluation": theorem,
        "symbolic_cycle": {
            "groups": n_groups, "matching_batches": n_batches, "exact_duration": T,
            "group_helper_reset_ACT": n_groups * (dims["physical_carriers"] - dims["data_qubits"]),
            "perturbation_bound_at_exact_duration": 3 * (GAMMA + 2 * GAMMA) * S_F * n_groups * T,
        },
    })
    pipeline.write_manifest(out)
    return read_json(out / "receipt.json")

