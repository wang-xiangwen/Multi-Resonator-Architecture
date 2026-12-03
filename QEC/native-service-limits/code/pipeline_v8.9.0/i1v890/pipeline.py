"""First-round reproduction run, replay and certify entry points (work order sections 3-4).

Every run writes into a new directory: receipt.json (machine-readable), MANIFEST.sha256,
log.txt, and one folder per result label.  A failing step keeps the receipts of the
completed steps and records the first failing rule, its input and the log.
"""
from __future__ import annotations

import datetime as dt
import json
import platform
import sys
import time
import traceback
from fractions import Fraction
from pathlib import Path

import numpy as np

from . import (SCHEMA_PREFIX, __version__, certificate, compiler, constants, crossval, experiments, ideal,
               injection as ij, installation as ins, member as mm, native, partition as pt, pilot, residency,
               support)
from .canon import SpecError, file_sha256, identity, jsonable, read_json, write_json
from .rules import Durations, groups_of

PKG = Path(__file__).resolve().parents[1]
PROJECT = PKG.parents[1]

LABELS = {
    "placement": "放置证书",
    "toy": "玩具原生与反馈",
    "continuous": "连续交叉验证与传播区间",
    "pilot": "M16 试点",
    "residency_support": "驻留计数与支持抽查",
    "exact_noise": "广义稳定子精确噪声",
}


class Log:
    def __init__(self, path, *, append=False):
        self.path = path
        self.t0 = time.perf_counter()
        if not append:
            path.write_text("", encoding="utf-8")

    def __call__(self, message):
        line = f"[{time.perf_counter() - self.t0:9.2f}s] {message}"
        print(line, flush=True)
        with self.path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(line + "\n")


def environment():
    env = {"python": sys.version, "executable": sys.executable, "platform": platform.platform(),
           "machine": platform.machine(), "numpy": np.__version__, "package": __version__}
    import scipy
    env["scipy"] = scipy.__version__
    try:
        import mpmath
        env["mpmath"] = mpmath.__version__
    except ImportError:
        env["mpmath"] = None
    return env


def source_binding():
    spec = read_json(PKG / "spec" / "SOURCE_BINDINGS.json")
    tex_dir = PROJECT / spec.get("tex_dir", "source")
    found = {}
    mismatches = []
    for name, want in spec["tex_sha256"].items():
        path = tex_dir / name
        got = file_sha256(path) if path.exists() else None
        found[name] = got
        if got != want:
            mismatches.append(name)
    pdf = PROJECT / spec["pdf"]["file"]
    pdf_sha = file_sha256(pdf) if pdf.exists() else None
    extra = sorted(p.name for p in tex_dir.glob("*.tex") if p.name not in spec["tex_sha256"])
    status = "PASS" if not mismatches and pdf_sha == spec["pdf"]["sha256"] and not extra else "FAIL"
    return {"status": status, "tex_found": found, "tex_mismatches": mismatches, "pdf_sha256": pdf_sha,
            "untracked_tex": extra, "rules": spec["rules"]}


