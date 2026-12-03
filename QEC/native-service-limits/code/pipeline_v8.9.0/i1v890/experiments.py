"""T34 continuous-noise runs on the verified native cycle (D1 items 3 and 5, D4 noise profiles).

V(t) = sum_j (1 - <g_j>)/2 over the original checks on the DATA carriers, averaged over
genuine records (ct:energy).  Samples sit on both sides of every DATA-carrier ACT
completion, at group and cycle boundaries, inside one INT per vertical layer, and on the
idle tail.  Between consecutive samples V is continuous: pulses on NONDATA carriers do
not change the record-averaged DATA state, INT completions are continuous, and DATA is
touched only by ACTs (sampled on both sides).  The all-time envelope uses
|dV/dt| <= sum_j [2 sum_{c in supp g_j} gamma_c + (pi/2z) n_j] with n_j the DATA carriers
of g_j that run an INT in the interval.
"""
from __future__ import annotations

from math import exp, pi

import numpy as np

from .compiler import compile_cycle
from .constants import S_F
from .ideal import Runner
from .noise import FrameEngine, energy_summary
from .rules import correction_masks, right_inverse_matrix


def check_observables(member, injection):
    obs = {}
    for typ, lst in (("X", member.x_checks), ("Z", member.z_checks)):
        for idx, (_, supp) in enumerate(lst):
            obs[f"{typ}{idx}"] = {injection.carriers[d]: typ for d in supp}
    return obs


def build_policy(member, inst, injection, durations, g, cycles, tail_int):
    """ct:achievable policy: floor(H/T) complete cycles from time zero, then idle to H."""
    res = compile_cycle(member, inst, injection, durations, g, cycles=cycles)
    R = right_inverse_matrix(member)
    masks = {}
    final_macros = sorted({op[8] for op in res["ops"] if op[5] == "PAULI"})
    for cycle, macro in enumerate(final_macros):
        for d, m in correction_masks(member, R, cycle).items():
            masks[(injection.carriers[d], macro)] = m
    horizon = res["end"] + tail_int
    return res, masks, horizon


def sample_plan(res, data_set, durations, horizon, tail_points=4):
    z = durations.ints[1]
    times = set()
    for op in res["ops"]:
        if op[2] == "ACT" and op[3][0] in data_set:
            times.add((op[0] + op[1], "L"))
            times.add((op[0] + op[1], "R"))
    for op in res["ops"]:
        # partition the time axis at every INT with a DATA operand: the slope bound then applies only inside it
        if op[2] == "INT" and (op[3][0] in data_set or op[3][1] in data_set):
            times.add((op[0], "R"))
            times.add((op[0] + op[1], "L"))
    for meta in res["layers"]:
        if meta["layer"] in ("prep", "readout", "reset", "final"):
            times.add((meta["end"], "L"))
            times.add((meta["end"], "R"))
        if meta["layer"] == "vertical":
            ints = [o for o in res["ops"] if o[2] == "INT" and meta["start"] <= o[0] < meta["end"]
                    and (o[3][0] in data_set or o[3][1] in data_set)]
            if ints:
                first = min(ints, key=lambda o: o[0])
                times.add((first[0] + z / 3, "L"))
    end = res["end"]
    for k in range(1, tail_points + 1):
        times.add((end + (horizon - end) * k / tail_points, "R"))
    times.add((0, "R"))
    return sorted(times, key=lambda ts: (ts[0], ts[1] == "R"))


def encoded_reference(member, inst, injection):
    runner = Runner(inst, injection, member, member.n)
    runner.bell_data_reference()
    runner.project_all_checks()
    return runner


def rates_vector(inst, injection, member, gamma_d, gamma_a):
    rates = np.full(inst.N + member.n, gamma_a, dtype=float)
    rates[inst.N:] = 0.0
    for c in injection.carriers:
        rates[c] = gamma_d
    return rates


def per_traj_energy(sample_values, names, n_traj):
    lo = np.zeros(n_traj)
    hi = np.zeros(n_traj)
    for name in names:
        values, unresolved, _ = sample_values[name]
        e = (1 - values) / 2
        lo += np.where(unresolved, 0.0, e)
        hi += np.where(unresolved, 1.0, e)
    return lo, hi


