"""Small-window exact cross-validation of the frame engine (D1 item 2).

Each window is a closed causal support: the listed carriers are touched by no
other operation during the window, and the boundary input is stated explicitly.
Windows W1-W3 are cut out of the verified T34 event table; W4 (feedback) cannot
be cut out because the cycle's correction comes after other groups touch the
DATA, so it is a synthetic window built from the same native words and marked so.
The dense integrator (dense.py) is exact; the frame engine is Monte Carlo with a
propagation interval.  Agreement means |engine - dense| <= 5 se + interval half-width + A, with the
rare-event allowance A = 2 min(3/N, p_jump) (rare_event_allowance): an event of probability below 3/N may
go unobserved among N trajectories (rule of three, 95%), in which case the empirical standard error is zero,
and an observable in [-1, 1] (or V) moves by at most 2; p_jump = 1 - exp(-3 sum_c gamma_c H) is the exact
probability that a trajectory has any jump in the window, so A = 0 without noise and exact equality is
required there.  With exact=True the engine runs its
generalized-stabilizer mode (phase 5b): the interval half-width is zero and the fixed X/Y/Z jump controls
must reproduce the dense value to 1e-9.
"""
from __future__ import annotations

import itertools

import numpy as np

from .dense import DenseRun, expectation_of
from .ideal import Runner
from .noise import FrameEngine, summarize


class _Inst:
    def __init__(self, N):
        self.N = N


class _Inj:
    def __init__(self, carriers):
        self.carriers = list(carriers)


def rare_event_allowance(rates, horizon, n_traj):
    """A = 2 min(3/N, p_jump), p_jump = 1 - exp(-3 sum_c gamma_c H) (X, Y, Z jumps each at gamma_c)."""
    p_jump = -float(np.expm1(-3.0 * float(sum(rates)) * float(horizon)))
    return 2.0 * min(3.0 / n_traj, p_jump)


def local_runner(q, data):
    runner = Runner(_Inst(q), _Inj(data), None, 1)
    return runner


def bell_rho(q, pairs, plus=(), zero=()):
    """Initial density matrix on q+1 qubits: Bell pairs (a, b), |+> on `plus`, |0> elsewhere."""
    n = q + 1
    psi = np.zeros(2 ** n, dtype=complex)
    psi[0] = 1.0
    psi = psi.reshape((2,) * n)
    H = np.array([[1, 1], [1, -1]]) / np.sqrt(2)
    def apply1(state, U, k):
        state = np.moveaxis(state, k, 0)
        state = np.tensordot(U, state, axes=(1, 0))
        return np.moveaxis(state, 0, k)
    for k in plus:
        psi = apply1(psi, H, k)
    for a, b in pairs:
        psi = apply1(psi, H, a)
        # CNOT a -> b
        psi = np.moveaxis(psi, (a, b), (0, 1)).copy()
        psi[1] = psi[1][::-1].copy()
        psi = np.moveaxis(psi, (0, 1), (a, b))
    vec = psi.reshape(-1)
    return np.outer(vec, vec.conj())


def prepare_runner(q, pairs, plus):
    runner = local_runner(q, [])
    for a, b in pairs:
        runner.tab.h(a)
        runner.tab.cnot(a, b)
    for k in plus:
        runner.tab.h(k)
    return runner


def all_paulis(carriers):
    out = {}
    for labels in itertools.product("IXYZ", repeat=len(carriers)):
        if set(labels) == {"I"}:
            continue
        out["".join(f"{p}{c}" for p, c in zip(labels, carriers) if p != "I")] = {
            c: p for p, c in zip(labels, carriers) if p != "I"}
    return out


def extract(ops, carriers, start, end):
    """Ops wholly inside [start, end] on the carriers; checks the support is closed."""
    sel = [o for o in ops if o[0] < end and o[0] + o[1] > start and set(o[3]) & set(carriers)]
    for o in sel:
        if not (start <= o[0] and o[0] + o[1] <= end and set(o[3]) <= set(carriers)):
            raise ValueError("window is not a closed causal support")
    local = {c: k for k, c in enumerate(carriers)}
    return [(o[0] - start, o[1], o[2], tuple(local[c] for c in o[3]), o[4], o[5], o[6], o[7], o[8]) for o in sel]