def code_fingerprint():
    """SHA-256 of every source, config, input and spec file of this package (identity of the code run)."""
    out = {}
    for folder in ("i1v890", "configs", "inputs", "spec", "tests"):
        for path in sorted((PKG / folder).rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                out[path.relative_to(PKG).as_posix()] = file_sha256(path)
    for name in ("README.md", "requirements.txt"):
        if (PKG / name).exists():
            out[name] = file_sha256(PKG / name)
    return out


def protected_check():
    path = PKG / "spec" / "PROTECTED_BASELINE.sha256"
    changed, missing = [], []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        want, rel = line.split("  ", 1)
        target = PROJECT / rel
        if not target.exists():
            missing.append(rel)
        elif file_sha256(target) != want:
            changed.append(rel)
    return {"status": "PASS" if not changed and not missing else "FAIL", "files": len(path.read_text().splitlines()),
            "changed": changed, "missing": missing}


def load_m16(labeling="r3"):
    seed = read_json(PKG / "inputs" / "m16_seed.json")
    member = mm.gadget_member("M16" if labeling == "r3" else "M16-r1", seed["H0_rows"], seed["l0"], labeling)
    return member, seed


def load_member(name):
    if name == "M24":
        seed = read_json(PKG / "inputs" / "m24_seed.json")
        return mm.gadget_member(name, seed["H0_rows"], seed["l0"], "r3"), seed
    if name in ("M16", "M16-r1"):
        return load_m16("r1" if name == "M16-r1" else "r3")
    raise SpecError("seed:family", "unknown frozen member", member=name)


def load_t34():
    spec = read_json(PKG / "inputs" / "t34_hs.json")
    return mm.make_member("T34", spec["Hs_rows"], spec["ell"], kind="toy", labeling="given"), spec


def durations_of(triple):
    return Durations.of(*[Fraction(x) for x in triple])


def _data_index(member, label):
    kind, rest = label.split("(")
    a, b = (int(x) for x in rest.rstrip(")").split(","))
    return member.vv(a, b) if kind == "VV" else member.cc(a, b)


def ops_to_json(ops):
    cols = {"start": [], "dur": [], "kind": [], "operands": [], "mediator": [], "deco": [], "reads": [],
            "write": [], "macro": []}
    for o in ops:
        for key, value in zip(cols, o):
            cols[key].append(list(value) if isinstance(value, tuple) else value)
    return cols


def ops_from_json(cols):
    return [(s, d, k, tuple(o), m, dc, tuple(r), w, mc) for s, d, k, o, m, dc, r, w, mc in
            zip(cols["start"], cols["dur"], cols["kind"], cols["operands"], cols["mediator"], cols["deco"],
                cols["reads"], cols["write"], cols["macro"])]


# ---------------------------------------------------------------------------- steps
def step_placement(out, cfg, log):
    d = out / "placement"
    seed_info = read_json(PKG / "inputs" / "m16_seed.json")
    cert = mm.seed_certificate(seed_info["H0_rows"], seed_info["l0"])
    write_json(d / "seed_certificate.json", cert)
    member, _ = load_m16("r3")
    facts = mm.member_facts(member)
    write_json(d / "member_M16.json", {**member.as_json(), "facts": facts,
                                      "x_checks": [[list(l), list(s)] for l, s in member.x_checks],
                                      "z_checks": [[list(l), list(s)] for l, s in member.z_checks]})
    inst = ins.installation_for(member.n)
    write_json(d / "installation.json", {"K": inst.K, "B": inst.B, "N": inst.N, "sha256": inst.sha256,
                                         "mediators": [list(n) for n in inst.names],
                                         "carrier_home_other": [[int(h), int(o)] for h, o in zip(inst.home, inst.other)],
                                         "ports": sorted([list(s), c] for s, c in inst.ports.items()),
                                         "top": sorted([list(s), c] for s, c in inst.top.items()),
                                         "bottom": sorted([list(s), c] for s, c in inst.bottom.items())})
    log(f"M16 member n={member.n} K={inst.K} N={inst.N} B={inst.B}")
    part, prep = pt.build_partition(inst, member.n, full_scan=True)
    write_json(d / "partition.json", {**prep, "m_b": part.m_b.tolist(), "carrier_part": part.carrier_part.tolist()})
    log(f"partition a={part.a} shift={part.shift2} |Q|={len(part.Q)} M={part.M}")
    injections = {}
    canon = ij.canonical_injection(member, inst)
    injections["canonical_r3"] = canon
    rng = np.random.Generator(np.random.PCG64(cfg["m16"]["random_injection_seed"]))
    sites = rng.choice(len(inst.sites), member.n, replace=False)
    injections["random_bottom_r3_pcg64"] = ij.from_sites(member, inst, sites, {
        "rule": "uniform random bottom-slot injection", "generator": "numpy PCG64",
        "seed": cfg["m16"]["random_injection_seed"]})
    all_rng = np.random.Generator(np.random.PCG64(cfg["m16"]["random_injection_seed"] + 1))
    any_carriers = all_rng.choice(inst.N, member.n, replace=False)
    injections["random_any_carrier_r3_pcg64"] = ij.make_injection(member, inst, any_carriers, {
        "rule": "uniform random injection into all persistent carriers", "generator": "numpy PCG64",
        "seed": cfg["m16"]["random_injection_seed"] + 1})
    # R1 numbering: same frozen H0, R1 labeling, R1's own injection generators (field-by-field comparison)
    member_r1, _ = load_m16("r1")
    injections_r1 = {"r1_canonical": ij.canonical_injection(member_r1, inst)}
    r1rng = np.random.default_rng(20261112 + 4)
    for t in range(3):
        slots = r1rng.choice(inst.K * inst.K, member_r1.n, replace=False)
        injections_r1[f"r1_random_{t}"] = ij.from_sites(member_r1, inst, slots, {
            "rule": "R1 check4 (ii) random bottom slots", "generator": "numpy default_rng(SEED_BASE+4)",
            "draw": t})
    bottom_tiles = np.array([part.carrier_part[inst.bottom[s]] for s in inst.sites])
    slot_order = np.argsort(bottom_tiles, kind="stable")
    l0, h0, ell, h = member_r1.l0, 3 * member_r1.l0 // 8, member_r1.ell, member_r1.h

    def var_cluster(i):
        if i < l0:
            return 1000 + i
        if i < l0 + 8 * h0:
            return (i - l0) // 8
        return (i - l0 - 8 * h0) // 5

    def chk_cluster(a):
        return a // 6 if a < 6 * h0 else (a - 6 * h0) // 8
    keyed = sorted(range(member_r1.n), key=lambda q: ((var_cluster(q // ell), var_cluster(q % ell), 0)
                                                    if q < ell * ell else
                                                    (chk_cluster((q - ell * ell) // h), chk_cluster((q - ell * ell) % h), 1)))
    assign = np.empty(member_r1.n, dtype=int)
    assign[np.array(keyed)] = slot_order[:member_r1.n]
    injections_r1["r1_seed_cluster"] = ij.from_sites(member_r1, inst, assign, {"rule": "R1 check4 (v) seed-cluster"})
    summaries = {}
    for name, inj in list(injections.items()) + list(injections_r1.items()):
        ij.save(d / "injections" / f"{name}.json", inj)
        mem = member if name in injections else member_r1
        summary, cands = certificate.certify(mem, inst, part, inj, packing_seeds=cfg["m16"]["packing_seeds"])
        summary["member_sha256"] = mem.sha256
        write_json(d / "certificates" / f"{name}.json", summary)
        write_json(d / "certificates" / f"{name}.candidates.json.gz",
                   {"fields": certificate.CANDIDATE_FIELDS, "rows": cands})
        summaries[name] = summary
        log(f"certificate {name}: L={summary['L_iota']} B*={summary['B_star']['lo']} "
            f"maxN={summary['max_closed_conflict_neighbourhood']} mult={summary['max_row_multiplicity']}")
    # R1 field-by-field
    ref = read_json(PROJECT / cfg["legacy_reference_files"]["r1_check4"])[0]
    names = {"r1_canonical": 0, "r1_random_0": 1, "r1_random_1": 2, "r1_random_2": 3, "r1_seed_cluster": 8}
    comparison = {}
    for name, k in names.items():
        mine = certificate.r1_compatible(summaries[name])
        theirs = ref["placements"][k]
        diffs = {f: [mine[f], theirs.get(f)] for f in mine if mine[f] != theirs.get(f)}
        comparison[name] = {"r1_placement": theirs["placement"], "fields_compared": len(mine), "diffs": diffs}
    top_level = {"M": [part.M, ref["M"]], "tiles": [part.parts, ref["tiles"]], "K": [inst.K, ref["K"]],
                 "a_tile": [part.a, ref["a_tile"]], "E_GQ": [summaries["r1_canonical"]["E_GQ"], ref["E_GQ"]]}
    r1_dir = PROJECT / cfg["legacy_reference_files"]["r1_dir"]
    sys.path.insert(0, str(r1_dir))
    try:
        from check2_hgp import build as r1_build          # R1 seed algorithm, provenance of the frozen H0
        r1_h0, r1_h, _ = r1_build(16)
        r1_h0_rows = [sorted(int(c) for c in np.nonzero(row)[0]) for row in r1_h0]
        r1_h_rows = tuple(tuple(int(c) for c in np.nonzero(row)[0]) for row in r1_h)
        hs_equal = {"frozen_H0_equals_R1_build16": r1_h0_rows == [sorted(r) for r in seed_info["H0_rows"]],
                    "r1_labeling_Hs_equals_R1_build16": r1_h_rows == member_r1.hs}
    finally:
        sys.path.remove(str(r1_dir))
    top_level["frozen_H0_equals_R1_build16"] = [hs_equal["frozen_H0_equals_R1_build16"], True]
    top_level["r1_labeling_Hs_equals_R1_build16"] = [hs_equal["r1_labeling_Hs_equals_R1_build16"], True]
    write_json(d / "r1_comparison.json", {"placements": comparison, "top_level": top_level, **hs_equal})
    # negatives
    negatives = {}
    good = list(canon.carriers)
    cases = {"duplicate_carrier": good[:-1] + [good[0]], "out_of_range": good[:-1] + [inst.N + 5],
             "wrong_length": good[:-1]}
    for name, carriers in cases.items():
        try:
            ij.make_injection(member, inst, carriers, {"negative": name})
            negatives[name] = {"rejected": False}
        except SpecError as err:
            negatives[name] = {"rejected": True, **err.as_dict()}
    # tampered identity on reload
    tampered = canon.as_json()
    tampered["carriers"] = list(reversed(tampered["carriers"]))
    write_json(d / "negatives" / "tampered_injection.json", tampered)
    try:
        ij.load(d / "negatives" / "tampered_injection.json", member, inst)
        negatives["tampered_identity"] = {"rejected": False}
    except SpecError as err:
        negatives["tampered_identity"] = {"rejected": True, **err.as_dict()}
    try:
        mm.gadget_member("l0=8", [[0, 1, 2, 3, 4, 5, 6, 7]] * 3, 8)
        negatives["rank_deficient_seed_l0_8"] = {"rejected": False}
    except SpecError as err:
        negatives["rank_deficient_seed_l0_8"] = {"rejected": True, **err.as_dict()}
    write_json(d / "negatives.json", negatives)
    ok = (cert["spectral_condition"] and all(not c["diffs"] for c in comparison.values())
          and all(v[0] == v[1] for v in top_level.values()) and all(n["rejected"] for n in negatives.values()))
    return {"status": "PASS" if ok else "FAIL", "seed": {k: cert[k] for k in (
        "gf2_rank", "kernel_dimension", "kernel_nonzero_words_enumerated", "kernel_min_weight",
        "leading_principal_minors", "spectral_condition", "sha256")},
        "member": {"n": member.n, "k": member.k, "m": member.m, "sha256": member.sha256, **facts},
        "installation": {"K": inst.K, "B": inst.B, "N": inst.N, "sha256": inst.sha256},
        "partition": {k: prep[k] for k in ("a_tile", "shift", "Q_size", "M", "parts", "max_m_b",
                                           "full_scan_shifts", "mean_Q", "min_M", "max_M", "sha256")},
        "certificates": {k: {f: v[f] for f in ("L_iota", "max_row_multiplicity", "max_closed_conflict_neighbourhood",
                                               "expected_random_packing_exact", "deterministic_packing",
                                               "B_star", "D_star", "D_star_is_zero", "injection_sha256")}
                         for k, v in summaries.items()},
        "r1_field_by_field": {k: len(v["diffs"]) == 0 for k, v in comparison.items()},
        "negatives_rejected": {k: v["rejected"] for k, v in negatives.items()}}


def step_toy(out, cfg, log):
    d = out / "toy"
    member, spec = load_t34()
    facts = mm.member_facts(member)
    inst = ins.installation_for(member.n)
    inj = ij.canonical_injection(member, inst)
    ij.save(d / "injection_T34_canonical.json", inj)
    dur = durations_of(cfg["t34"]["durations_mu_z_a"])
    g = cfg["t34"]["g_run"]
    res = compiler.compile_cycle(member, inst, inj, dur, g, cycles=1)
    events = {"schema": compiler.EVENT_SCHEMA, "member_sha256": member.sha256, "installation_sha256": inst.sha256,
              "injection_sha256": inj.sha256, "durations": dur.as_json(), "g": g, "cycles": 1,
              "layers": res["layers"], "ops": ops_to_json(res["ops"])}
    ev_sha = write_json(d / "events_T34_cycle.json.gz", events)
    report = native.check_cycle(res["ops"], member, inst, inj, dur, g)
    write_json(d / "validation.json", report)
    log(f"T34 cycle: T={report['T_actual_int']} ops={report['native_ops']} status={report['status']}")
    arch = spec["r3_archive"]
    r3 = next(e for e in read_json(PROJECT / cfg["legacy_reference_files"]["r3_schedule"]) if e["name"] == "toy_3x5")
    layers = res["layers"]
    mine = {"n": member.n, "K": inst.K, "N": inst.N, "m": member.m, "w": facts["w"], "v": facts["v"], "g": g,
            "G_checked": len(groups_of(member, g)), "T": res["end"], "native_ops": report["native_ops"],
            "batches": sum(m["nu"] for m in layers if m["layer"] == "reset"),
            "rounds": sum(1 for m in layers if m["layer"] == "route"),
            "exchanges": sum(m["exchanges"] for m in layers if m["layer"] == "route"),
            "verticals": sum(m["macros"] for m in layers if m["layer"] == "vertical"),
            "max_nu": max(m["nu"] for m in layers if m["layer"] == "reset")}
    r3_diffs = {k: [mine[k], r3[k]] for k in mine if r3.get(k) != mine[k]}
    write_json(d / "r3_comparison.json", {"mine": mine, "r3": {k: r3.get(k) for k in mine}, "diffs": r3_diffs})
    t = time.perf_counter()
    instr = ideal.verify_group_instruments(member, inst, inj, res["ops"], layers, g)
    write_json(d / "instrument.json", instr)
    log(f"labelled instruments: {instr['status']} ({time.perf_counter() - t:.1f}s)")
    res2 = compiler.compile_cycle(member, inst, inj, dur, g, cycles=2)
    split = res2["cycle_starts"][1]
    cyc = [[o for o in res2["ops"] if o[0] < split], [o for o in res2["ops"] if o[0] >= split]]
    error = {_data_index(member, k): v for k, v in cfg["t34"]["known_error"].items()}
    fb = ideal.feedback_test(member, inst, inj, cyc, error)
    # validator on cycle 2 (records of cycle 1 must be read) and the correction-reads check
    rep2 = native.check_cycle(cyc[1], member, inst, inj, dur, g, cycle=1, t0=split)
    fb["cycle_2_validation"] = rep2["status"]
    write_json(d / "feedback.json", fb)
    log(f"feedback: {fb['status']}; cycle-2 validation {rep2['status']}")
    negatives = toy_negatives(res, res2, member, inst, inj, dur, g)
    write_json(d / "negatives.json", negatives)
    # policy: complete cycles then idle to H; and H < T
    T = res["end"]
    policy = {}
    for label, H in (("H_ge_T", 2 * T + T // 2), ("H_lt_T", T // 2)):
        n_cycles = H // T
        pol = compiler.compile_cycle(member, inst, inj, dur, g, cycles=n_cycles) if n_cycles else {"ops": [], "end": 0}
        last_end = max([o[0] + o[1] for o in pol["ops"]], default=0)
        policy[label] = {"H": H, "cycles": n_cycles, "last_completion": last_end, "idle_tail": H - last_end,
                         "all_primitives_complete_in_window": last_end <= H,
                         "tail_has_no_ops": all(o[0] + o[1] <= n_cycles * T for o in pol["ops"])}
    write_json(d / "policy.json", policy)
    regress = {}
    for triple in cfg["t34"]["regression_durations_mu_z_a"]:
        dd = durations_of(triple)
        rr = compiler.compile_cycle(member, inst, inj, dd, g)
        rep = native.check_cycle(rr["ops"], member, inst, inj, dd, g)
        regress["/".join(triple)] = {"status": rep["status"], "T_actual": Fraction(rep["T_actual_int"], dd.scale),
                                     "T_formula": rep.get("T_formula"), "T_le_Tbar": rep.get("T_le_Tbar_exact")}
    write_json(d / "regression_profiles.json", regress)
    ok = (report["status"] == "PASS" and not r3_diffs and instr["status"] == "PASS" and fb["status"] == "PASS"
          and rep2["status"] == "PASS" and all(n["rejected"] for n in negatives.values())
          and all(p["all_primitives_complete_in_window"] and p["tail_has_no_ops"] for p in policy.values())
          and all(r["status"] == "PASS" for r in regress.values()))
    return {"status": "PASS" if ok else "FAIL", "member": {"sha256": member.sha256, **facts},
            "events_sha256": ev_sha, "validation": {k: report[k] for k in report if k != "errors"},
            "r3_field_by_field_diffs": r3_diffs, "instrument": instr["status"],
            "instrument_branches": sum(len(gr["branches"]) for gr in instr["groups"]),
            "feedback": fb["status"], "negatives_rejected": {k: v["rejected"] for k, v in negatives.items()},
            "policy": policy, "regression_profiles": regress}


def toy_negatives(res, res2, member, inst, inj, dur, g):
    ops = list(res["ops"])
    layers = res["layers"]
    out = {}

    def run(name, mutated, cycle=0, t0=0):
        try:
            rep = native.check_cycle(mutated, member, inst, inj, dur, g, cycle=cycle, t0=t0)
            out[name] = {"rejected": rep["status"] != "PASS", "first_error": (rep["errors"] or [None])[0]}
        except SpecError as err:
            out[name] = {"rejected": True, "first_error": err.as_dict()}
    reset = next(m for m in layers if m["layer"] == "reset")
    victim = next(o for o in ops if o[0] == reset["start"] and o[5] == "RESET_Z")
    run("missing_group_reset", [o for o in ops if o is not victim])
    idle = next(m for m in layers if m["layer"] == "route" and m["exchanges"] == 0)
    width = idle["end"] - idle["start"]
    run("idle_round_deleted", [o if o[0] < idle["end"] else (o[0] - width,) + o[1:] for o in ops])
    some_in = next(o for o in ops if o[2] == "IN")
    run("footprint_overlap", ops + [(some_in[0], some_in[1], "OUT", some_in[3], some_in[4], "", (), "", -1)])
    some_int = next(o for o in ops if o[2] == "INT")
    resident = some_int[3][0]
    run("resident_ACT", ops + [(some_int[0], dur.ints[2], "ACT", (resident,), -1, "Y_PLUS", (), "", -1)])
    split = res2["cycle_starts"][1]
    c2 = [o for o in res2["ops"] if o[0] >= split]
    stale = []
    swapped = False
    for o in c2:
        if o[5] == "PAULI" and o[6] and not swapped:
            o = o[:6] + (tuple(r.replace("1:", "0:", 1) for r in o[6]),) + o[7:]
            swapped = True
        stale.append(o)
    run("old_cycle_record_used", stale, cycle=1, t0=split)
    return out


def step_continuous(out, cfg, log):
    d = out / "continuous"
    member, _ = load_t34()
    inst = ins.installation_for(member.n)
    inj = ij.canonical_injection(member, inst)
    dur = durations_of(cfg["t34"]["durations_mu_z_a"])
    g = cfg["t34"]["g_run"]
    res = compiler.compile_cycle(member, inst, inj, dur, g)
    nc = cfg["noise"]
    t = time.perf_counter()
    windows = crossval.standard_windows(res["ops"], res["layers"], inst, dur, set(inj.carriers),
                                       nc["window_profiles"], n_traj=nc["window_trajectories"], seed=nc["window_seed"])
    write_json(d / "windows.json.gz", windows)
    wsum = [{"window": w["window"], "profile": w["profile"], "status": w["status"],
             "unresolved_trajectories": w["unresolved_trajectories"], "n_traj": w["n_traj"],
             "rows": len(w["rows"]), "conditional_rows": len(w["conditional"]),
             "max_interval_width": max((r["engine_hi"] - r["engine_lo"]) for r in w["rows"]) if w["rows"] else 0,
             "branches": w["branches"]} for w in windows["windows"]]
    csum = [{"control": c["window"], "status": c["status"], "unresolved": c["unresolved_trajectories"],
             "expected": c["expected"], "surrogate": c["surrogate"]} for c in windows["controls"]]
    log(f"windows: {sum(w['status'] == 'PASS' for w in wsum)}/{len(wsum)} PASS, controls "
        f"{sum(c['status'] == 'PASS' for c in csum)}/{len(csum)} ({time.perf_counter() - t:.1f}s)")
    v112_dir = PROJECT / "code" / "continuous_replay_v1.12" / "results_full_cycle"
    if (v112_dir / "events.json.gz").exists():
        v112 = crossval.v112_compact_crossval(v112_dir / "events.json.gz", v112_dir / "full_cycle_energy.csv",
                                              n_traj=nc["window_trajectories"], seed=nc["window_seed"] + 24)
    else:
        v112 = {"dense_status": "MISSING", "engine_status": "MISSING", "reason": "v1.12 package not present"}
    write_json(d / "v112_compact_crossval.json", v112)
    log(f"v1.12 [[4,2,2]]: dense {v112['dense_status']} engine {v112['engine_status']}")
    T = compiler.compile_cycle(member, inst, inj, dur, g, keep_ops=False)["end"] / dur.scale
    facts = mm.member_facts(member)
    w = facts["w"]
    st = nc["stress"]
    gD = st["two_gamma_D_w_T"] / (2 * w * T)
    stress = experiments.run_profile(member, inst, inj, dur, g, {"name": "stress", "gamma_D": gD,
                                                                 "gamma_A": st["gamma_A_over_gamma_D"] * gD},
                                     n_traj=st["trajectories"], seed=st["seed"], cycles=st["cycles"],
                                     tail_fraction=st["tail_fraction"])
    log(f"stress: V_out={[(round(v['V_lo'], 4), round(v['V_hi'], 4)) for v in stress['V_out_per_cycle']]}")
    wk = nc["weak"]
    tbar = stress["Tbar"]
    g_sigma = wk["r_cyc_over_m"] / (3 * constants.S_F * tbar)
    ratio = wk["gamma_A_over_gamma_D"]
    weak = experiments.run_profile(member, inst, inj, dur, g, {"name": "weak", "gamma_D": g_sigma / (1 + ratio),
                                                               "gamma_A": ratio * g_sigma / (1 + ratio),
                                                               "mode": wk["mode"]},
                                   n_traj=wk["trajectories"], seed=wk["seed"], cycles=wk["cycles"],
                                   tail_fraction=wk["tail_fraction"])
    log(f"weak: V_out={[(v['V_lo'], v['V_hi']) for v in weak['V_out_per_cycle']]}")
    io = nc["idle_only"]
    idle = experiments.idle_tail_only(member, inst, inj, gD, st["gamma_A_over_gamma_D"] * gD,
                                      int(T * dur.scale * io["horizon_fraction_of_T"]), io["trajectories"],
                                      io["seed"], scale=dur.scale)
    for name, run in (("stress", stress), ("weak", weak)):
        logs = run.pop("logs")
        write_json(d / f"t34_{name}.json", run)
        write_json(d / f"t34_{name}.logs.json.gz", logs)
    write_json(d / "t34_idle_only.json", idle)
    ok = (all(w_["status"] == "PASS" for w_ in wsum) and all(c["status"] == "PASS" for c in csum)
          and idle["status"] == "PASS" and v112["dense_status"] == "PASS" and v112["engine_status"] == "PASS"
          and all(c["surrogate"]["single_frame_invalid"] == (c["control"].split()[2] in "XY") for c in csum))
    return {"status": "PASS" if ok else "FAIL", "windows": wsum, "controls": csum, "v112_compact": v112,
            "stress": {k: stress[k] for k in ("profile", "n_traj", "T", "Tbar", "r_cyc_S_F_4096",
                                              "two_gamma_D_w_T", "bound_V_in_plus_vwg_plus_r_cyc",
                                              "bound_discriminating", "V_out_per_cycle", "max_sampled_V_hi",
                                              "max_sampled_V_ideal", "all_time_envelope", "samples",
                                              "non_frame_events", "unresolved_trajectories", "unresolved_summary")},
            "weak": {k: weak[k] for k in ("profile", "n_traj", "r_cyc_S_F_4096", "bound_discriminating",
                                          "bound_V_in_plus_vwg_plus_r_cyc", "V_out_per_cycle", "max_sampled_V_hi",
                                          "samples", "unresolved_summary")},
            "idle_only_H_lt_T": idle["status"]}


def step_pilot(out, cfg, log):
    d = out / "m16_pilot"
    member, _ = load_m16("r3")
    inst = ins.installation_for(member.n)
    inj = ij.canonical_injection(member, inst)
    part, _ = pt.build_partition(inst, member.n)
    dur = durations_of(cfg["m16"]["durations_mu_z_a"])
    report, table = pilot.run_pilot(member, inst, inj, dur, cfg["m16"]["g_run"], partition=part)
    (d).mkdir(parents=True, exist_ok=True)
    (d / "macro_table.json.gz").write_bytes(table)
    write_json(d / "pilot.json", report)
    log(f"M16 pilot: {report['status']} events={report['native_events']} "
        f"{report['throughput_events_per_second']:.0f}/s peak={report['peak_working_set_bytes']}")
    return {"status": report["status"], **{k: report[k] for k in (
        "groups_verified", "groups_total", "native_events", "native_stream_sha256", "seconds",
        "throughput_events_per_second", "peak_working_set_bytes", "macro_table_entries", "macro_table_gz_bytes",
        "full_cycle_estimate")}, "per_group": report["per_group"],
            "residency_on_pilot_history": {k: v for k, v in report["residency"].items() if k != "errors"}}


def step_residency_support(out, cfg, log, *, all_checks=False):
    d = out / "residency_support"
    controls = residency.boundary_controls()
    write_json(d / "residency_controls.json", controls)
    member, _ = load_t34()
    inst = ins.installation_for(member.n)
    inj = ij.canonical_injection(member, inst)
    dur = durations_of(cfg["t34"]["durations_mu_z_a"])
    g = cfg["t34"]["g_run"]
    try:
        pt.build_partition(inst, member.n)
        t34_tiles = "defined"
    except SpecError as err:
        t34_tiles = {"skipped": True, **err.as_dict()}
    res, masks, H = experiments.build_policy(member, inst, inj, dur, g, 1, 0)
    rows = support.spot_checks(member, inj, res, masks, dur.ints[1], set(inj.carriers), set(inst.top.values()),
                               set(inst.ports.values()), g, all_checks=all_checks)
    write_json(d / "support_spot_checks.json", rows)
    flags = [r[k] for r in rows for k in ("single_bit_character", "readout_insertion", "constant_one") if k in r]
    member16, _ = load_m16("r3")
    inst16 = ins.installation_for(member16.n)
    inj16 = ij.canonical_injection(member16, inst16)
    part16, _ = pt.build_partition(inst16, member16.n)
    cert = certificate.certify(member16, inst16, part16, inj16)[0]
    horizon_info = {
        "B_star": cert["B_star"], "M": part16.M, "D_star_is_zero": cert["D_star_is_zero"],
        "d_gap_positive": False if cert["D_star_is_zero"] else None,
        "horizon_bound": "trivial: D_* = 0, so d_gap = -M/delta < 0 for every gamma_D, delta",
        "all_time_energy_cap_established": False,
        "cap_reason": "C_* = eta n is below one partial group's ideal disturbance at finite n; outside admission",
        "potential_E_computed": False, "missing": "E(t) of the genuine-record conditional mixed states not computed",
    }
    write_json(d / "horizon_status.json", horizon_info)
    ok = controls["boundary_control"]["status"] == "PASS" and controls["tight_capacity_control"]["status"] == "PASS" \
        and all(flags)
    if all_checks:
        ok = (ok and len(rows) == 8 * member.m
              and all(row["quantum_support"] <= constants.S_F for row in rows))
    log(f"residency controls {controls['boundary_control']['status']}/{controls['tight_capacity_control']['status']}, "
        f"support checks {len(rows)} rows, flags all true: {all(flags)}")
    return {"status": "PASS" if ok else "FAIL", "residency_controls": {k: v["status"] for k, v in controls.items()},
            "t34_tile_accounting": t34_tiles, "support_rows": len(rows),
            "support_flags": {"single_bit_character": [r["single_bit_character"] for r in rows if "single_bit_character" in r],
                              "readout_insertion": [r["readout_insertion"] for r in rows if "readout_insertion" in r],
                              "constant_one": [r["constant_one"] for r in rows if "constant_one" in r]},
            "max_quantum_support": max(r["quantum_support"] for r in rows), "horizon_status": horizon_info}


def _propagation_width(v):
    """Width of the propagation interval of one summary row (single-jump rows: the E1 bracket; R2 is separate)."""
    return (v["E1_hi"] - v["E1_lo"]) if "E1_lo" in v else (v["V_hi"] - v["V_lo"])


def _profile_gammas(prof, T, w, tbar):
    ratio = prof["gamma_A_over_gamma_D"]
    if "two_gamma_D_w_T" in prof:
        g_d = prof["two_gamma_D_w_T"] / (2 * w * T)
    else:
        g_sigma = prof["r_cyc_over_m"] / (3 * constants.S_F * tbar)
        g_d = g_sigma / (1 + ratio)
    return g_d, ratio * g_d


def step_exact_noise(out, cfg, log):
    """Generalized-stabilizer exact mode: windows, jump controls, v1.12 [[4,2,2]] and T34 cycle profiles."""
    if "exact_noise" not in cfg:
        return {"status": "SKIPPED", "reason": "config has no exact_noise section"}
    d = out / "exact_noise"
    ec = cfg["exact_noise"]
    member, _ = load_t34()
    inst = ins.installation_for(member.n)
    inj = ij.canonical_injection(member, inst)
    dur = durations_of(cfg["t34"]["durations_mu_z_a"])
    g = cfg["t34"]["g_run"]
    res = compiler.compile_cycle(member, inst, inj, dur, g)
    t = time.perf_counter()
    windows = crossval.standard_windows(res["ops"], res["layers"], inst, dur, set(inj.carriers),
                                       ec["window_profiles"], n_traj=ec["window_trajectories"],
                                       seed=ec["window_seed"], exact=True)
    write_json(d / "windows_exact.json.gz", windows)
    wsum = [{"window": w["window"], "profile": w["profile"], "status": w["status"], "n_traj": w["n_traj"],
             "escalations": w["escalations"], "max_terms": w["max_terms"],
             "max_interval_width": max((r["engine_hi"] - r["engine_lo"]) for r in w["rows"]) if w["rows"] else 0,
             "worst_excess": w["worst_excess"], "rare_event_allowance": w["rare_event_allowance"],
             "conditional_rows": len(w["conditional"])} for w in windows["windows"]]
    csum = [{"control": c["window"], "status": c["status"], "max_abs_difference": c.get("max_abs_difference"),
             "escalations": c["escalations"], "max_terms": c["max_terms"]} for c in windows["controls"]]
    log(f"exact windows {sum(w['status'] == 'PASS' for w in wsum)}/{len(wsum)} PASS, controls "
        f"{[round(c['max_abs_difference'], 18) for c in csum]} ({time.perf_counter() - t:.1f}s)")
    v112_dir = PROJECT / "code" / "continuous_replay_v1.12" / "results_full_cycle"
    t = time.perf_counter()
    if (v112_dir / "events.json.gz").exists():
        v112 = crossval.v112_compact_crossval(v112_dir / "events.json.gz", v112_dir / "full_cycle_energy.csv",
                                              n_traj=ec["v112_trajectories"], seed=ec["v112_seed"], exact=True)
    else:
        v112 = {"dense_status": "MISSING", "engine_status": "MISSING"}
    v112["seconds"] = time.perf_counter() - t
    write_json(d / "v112_compact_exact.json", v112)
    log(f"v1.12 [[4,2,2]] exact: engine {v112['engine_status']} width {v112.get('engine_max_interval_width')} "
        f"escalations {v112.get('escalations')} ({v112['seconds']:.1f}s)")
    T = compiler.compile_cycle(member, inst, inj, dur, g, keep_ops=False)["end"] / dur.scale
    w = mm.member_facts(member)["w"]
    nus = [m["nu"] for m in res["layers"] if m["layer"] == "reset"]
    from .rules import duration_formula
    tbar = duration_formula(inst, dur, nus)["Tbar_float"]
    profiles = {}
    ok_profiles = True
    for prof in ec["profiles"]:
        g_d, g_a = _profile_gammas(prof, T, w, tbar)
        spec = {"name": prof["name"], "gamma_D": g_d, "gamma_A": g_a, "mode": prof["mode"]}
        runs = {}
        for exact in ((False, True) if prof.get("compare_interval_mode") else (True,)):
            t = time.perf_counter()
            r = experiments.run_profile(member, inst, inj, dur, g, spec, n_traj=prof["trajectories"],
                                        seed=prof["seed"], cycles=prof["cycles"],
                                        tail_fraction=prof["tail_fraction"], exact=exact)
            r["seconds"] = time.perf_counter() - t
            logs = r.pop("logs")
            tag = "exact" if exact else "interval"
            write_json(d / f"t34_{prof['name']}_{tag}.json", r)
            write_json(d / f"t34_{prof['name']}_{tag}.logs.json.gz", logs)
            runs[tag] = r
            log(f"T34 {prof['name']} {tag}: V_out {[(round(v['V_lo'], 6), round(v['V_hi'], 6)) for v in r['V_out_per_cycle']]}"
                f" ({r['seconds']:.1f}s)")
        ex_run = runs["exact"]
        summary = {"profile": spec, "n_traj": prof["trajectories"], "seconds_exact": ex_run["seconds"],
                   "V_out_exact": [{"V_lo": v["V_lo"], "V_hi": v["V_hi"], "propagation_width": _propagation_width(v),
                                    "R2_truncation": v.get("R2", 0.0), "mc_se": v["V_mc_se"]}
                                   for v in ex_run["V_out_per_cycle"]],
                   "max_sampled_V_exact": ex_run["max_sampled_V_hi"], "max_sampled_V_ideal": ex_run["max_sampled_V_ideal"],
                   "escalations": ex_run["escalations"], "deescalations": ex_run["deescalations"],
                   "max_terms": ex_run["max_terms"], "escalated_at_end": ex_run["escalated_at_end"],
                   "all_time_envelope_exact": ex_run["all_time_envelope"],
                   "bound_V_in_plus_vwg_plus_r_cyc": ex_run["bound_V_in_plus_vwg_plus_r_cyc"],
                   "bound_discriminating": ex_run["bound_discriminating"]}
        # exact: no propagation interval anywhere (the single-jump estimator keeps only its R2 truncation term)
        widths = [_propagation_width(ex_run_row) for ex_run_row in ex_run["table"]]
        summary["max_propagation_width_exact"] = max(widths)
        summary["unresolved_trajectories_exact"] = ex_run["unresolved_trajectories"]
        exact_ok = max(widths) == 0 and ex_run["unresolved_trajectories"] == 0
        if "interval" in runs:
            iv = runs["interval"]
            inside, inside_no_slack = [], []
            for a, b in zip(ex_run["V_out_per_cycle"], iv["V_out_per_cycle"]):
                slack = 5 * (a["V_mc_se"] + b["V_mc_se"]) + 12.0 / prof["trajectories"]
                inside.append(a["V_lo"] <= b["V_hi"] + slack and b["V_lo"] - slack <= a["V_hi"])
                inside_no_slack.append(a["V_lo"] <= b["V_hi"] and b["V_lo"] <= a["V_hi"])
            summary.update({"seconds_interval": iv["seconds"],
                            "V_out_interval": [{"lo": v["V_lo"], "hi": v["V_hi"], "mc_se": v["V_mc_se"]}
                                               for v in iv["V_out_per_cycle"]],
                            "max_propagation_width_interval": max(_propagation_width(r) for r in iv["table"]),
                            "exact_inside_interval": inside,
                            "exact_inside_interval_same_jumps_no_slack": inside_no_slack,
                            "interval_trajectory_mass_unresolved":
                                iv["unresolved_summary"]["trajectory_mass_with_unresolved_record"]})
            exact_ok &= all(inside)
        summary["status"] = "PASS" if exact_ok else "FAIL"
        ok_profiles &= exact_ok
        profiles[prof["name"]] = summary
    write_json(d / "profiles_summary.json", profiles)
    ok = (all(w_["status"] == "PASS" for w_ in wsum) and all(c["status"] == "PASS" for c in csum)
          and v112.get("engine_status") == "PASS" and v112.get("dense_status") == "PASS" and ok_profiles)
    return {"status": "PASS" if ok else "FAIL", "windows": wsum, "controls": csum, "v112_compact_exact": v112,
            "profiles": profiles}


STEPS = [("placement", step_placement), ("toy", step_toy), ("continuous", step_continuous),
         ("pilot", step_pilot), ("residency_support", step_residency_support), ("exact_noise", step_exact_noise)]


def run(out, config_path, only=None):
    out = Path(out)
    if out.exists():
        raise SystemExit(f"output directory {out} exists; every run needs a new directory")
    out.mkdir(parents=True)
    log = Log(out / "log.txt")
    cfg = read_json(config_path)
    receipt = {"schema": f"{SCHEMA_PREFIX}-receipt-v1", "command": sys.argv, "config": str(config_path),
               "config_sha256": file_sha256(config_path),
               "started_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "environment": environment(),
               "project_root": str(PROJECT), "steps": {}, "labels": LABELS}
    receipt["code_sha256"] = code_fingerprint()
    receipt["source_binding"] = source_binding()
    receipt["constants"] = constants.report()
    log(f"source binding {receipt['source_binding']['status']}")
    for name, fn in STEPS:
        if only and name not in only:
            continue
        t = time.perf_counter()
        log(f"== step {name}")
        try:
            result = fn(out, cfg, log)
        except SpecError as err:
            result = {"status": "FAIL", "first_failing_rule": err.as_dict(), "traceback": traceback.format_exc()}
            log(f"FAIL {name}: {err}")
        except Exception as err:          # keep completed receipts; record the first failure
            result = {"status": "ERROR", "error": repr(err), "traceback": traceback.format_exc()}
            log(f"ERROR {name}: {err!r}")
        result["seconds"] = time.perf_counter() - t
        receipt["steps"][name] = result
        write_json(out / "receipt.json", receipt)
    receipt["protected_files"] = protected_check()
    receipt["finished_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
    receipt["overall"] = "PASS" if all(s["status"] in ("PASS", "SKIPPED") for s in receipt["steps"].values()) and \
        receipt["source_binding"]["status"] == "PASS" and receipt["protected_files"]["status"] == "PASS" else "FAIL"
    write_json(out / "receipt.json", receipt)
    log(f"overall {receipt['overall']}")
    write_manifest(out)                 # last: the manifest covers the complete log and receipt
    return receipt


def write_manifest(out):
    lines = []
    for path in sorted(p for p in Path(out).rglob("*") if p.is_file() and p.name != "MANIFEST.sha256"):
        lines.append(f"{file_sha256(path)}  {path.relative_to(out).as_posix()}")
    (Path(out) / "MANIFEST.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


# ---------------------------------------------------------------------------- replay / certify
def replay(run_dir, out):
    run_dir, out = Path(run_dir), Path(out)
    if out.exists():
        raise SystemExit(f"output directory {out} exists")
    out.mkdir(parents=True)
    log = Log(out / "log.txt")
    cfg_receipt = read_json(run_dir / "receipt.json")
    cfg_path = Path(cfg_receipt["config"])
    if not cfg_path.exists():
        cfg_path = PKG / "configs" / cfg_path.name
    if not cfg_path.exists():
        cfg_path = PKG / "configs" / "first_round.json"
    cfg = read_json(cfg_path)
    results = {}
    # placement: certificates recomputed from the saved injection files
    if (run_dir / "placement").exists():
        member, _ = load_m16("r3")
        member_r1, _ = load_m16("r1")
        inst = ins.installation_for(member.n)
        part, _ = pt.build_partition(inst, member.n)
        rows = {}
        for path in sorted((run_dir / "placement" / "injections").glob("*.json")):
            mem = member_r1 if path.stem.startswith("r1_") else member
            inj = ij.load(path, mem, inst)
            summary, _ = certificate.certify(mem, inst, part, inj, packing_seeds=cfg["m16"]["packing_seeds"])
            saved = read_json(run_dir / "placement" / "certificates" / f"{path.stem}.json")
            fresh = json.loads(json.dumps(jsonable(summary)))
            keys = ["L_iota", "max_row_multiplicity", "max_closed_conflict_neighbourhood", "deterministic_packing",
                    "random_packings", "B_star", "D_star", "short_restriction_histogram", "M"]
            diffs = {k: [fresh.get(k), saved.get(k)] for k in keys
                     if json.dumps(fresh.get(k), sort_keys=True) != json.dumps(saved.get(k), sort_keys=True)}
            rows[path.stem] = {"injection_sha256": inj.sha256, "diffs": diffs}
            log(f"certify {path.stem}: {'same' if not diffs else diffs}")
        results["placement"] = {"status": "PASS" if all(not r["diffs"] for r in rows.values()) else "FAIL",
                                "injections": rows}
    # toy: validator on the saved event table
    if (run_dir / "toy" / "events_T34_cycle.json.gz").exists():
        member, _ = load_t34()
        inst = ins.installation_for(member.n)
        inj = ij.load(run_dir / "toy" / "injection_T34_canonical.json", member, inst)
        ev = read_json(run_dir / "toy" / "events_T34_cycle.json.gz")
        dur = Durations.of(*(Fraction(ev["durations"][k]) for k in ("mu", "z", "a")))
        rep = native.check_cycle(ops_from_json(ev["ops"]), member, inst, inj, dur, ev["g"])
        saved = read_json(run_dir / "toy" / "validation.json")
        same = json.loads(json.dumps(jsonable(rep))) == saved      # canonical serialization (Fractions as p/q)
        results["toy"] = {"status": "PASS" if rep["status"] == "PASS" and same else "FAIL",
                          "validation_identical": same}
        log(f"toy events replay: {results['toy']}")
    # continuous: frame engine re-run with the saved jump logs and seeds
    for name in ("stress", "weak"):
        path = run_dir / "continuous" / f"t34_{name}.json"
        if not path.exists():
            continue
        saved = read_json(path)
        logs = read_json(run_dir / "continuous" / f"t34_{name}.logs.json.gz")
        member, _ = load_t34()
        inst = ins.installation_for(member.n)
        inj = ij.canonical_injection(member, inst)
        dur = durations_of(cfg["t34"]["durations_mu_z_a"])
        jumps = (np.array(logs["jumps"]["time"]), np.array(logs["jumps"]["traj"], dtype=int),
                 np.array(logs["jumps"]["carrier"], dtype=int), np.array(logs["jumps"]["pauli"], dtype=int))
        prof = saved["profile"]
        fresh = experiments.run_profile(member, inst, inj, dur, cfg["t34"]["g_run"], prof, n_traj=saved["n_traj"],
                                        seed=saved["seed"], cycles=saved["cycles"],
                                        tail_fraction=cfg["noise"][name]["tail_fraction"], jumps=jumps)
        fresh.pop("logs")
        a = json.loads(json.dumps(jsonable(fresh["table"])))
        same = a == saved["table"]
        results[f"continuous_{name}"] = {"status": "PASS" if same else "FAIL", "table_identical": same}
        log(f"continuous {name} replay: table identical {same}")
    # exact_noise: T34 profiles (interval and generalized-stabilizer modes) re-run from the saved jumps and seeds
    exact_dir = run_dir / "exact_noise"
    for path in sorted(exact_dir.glob("t34_*.json")) if exact_dir.exists() else []:
        saved = read_json(path)
        logs = read_json(path.with_name(path.stem + ".logs.json.gz"))
        member, _ = load_t34()
        inst = ins.installation_for(member.n)
        inj = ij.canonical_injection(member, inst)
        dur = durations_of(cfg["t34"]["durations_mu_z_a"])
        jumps = (np.array(logs["jumps"]["time"]), np.array(logs["jumps"]["traj"], dtype=int),
                 np.array(logs["jumps"]["carrier"], dtype=int), np.array(logs["jumps"]["pauli"], dtype=int))
        prof_cfg = next(p for p in cfg["exact_noise"]["profiles"] if p["name"] == saved["profile"]["name"])
        fresh = experiments.run_profile(member, inst, inj, dur, cfg["t34"]["g_run"], saved["profile"],
                                        n_traj=saved["n_traj"], seed=saved["seed"], cycles=saved["cycles"],
                                        tail_fraction=prof_cfg["tail_fraction"], jumps=jumps, exact=saved["exact"])
        fresh_logs = fresh.pop("logs")
        same_table = json.loads(json.dumps(jsonable(fresh["table"]))) == saved["table"]
        same_records = json.loads(json.dumps(jsonable(fresh_logs["records"]))) == logs["records"]
        results[f"exact_noise_{path.stem}"] = {"status": "PASS" if same_table and same_records else "FAIL",
                                               "table_identical": same_table, "records_identical": same_records}
        log(f"exact_noise {path.stem} replay: table identical {same_table}, records identical {same_records}")
    results["overall"] = "PASS" if all(v["status"] == "PASS" for k, v in results.items() if k != "overall") else "FAIL"
    write_json(out / "replay.json", {"source_run": str(run_dir), "environment": environment(), "results": results})
    write_manifest(out)
    return results


def certify_file(injection_path, member_name, out):
    out = Path(out)
    if out.exists():
        raise SystemExit(f"output directory {out} exists")
    out.mkdir(parents=True)
    member, _ = load_member(member_name)
    inst = ins.installation_for(member.n)
    part, prep = pt.build_partition(inst, member.n)
    inj = ij.load(injection_path, member, inst)
    summary, cands = certificate.certify(member, inst, part, inj)
    write_json(out / "certificate.json", {"injection": str(injection_path), "member": member.sha256,
                                          "partition": {k: prep[k] for k in ("a_tile", "shift", "Q_size", "M")},
                                          **summary})
    write_json(out / "candidates.json.gz", {"fields": certificate.CANDIDATE_FIELDS, "rows": cands})
    write_manifest(out)
    return summary


def sweep_placements(member_name, seed, out):
    """Check four reproducible injections with the same placement certificate."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    member, _ = load_member(member_name)
    inst = ins.installation_for(member.n)
    part, _ = pt.build_partition(inst, member.n)
    rng = np.random.default_rng(seed)
    sizes = np.bincount(part.carrier_part)
    clustered = np.lexsort((np.arange(inst.N), part.carrier_part, -sizes[part.carrier_part]))
    injections = {
        "canonical": ij.canonical_injection(member, inst),
        "random_bottom": ij.from_sites(member, inst, rng.choice(len(inst.sites), member.n, replace=False),
                                       {"rule": "uniform bottom slots without replacement", "seed": seed}),
        "random_any": ij.make_injection(member, inst, rng.choice(inst.N, member.n, replace=False),
                                        {"rule": "uniform carriers without replacement", "seed": seed}),
        "clustered": ij.make_injection(member, inst, clustered[:member.n],
                                       {"rule": "fill larger home tiles first, ties by tile then carrier index"}),
    }
    write_json(out / "member.json", {**member.as_json(), "installation": inst.as_json(),
                                     "partition": part.as_json()})
    results = {}
    for name, injection in injections.items():
        ij.save(out / name / "injection.json", injection)
        summary, candidates = certificate.certify(member, inst, part, injection)
        write_json(out / name / "certificate.json", summary)
        write_json(out / name / "candidates.json.gz", {"fields": certificate.CANDIDATE_FIELDS, "rows": candidates})
        results[name] = {key: summary[key] for key in ("L_iota", "M", "B_star", "D_star",
                                                       "parts_occupied", "injection_sha256")}
    report = {"status": "PASS", "scope": "finite frozen member and the four saved injections",
              "member": member_name, "n": member.n, "random_seed": seed, "placements": results}
    write_json(out / "receipt.json", report)
    write_manifest(out)
    return report


def sweep_support(out, config_path):
    """Check all original T34 rows at the same eight diagnostic time pairs."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    report = step_residency_support(out, read_json(config_path), Log(out / "log.txt"), all_checks=True)
    report["scope"] = "all T34 original checks at eight selected time pairs per check"
    report["support_limit"] = constants.S_F
    report["code_sha256"] = code_fingerprint()
    write_json(out / "receipt.json", report)
    write_manifest(out)
    return report