def envelope(samples, summaries, res, data_set, member, injection, durations, gamma_d):
    """Max over consecutive sample intervals of the continuous-variation envelope of V."""
    z = durations.ints[1]
    ints = [o for o in res["ops"] if o[2] == "INT"]
    supp = [[injection.carriers[d] for d in s] for _, s in member.x_checks + member.z_checks]
    worst = None
    keys = [k for k in samples if k in summaries]
    for (t1, s1), (t2, s2) in zip(keys, keys[1:]):
        if t2 <= t1:
            continue
        running = set()
        for o in ints:
            if o[0] < t2 and o[0] + o[1] > t1:
                running.update(c for c in o[3] if c in data_set)
        slope = sum(2 * gamma_d * len(sj) + (pi / (2 * z)) * len(set(sj) & running) for sj in supp)
        a, b = summaries[(t1, s1)], summaries[(t2, s2)]
        bound = (a["V_hi"] + b["V_hi"] + slope * (t2 - t1)) / 2 + 3 * max(a["V_mc_se"], b["V_mc_se"])
        if worst is None or bound > worst["V_envelope_hi"]:
            worst = {"t1": t1, "t2": t2, "V_envelope_hi": bound, "slope_bound": slope}
    return worst


def run_profile(member, inst, injection, durations, g, profile, *, n_traj, seed, cycles=2, tail_fraction=0.5,
                jumps=None, exact=False):
    T_int = None
    probe = compile_cycle(member, inst, injection, durations, g, cycles=1, keep_ops=False)
    T_int = probe["end"]
    tail = int(T_int * tail_fraction)
    res, masks, horizon = build_policy(member, inst, injection, durations, g, cycles, tail)
    data_set = set(injection.carriers)
    scale = durations.scale
    gamma_d = profile["gamma_D"] / scale        # per integer time unit
    gamma_a = profile["gamma_A"] / scale
    rates = rates_vector(inst, injection, member, gamma_d, gamma_a)
    observables = check_observables(member, injection)
    samples = sample_plan(res, data_set, durations, horizon)
    engine = FrameEngine(inst.N + member.n, res["ops"], rates, durations.ints[1], observables, masks=masks)
    rng = np.random.Generator(np.random.PCG64(seed))
    mode = profile.get("mode", "poisson")
    if jumps is None:
        jumps = engine.sample_jumps(n_traj, horizon, rng, mode=mode)
    reference = encoded_reference(member, inst, injection)
    out = engine.run(reference, n_traj, horizon, samples, jumps,
                     coin_rng=np.random.Generator(np.random.PCG64(seed + 1)), exact=exact,
                     gsf_rng=np.random.Generator(np.random.PCG64(seed + 2)))
    names = list(observables)
    # unresolved probability mass and range of influence (D1 item 3; work order step 3)
    rec_total = len(out["records"]) * n_traj
    rec_unres = sum(len(r["unresolved_trajectories"]) for r in out["records"].values())
    traj_unres_rec = set()
    for r in out["records"].values():
        traj_unres_rec.update(r["unresolved_trajectories"])
    worst_pairs = 0.0
    checks_touched = set()
    for key in samples:
        sv = out["samples"][key]
        pairs = 0
        for name in names:
            unres = sv[name][1]
            if unres.any():
                checks_touched.add(name)
            pairs += int(unres.sum())
        worst_pairs = max(worst_pairs, pairs / (n_traj * len(names)))
    unresolved_summary = {
        "record_instances": rec_total, "unresolved_record_instances": rec_unres,
        "trajectories_with_any_unresolved_record": len(traj_unres_rec),
        "trajectory_mass_with_unresolved_record": len(traj_unres_rec) / n_traj,
        "trajectories_with_any_unresolved_check": len(out["unresolved_trajectories"]),
        "records_ever_unresolved": sum(1 for r in out["records"].values() if r["unresolved_trajectories"]),
        "checks_ever_unresolved": len(checks_touched),
        "max_unresolved_check_fraction_at_a_sample": worst_pairs,
        "exact_replay": "all records replay bit for bit from the saved jumps and seeds; unresolved ones are surrogate samples",
    }
    summaries = {}
    total_rate = 3 * float(rates.sum())
    for key in samples:
        sv = out["samples"][key]
        if mode == "poisson":
            summaries[key] = energy_summary(sv, n_traj, names)
        else:
            # stratified: V(t) = e^-L V0 + L e^-L E1 + R2, |R2| <= (1 - e^-L (1 + L)) m
            lam = total_rate * key[0]
            lo, hi = per_traj_energy(sv, names, n_traj)
            before = jumps[0] < key[0]
            jt = np.empty(n_traj)
            jt[jumps[1]] = jumps[0]
            before = jt < key[0]
            ideal = energy_summary(sv, n_traj, names)["V_ideal"]
            if before.sum() >= 2:
                e1_lo, e1_hi = float(lo[before].mean()), float(hi[before].mean())
                se1 = float(((lo[before] + hi[before]) / 2).std(ddof=1) / np.sqrt(before.sum()))
            else:
                e1_lo = e1_hi = ideal
                se1 = 0.0
            r2 = (1 - exp(-lam) * (1 + lam)) * member.m
            p0, p1 = exp(-lam), lam * exp(-lam)
            summaries[key] = {"V_lo": p0 * ideal + p1 * e1_lo, "V_hi": p0 * ideal + p1 * e1_hi + r2,
                              "V_mc_se": p1 * se1, "V_ideal": ideal, "Lambda": lam, "R2": r2,
                              "E1_lo": e1_lo, "E1_hi": e1_hi,
                              "trajectories_with_unresolved_checks": None}
    T_float = T_int / scale
    m = member.m
    w = max(len(s) for _, s in member.x_checks + member.z_checks)
    v_inc = 0
    inc = {}
    for _, s in member.x_checks + member.z_checks:
        for d in s:
            inc[d] = inc.get(d, 0) + 1
    v_inc = max(inc.values())
    from .rules import duration_formula
    nus = [meta["nu"] for meta in res["layers"] if meta["layer"] == "reset" and meta.get("cycle", 0) == 0]
    tbar = duration_formula(inst, durations, nus)["Tbar_float"]
    gamma_sigma = profile["gamma_D"] + profile["gamma_A"]
    r_cyc = 3 * gamma_sigma * S_F * m * tbar
    bound_in_cycle = v_inc * w * g + r_cyc
    final_ends = [meta["end"] for meta in res["layers"] if meta["layer"] == "final"]
    v_out = [summaries[(t, "R")] for t in final_ends]
    max_V = max(s["V_hi"] for s in summaries.values())
    env = envelope(samples, summaries, res, data_set, member, injection, durations, gamma_d)
    table = [{"time": k[0] / scale, "side": k[1], **{kk: vv for kk, vv in summaries[k].items()}} for k in samples]
    return {
        "profile": profile, "n_traj": n_traj, "seed": seed, "cycles": cycles, "T": T_float,
        "horizon": horizon / scale, "Tbar": tbar, "r_cyc_S_F_4096": r_cyc, "m": m, "w": w, "v": v_inc, "g": g,
        "two_gamma_D_w_T": 2 * profile["gamma_D"] * w * T_float,
        "bound_V_in_plus_vwg_plus_r_cyc": bound_in_cycle,
        "bound_discriminating": bound_in_cycle < m,
        "V_out_per_cycle": v_out, "max_sampled_V_hi": max_V,
        "max_sampled_V_ideal": max(s["V_ideal"] for s in summaries.values()),
        "all_time_envelope": env, "samples": len(samples),
        "non_frame_events": len(out["non_frame_events"]),
        "unresolved_trajectories": len(out["unresolved_trajectories"]),
        "random_reference_records": sum(1 for r in out["records"].values() if r["reference_random"]),
        "unresolved_summary": unresolved_summary, "exact": exact,
        "escalations": out.get("escalations"), "deescalations": out.get("deescalations"),
        "max_terms": out.get("max_terms"), "escalated_at_end": out.get("escalated_at_end"),
        "table": table,
        "logs": {"jumps": {"time": jumps[0].tolist(), "traj": jumps[1].tolist(), "carrier": jumps[2].tolist(),
                           "pauli": jumps[3].tolist()},
                 "records": out["records"], "non_frame_events": out["non_frame_events"]},
    }