def compare(window, ops, q, pairs, plus, rates, z, samples, *, n_traj=20000, seed=0, masks=None,
            fixed_jumps=(), horizon=None, exact=False):
    """Run dense and frame engines on one window; return per-sample per-observable comparison."""
    horizon = horizon if horizon is not None else max([o[0] + o[1] for o in ops] + [t for t, _ in samples])
    qubits = list(range(q + 1))
    rho0 = bell_rho(q, pairs, plus)
    dense_rates = {c: rates[c] for c in range(q)}
    dense_rates[q] = 0.0
    dense = DenseRun(qubits, rho0, dense_rates, z, records_masks=masks)
    dsnap = dense.run(ops, horizon, samples, jumps=fixed_jumps)
    observables = all_paulis(qubits)
    eng_rates = list(rates[:q]) + [0.0]
    engine = FrameEngine(q + 1, ops, eng_rates, z, observables, masks=masks)
    rng = np.random.Generator(np.random.PCG64(seed))
    if fixed_jumps:
        ftimes = np.array([t for t, _, _ in fixed_jumps] * n_traj, dtype=float)
        ftraj = np.repeat(np.arange(n_traj), len(fixed_jumps))
        fcar = np.array([c for _, c, _ in fixed_jumps] * n_traj)
        fp = np.array([" XYZ".index(p) for _, _, p in fixed_jumps] * n_traj)
        sampled = engine.sample_jumps(n_traj, horizon, rng) if any(r > 0 for r in rates) else (
            np.zeros(0), np.zeros(0, int), np.zeros(0, int), np.zeros(0, int))
        times = np.concatenate([sampled[0], ftimes])
        order = np.argsort(times, kind="stable")
        jumps = (times[order], np.concatenate([sampled[1], ftraj])[order],
                 np.concatenate([sampled[2], fcar])[order], np.concatenate([sampled[3], fp])[order])
    else:
        jumps = engine.sample_jumps(n_traj, horizon, rng)
    reference = prepare_runner(q, pairs, plus)
    result = engine.run(reference, n_traj, horizon, samples, jumps,
                        coin_rng=np.random.Generator(np.random.PCG64(seed + 1000)), exact=exact,
                        gsf_rng=np.random.Generator(np.random.PCG64(seed + 2000)))
    rows = []
    worst = 0.0
    allowance = rare_event_allowance(rates[:q], horizon, n_traj)
    for key in samples:
        dbr = dsnap[key]
        summ = summarize(result["samples"][key], n_traj)
        for name, ops_ in observables.items():
            exact, _ = expectation_of(dbr, qubits, ops_)
            s = summ[name]
            centre = (s["lo"] + s["hi"]) / 2
            half = (s["hi"] - s["lo"]) / 2
            excess = abs(centre - exact) - (5 * s["mc_se"] + half + allowance + 1e-9)
            worst = max(worst, excess)
            rows.append({"time": key[0], "side": key[1], "observable": name, "dense": exact,
                         "engine_lo": s["lo"], "engine_hi": s["hi"], "mc_se": s["mc_se"],
                         "unresolved": s["unresolved"], "ideal": s["ideal"], "ok": excess <= 0})
    # record branch probabilities and conditional means
    branch = []
    cond_rows = []
    if result["records"]:
        last = samples[-1]
        dbr = dsnap[last]
        probs = {k: float(np.trace(r).real) for k, r in dbr.items()}
        for rec, info in result["records"].items():
            raw = np.array(info["raw"])
            unresolved = set(info["unresolved_trajectories"])
            for bit in (0, 1):
                dense_p = sum(p for k, p in probs.items() if dict(k).get(rec) == bit)
                mask = (raw == bit)
                eng_p = float(mask.mean())
                se = float(np.sqrt(max(eng_p * (1 - eng_p), 1e-12) / n_traj))
                ok = abs(eng_p - dense_p) <= 5 * se + len(unresolved) / n_traj + 1e-9
                worst = max(worst, abs(eng_p - dense_p) - (5 * se + len(unresolved) / n_traj + 1e-9))
                branch.append({"record": rec, "bit": bit, "dense_probability": dense_p,
                               "engine_frequency": eng_p, "se": se, "ok": ok})
                # conditional state on this branch: every Pauli observable at the last sample.
                # A trajectory whose record or observable is unresolved has uncertain membership and value:
                # numerator N in [N_res - u, N_res + u], denominator P in [P_res, P_res + u]; take ratio extremes.
                values_last = result["samples"][last]
                rec_unres = np.zeros(n_traj, dtype=bool)
                rec_unres[list(unresolved)] = True
                for name, ops_ in observables.items():
                    tot, per = expectation_of(dbr, qubits, ops_)
                    num = sum(v for k, (pr, v) in per.items() if dict(k).get(rec) == bit)
                    if dense_p < 1e-9:
                        continue
                    exact_c = num / dense_p
                    vals, unres, _ = values_last[name]
                    unknown = unres | rec_unres
                    sel = mask & ~unknown
                    u = int(unknown.sum())
                    n_res = int(sel.sum())
                    if n_res < 50:
                        continue
                    n_val = float(vals[sel].sum())
                    corners = [(n_val + du) / (n_res + dp) for du in (-u, u) for dp in (0, u) if n_res + dp > 0]
                    lo_c, hi_c = min(corners), max(corners)
                    se_c = float(np.std(vals[sel], ddof=1) / np.sqrt(n_res)) if n_res > 1 else 0.0
                    excess = abs((lo_c + hi_c) / 2 - exact_c) - (5 * se_c + (hi_c - lo_c) / 2 + 2 * se + 1e-9)
                    worst = max(worst, excess)
                    cond_rows.append({"record": rec, "bit": bit, "observable": name, "dense": exact_c,
                                      "engine_lo": lo_c, "engine_hi": hi_c, "se": se_c, "ok": excess <= 0})
    return {"window": window, "carriers": q, "n_traj": n_traj, "rates": list(rates), "rows": rows, "exact": exact,
            "rare_event_allowance": allowance,
            "escalations": result.get("escalations"), "max_terms": result.get("max_terms"),
            "branches": branch, "conditional": cond_rows, "non_frame_events": len(result["non_frame_events"]),
            "unresolved_trajectories": len(result["unresolved_trajectories"]),
            "status": "PASS" if worst <= 0 else "FAIL", "worst_excess": worst}