def idle_tail_only(member, inst, injection, gamma_d, gamma_a, horizon, n_traj, seed, scale=1):
    """H < T branch: no cycle starts; quiet evolution from the encoded input (ct:quiet-tail)."""
    rates = rates_vector(inst, injection, member, gamma_d / scale, gamma_a / scale)
    observables = check_observables(member, injection)
    samples = [(horizon * k / 4, "R") for k in range(5)]
    engine = FrameEngine(inst.N + member.n, [], rates, 1, observables, masks={})
    rng = np.random.Generator(np.random.PCG64(seed))
    jumps = engine.sample_jumps(n_traj, horizon, rng)
    out = engine.run(encoded_reference(member, inst, injection), n_traj, horizon, samples, jumps)
    rows = []
    worst = 0.0
    for key in samples:
        s = energy_summary(out["samples"][key], n_traj, list(observables))
        t = key[0]
        exact = sum((1 - exp(-4 * (gamma_d / scale) * len(o) * t)) / 2 for o in observables.values())
        dev = abs((s["V_lo"] + s["V_hi"]) / 2 - exact) - 5 * s["V_mc_se"] - (s["V_hi"] - s["V_lo"]) / 2 - 1e-12
        worst = max(worst, dev)
        rows.append({"time": t / scale, "V_engine_lo": s["V_lo"], "V_engine_hi": s["V_hi"], "mc_se": s["V_mc_se"],
                     "V_exact_quiet": exact})
    return {"rows": rows, "status": "PASS" if worst <= 0 else "FAIL", "horizon": horizon / scale}