def surrogate_gap(ops, q, pairs, plus, z, samples, jump):
    """Fixed X/Y jump inside an INT: dense exact versus both Clifford surrogates (jump at INT start/end)."""
    t_jump, c, p = jump
    ints = [o for o in ops if o[2] == "INT" and o[0] < t_jump < o[0] + o[1] and c in o[3]]
    if not ints:
        raise ValueError("jump not inside an INT")
    o = ints[0]
    qubits = list(range(q + 1))
    rho0 = bell_rho(q, pairs, plus)
    rates = {k: 0.0 for k in qubits}
    out = {}
    eps = 1e-9
    for label, tj in (("exact", t_jump), ("at_start", o[0] + eps), ("at_end", o[0] + o[1] + eps)):
        run = DenseRun(qubits, rho0, rates, z)
        out[label] = run.run(ops, max(t for t, _ in samples), samples, jumps=[(tj, c, p)])
    last = samples[-1]
    gaps = {}
    for name, ops_ in all_paulis(qubits).items():
        ex, _ = expectation_of(out["exact"][last], qubits, ops_)
        s1, _ = expectation_of(out["at_start"][last], qubits, ops_)
        s2, _ = expectation_of(out["at_end"][last], qubits, ops_)
        gaps[name] = max(abs(ex - s1), abs(ex - s2))
    worst_name = max(gaps, key=gaps.get)
    return {"jump": {"time": t_jump, "carrier": c, "pauli": p}, "max_gap_to_surrogates": gaps[worst_name],
            "observable": worst_name, "single_frame_invalid": gaps[worst_name] > 1e-6}


class _WordEmitter:
    """Reuse the compiler's literal SWAP and CNOT words on local carriers."""

    def __init__(self, durations):
        self.mu, self.z, self.a = durations.ints
        self.macro = 0

    def swap(self, ops, t, x, y, r=0):
        from .compiler import CycleCompiler
        return CycleCompiler._swap(self, ops, t, x, y, r)

    def cnot(self, ops, t, c, tgt, r=1):
        from .compiler import CycleCompiler
        return CycleCompiler._cnot(self, ops, t, c, tgt, r)


def find_vertical(layers, ops, inst, group=0, last_batch=True):
    """A vertical macro of `group` (last batch if requested): carriers (x top, d data, p port), interval."""
    verts = [m for m in layers if m["layer"] == "vertical" and m["group"] == group and m.get("cycle", 0) == 0]
    meta = verts[-1] if last_batch else verts[0]
    layer_ops = [o for o in ops if meta["start"] <= o[0] < meta["end"]]
    first_macro = min(o[8] for o in layer_ops)
    mops = [o for o in layer_ops if o[8] == first_macro]
    ints = [o for o in mops if o[2] == "INT"]
    swap_pair = set(ints[0][3])                 # SWAP(d, p) operands
    cnot_pair = set(ints[3][3])                 # CNOT operands (x, p)
    p = (swap_pair & cnot_pair).pop()
    d = (swap_pair - {p}).pop()
    x = (cnot_pair - {p}).pop()
    return x, d, p, meta["start"], meta["end"], mops


def standard_windows(ops, layers, inst, durations, data_set, rates_profiles, n_traj=20000, seed=7, exact=False):
    """W0 quiet, W1 CNOT word, W2 SWAP word, W3 vertical+readout+reset (cut out of T34), W4 synthetic feedback,
    plus fixed X/Y/Z jump controls at z/3 inside an INT.  Returns a report."""
    z = durations.ints[1]
    a = durations.ints[2]
    dsw = durations.i(durations.delta_sw)
    tcn = durations.i(durations.tau_cnot)
    x, d, p, vs, ve, mops = find_vertical(layers, ops, inst, group=0, last_batch=True)
    readout = next(m for m in layers if m["layer"] == "readout" and m["group"] == 0 and m.get("cycle", 0) == 0)
    reports = []
    for profile in rates_profiles:
        gD, gA = profile["gamma_D"], profile["gamma_A"]
        # W0 quiet: carriers (d:DATA, a:AUX), ref 2
        q = 2
        rates = [gD, gA]
        samples = [(t, "R") for t in (0, 10, 25, 40, 60)]
        reports.append(compare("W0 quiet wait (DATA+AUX, Bell DATA-ref)", [], q, [(0, 2)], [], rates, z, samples,
                               n_traj=n_traj, seed=seed, horizon=60, exact=exact) | {"profile": profile["name"]})
        # W1 CNOT word on (x, p) cut from T34
        w1 = extract(ops, [x, p], vs + dsw, vs + dsw + tcn)
        rates = [gA, gA]
        int_op = next(o for o in w1 if o[2] == "INT")
        ts = sorted({0, int_op[0], int_op[0] + z // 3 if z % 3 == 0 else int_op[0] + z / 3,
                     int_op[0] + 2 * z / 3, int_op[0] + z, tcn})
        samples = [(t, s) for t in ts for s in ("L", "R")]
        reports.append(compare("W1 CNOT word x->p (cut from T34 group 0)", w1, 2, [(1, 2)], [0], rates, z,
                               samples, n_traj=n_traj, seed=seed + 1, exact=exact) | {"profile": profile["name"]})
        # W2 first SWAP(d, p) word of the same vertical macro
        w2 = extract(ops, [d, p], vs, vs + dsw)
        rates = [gD, gA]
        int2 = [o for o in w2 if o[2] == "INT"][1]
        ts = sorted({0, int2[0], int2[0] + z / 3, int2[0] + z, dsw})
        samples = [(t, s) for t in ts for s in ("L", "R")]
        reports.append(compare("W2 SWAP word d<->p (cut from T34 group 0)", w2, 2, [(0, 2)], [], rates, z,
                               samples, n_traj=n_traj, seed=seed + 2, exact=exact) | {"profile": profile["name"]})
        # W3 vertical macro + readout + reset on (x, d, p), last batch of group 0
        end = readout["end"] + a
        w3 = extract(ops, [x, d, p], vs, end)
        rates = [gA, gD, gA]
        ts = sorted({0, dsw, dsw + tcn, 2 * dsw + tcn, readout["start"] - vs, readout["end"] - vs, end - vs})
        samples = [(t, s) for t in ts for s in ("L", "R")]
        reports.append(compare("W3 vertical macro + readout + reset (cut from T34 group 0, last batch)", w3, 3,
                               [(1, 3)], [0], rates, z, samples, n_traj=n_traj, seed=seed + 3, exact=exact)
                       | {"profile": profile["name"]})
        # W4 synthetic: prep, vertical, readout, reset, record-controlled Z on DATA, idle tail
        em = _WordEmitter(durations)
        w4 = [(0, a, "ACT", (0,), -1, "PREP_X", (), "", 0)]
        t = em.swap(w4, a, 1, 2)
        t = em.cnot(w4, t, 0, 2)
        t = em.swap(w4, t, 1, 2)
        w4.append((t, a, "ACT", (0,), -1, "MX", (), "w:0", 9))
        t += a
        w4 += [(t, a, "ACT", (0,), -1, "RESET_Z", (), "", 9), (t, a, "ACT", (2,), -1, "RESET_Z", (), "", 9),
               (t, a, "ACT", (1,), -1, "PAULI", ("w:0",), "", 9)]
        t += a
        tail = t + 3 * a
        masks = {1: {"x": [], "z": ["w:0"]}}
        rates = [gA, gD, gA]
        ts = sorted({0, a, t - 2 * a, t - a, t, tail})
        samples = [(tt, s) for tt in ts for s in ("L", "R")]
        reports.append(compare("W4 synthetic: prep, vertical, readout, reset, feedback Z^s on DATA, idle tail",
                               w4, 3, [(1, 3)], [], rates, z, samples, n_traj=n_traj, seed=seed + 4,
                               masks=masks, horizon=tail, exact=exact) | {"profile": profile["name"], "synthetic": True})
    # fixed jump controls on W1 at z/3 into the INT, no stochastic noise
    w1 = extract(ops, [x, p], vs + dsw, vs + dsw + tcn)
    int_op = next(o for o in w1 if o[2] == "INT")
    t_j = int_op[0] + z / 3
    samples = [(t, s) for t in sorted({int_op[0] + z, tcn}) for s in ("L", "R")]
    controls = []
    for pauli in ("X", "Y", "Z"):
        rep = compare(f"jump control {pauli} on resident x at z/3", w1, 2, [(1, 2)], [0], [0.0, 0.0], z, samples,
                      n_traj=200, seed=seed + 10, fixed_jumps=[(t_j, 0, pauli)], exact=exact)
        gap = surrogate_gap(w1, 2, [(1, 2)], [0], z, samples, (t_j, 0, pauli))
        rep["surrogate"] = gap
        if exact:
            rep["expected"] = "exact: generalized stabilizer reproduces the dense value"
            rep["max_abs_difference"] = max(abs((r["engine_lo"] + r["engine_hi"]) / 2 - r["dense"]) for r in rep["rows"])
            rep["status"] = "PASS" if rep["max_abs_difference"] < 1e-9 and rep["status"] == "PASS" else "FAIL"
        else:
            rep["expected"] = ("unresolved (single frame invalid)" if pauli in "XY" else "resolved (Z commutes with CZ)")
        controls.append(rep)
    return {"windows": reports, "controls": controls,
            "cut_window_carriers": {"x_top": x, "d_data": d, "p_port": p, "vertical_start": vs, "vertical_end": ve}}


def v112_compact_crossval(events_path, csv_path, n_traj=20000, seed=31, exact=False):
    """Independent check against the v1.12 [[4,2,2]] compact cycle (v8.8.1 evidence, original
    event and duration semantics kept): exact dense integration versus its saved exact V(t), and
    the frame engine versus the same values within its interval and 5 standard errors."""
    import csv
    import gzip
    import json
    from fractions import Fraction
    from math import lcm

    table = json.loads(gzip.decompress(open(events_path, "rb").read()))
    names = table["installation"]["carriers"]
    index = {c: k for k, c in enumerate(names)}
    dur = {k: Fraction(v) for k, v in table["durations"].items()}
    scale = lcm(*(f.denominator for f in dur.values()))
    periods = table["periods"]

    def period_of(t):
        for p in periods:
            if Fraction(p["start"]) <= t < Fraction(p["end"]):
                return p["number"]
        return periods[-1]["number"]

    ops = []
    for o in table["operations"]:
        start, length = Fraction(o["start"]), Fraction(o["duration"])
        kind = o["kind"]
        if kind == "INT":
            operands, med = (index[o["args"][0]], index[o["args"][1]]), 0
        elif kind in ("IN", "OUT"):
            operands, med = (index[o["args"][0]],), 0
        else:
            operands, med = (index[o["args"][0]],), -1
        deco = {"SYNDROME_PAULI": "PAULI", "CZ": ""}.get(o["decoration"], o["decoration"] or "")
        write = o["writes"][0] if o["writes"] else ""
        ops.append((int(start * scale), int(length * scale), kind, operands, med, deco, tuple(o["reads"]), write,
                    period_of(start) if deco == "PAULI" else 0))
    masks = {}
    for p in periods:
        for c, m in p["correction_masks"].items():
            masks[(index[c], p["number"])] = m
    rates_real = {k: Fraction(v) for k, v in table["noise_rates"].items()}
    data = set(index[c] for c in table["data"])
    rates = [float(rates_real["data" if k in data else "aux"]) / scale for k in range(len(names))]
    z = int(dur["cz"] * scale)
    horizon = Fraction(table["horizon"]) * scale
    side_map = {"initial": "R", "before_completion": "L", "after_ACT_completion": "R", "interior": "L",
                "quiet": "R"}
    rows = []
    with open(csv_path, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["side"] not in side_map:
                continue
            rows.append((float(Fraction(r["time"]) * scale), side_map[r["side"]], float(r["V"]), r["side"]))
    samples = sorted({(t, s) for t, s, _, _ in rows}, key=lambda ts: (ts[0], ts[1] == "R"))
    q = len(names)
    psi = np.zeros(2 ** q, dtype=complex)
    psi[0] = psi[int("1111" + "0" * (q - 4), 2)] = 1 / np.sqrt(2)
    rho0 = np.outer(psi, psi.conj())
    dense_rates = {k: rates[k] for k in range(q)}
    dense = DenseRun(list(range(q)), rho0, dense_rates, z, records_masks=masks)
    snaps = dense.run(ops, float(horizon), samples)
    xs = {0: "X", 1: "X", 2: "X", 3: "X"}
    zs = {0: "Z", 1: "Z", 2: "Z", 3: "Z"}
    worst_dense = 0.0
    dense_v = {}
    for key in samples:
        vx, _ = expectation_of(snaps[key], list(range(q)), xs)
        vz, _ = expectation_of(snaps[key], list(range(q)), zs)
        dense_v[key] = 1 - (vx + vz) / 2
    for t, s, v, side in rows:
        worst_dense = max(worst_dense, abs(dense_v[(t, s)] - v))
    engine = FrameEngine(q, ops, rates, z, {"X": xs, "Z": zs}, masks=masks)
    rng = np.random.Generator(np.random.PCG64(seed))
    jumps = engine.sample_jumps(n_traj, float(horizon), rng)
    ref = local_runner(q - 1, [])
    ref.tab = __import__("i1v890.stabilizer", fromlist=["Tableau"]).Tableau(q)
    ref.tab.h(0)
    for k in (1, 2, 3):
        ref.tab.cnot(0, k)
    result = engine.run(ref, n_traj, float(horizon), samples, jumps,
                        coin_rng=np.random.Generator(np.random.PCG64(seed + 1)), exact=exact,
                        gsf_rng=np.random.Generator(np.random.PCG64(seed + 2)))
    worst_engine = 0.0
    widths = []
    allowance = rare_event_allowance(rates, float(horizon), n_traj)
    for t, s, v, side in rows:
        summ = summarize(result["samples"][(t, s)], n_traj)
        lo = 1 - (summ["X"]["hi"] + summ["Z"]["hi"]) / 2
        hi = 1 - (summ["X"]["lo"] + summ["Z"]["lo"]) / 2
        se = (summ["X"]["mc_se"] + summ["Z"]["mc_se"]) / 2
        widths.append(hi - lo)
        worst_engine = max(worst_engine, abs((lo + hi) / 2 - v) - (5 * se + (hi - lo) / 2 + allowance))
    return {"source": "code/continuous_replay_v1.12/results_full_cycle (v8.8.1 evidence; semantics kept)",
            "samples_compared": len(rows), "dense_max_abs_difference": worst_dense,
            "dense_status": "PASS" if worst_dense < 1e-9 else "FAIL",
            "engine_n_traj": n_traj, "engine_worst_excess": worst_engine, "rare_event_allowance": allowance,
            "engine_status": "PASS" if worst_engine <= 0 else "FAIL",
            "engine_max_interval_width": max(widths), "engine_unresolved_trajectories":
                len(result["unresolved_trajectories"]), "exact": exact, "escalations": result.get("escalations"),
            "max_terms": result.get("max_terms")}
