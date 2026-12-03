"""Command line: run | replay | fullcycle | placements | certify | service | idle-energy | member-energy | native-support | first-vertical | admission-example | support-sweep | protected.

  python -B -m i1v890 run --out runs/<new> [--config configs/first_round.json] [--only placement toy ...]
  python -B -m i1v890 replay --run runs/<existing> --out runs/<new>
  python -B -m i1v890 certify --injection <file.json> [--member M16|M16-r1|M24] --out runs/<new>
  python -B -m i1v890 protected
  python -B -m i1v890 fullcycle --out runs/<new> [--workers N] [--chunk 4] [--groups ...] [--verify runs/<old>]
"""
import argparse
import json
import os
import sys
from pathlib import Path

from . import pipeline, service
from .canon import SpecError, jsonable, read_json


def main(argv=None):
    parser = argparse.ArgumentParser(prog="i1v890")
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--out", required=True)
    r.add_argument("--config", default=str(pipeline.PKG / "configs" / "first_round.json"))
    r.add_argument("--only", nargs="*")
    p = sub.add_parser("replay")
    p.add_argument("--run", required=True)
    p.add_argument("--out", required=True)
    c = sub.add_parser("certify")
    c.add_argument("--injection", required=True)
    members = ("M16", "M16-r1", "M24")
    c.add_argument("--member", default="M16", choices=members)
    q = sub.add_parser("placements", help="certify four saved injections for a frozen member")
    q.add_argument("--member", default="M16", choices=members)
    q.add_argument("--seed", type=int, default=20261202)
    q.add_argument("--out", required=True)
    b = sub.add_parser("support-sweep", help="check every T34 original row at eight selected time pairs")
    b.add_argument("--out", required=True)
    b.add_argument("--config", default=str(pipeline.PKG / "configs" / "first_round.json"))
    e = sub.add_parser("idle-energy", help="bound the physical DATA energy before the first compiled DATA action")
    e.add_argument("--member", default="M24", choices=("M16", "M24"))
    e.add_argument("--gamma-data", nargs="+", required=True, help="one or more positive rational DATA rates")
    e.add_argument("--aux-over-data", default="2", help="positive AUX-to-DATA rate ratio")
    e.add_argument("--config", default=str(pipeline.PKG / "configs" / "first_round.json"))
    v = sub.add_parser("member-energy", help="certify an all-time energy envelope from a verified M16 or M24 cycle")
    v.add_argument("--cycle", required=True, help="directory containing a complete native replay")
    v.add_argument("--gamma-data", nargs="+", required=True, help="one or more nonnegative rational DATA rates")
    v.add_argument("--aux-over-data", default="2", help="positive AUX-to-DATA rate ratio")
    v.add_argument("--out", required=True)
    v.add_argument("--local-support", action="store_true", help="tighten bounds using the member's local adjoint support")
    h = sub.add_parser("native-support", help="check raw-gate adjoints across the X-to-Z group transition")
    h.add_argument("--cycle", required=True, help="directory containing a complete native replay")
    h.add_argument("--out", required=True)
    h.add_argument("--distant", action="store_true", help="use the first X and first Z groups as endpoint windows")
    first = sub.add_parser("first-vertical", help="evaluate exact ideal energy at first-layer primitive samples")
    first.add_argument("--cycle", required=True, help="directory containing a complete native replay")
    first.add_argument("--out", required=True)
    adm = sub.add_parser("admission-example", help="certify a good seed at the paper's sufficient size")
    adm.add_argument("--out", required=True)
    adm.add_argument("--verify", help="verify a saved seed.json.gz instead of searching")
    s = sub.add_parser("service", help="evaluate the paper's conditional energy and horizon bounds")
    s.add_argument("--l0", required=True, type=int)
    for name in ("mu", "z", "act", "gamma-data", "gamma-aux"):
        s.add_argument("--" + name, required=True, help="positive rational number")
    s.add_argument("--initial", choices=("encoded", "arbitrary"), default="encoded")
    s.add_argument("--certificate", help="optional placement certificate JSON for this member size")
    c.add_argument("--out", required=True)
    sub.add_parser("protected")
    f = sub.add_parser("fullcycle")
    f.add_argument("--out", required=True)
    f.add_argument("--member", default="M16", choices=("M16", "M24"))
    f.add_argument("--config", default=str(pipeline.PKG / "configs" / "first_round.json"))
    f.add_argument("--workers", type=int, help="initial worker count (M24 defaults to 2)")
    f.add_argument("--chunk", type=int, default=4)
    f.add_argument("--resume", action="store_true", help="reuse completed chunks from an interrupted run")
    f.add_argument("--groups", nargs="*", type=int)
    f.add_argument("--verify", help="earlier full-cycle run directory: compare per-group fingerprints")
    args = parser.parse_args(argv)
    if args.cmd == "fullcycle":
        from . import fullcycle
        from .checkpoint import run_lock
        cfg = read_json(args.config)
        out = Path(args.out)
        if args.resume:
            if not out.is_dir() or (out / "receipt.json").exists():
                f.error("--resume requires an interrupted run with no final receipt")
        else:
            out.mkdir(parents=True, exist_ok=False)
        seed_file = cfg["m16"]["seed_file"] if args.member == "M16" else "inputs/m24_seed.json"
        spec = {"name": args.member, "seed_file": str(pipeline.PKG / seed_file), "labeling": "r3",
                "durations": cfg["m16"]["durations_mu_z_a"], "g": cfg["m16"]["g_run"]}
        workers = args.workers
        if workers is None:
            workers = 2 if args.member == "M24" else max(1, (os.cpu_count() or 2) // 2)
        resume = args.resume
        with run_lock(out):
            log = pipeline.Log(out / "log.txt", append=resume)
            while True:
                try:
                    report = fullcycle.run_full(out, spec, workers, args.chunk, log, verify=args.verify,
                                                only_groups=args.groups, resume=resume)
                    break
                except MemoryError:
                    if workers <= 1 or not (out / "chunks" / "plan.json").is_file():
                        raise
                    workers = max(1, workers // 2)
                    resume = True
                    log(f"Memory allocation failed; resuming from validated checkpoints with {workers} worker(s)")
        return 0 if report["status"] == "PASS" else 1
    if args.cmd == "run":
        receipt = pipeline.run(args.out, args.config, args.only)
        return 0 if receipt["overall"] == "PASS" else 1
    if args.cmd == "replay":
        res = pipeline.replay(args.run, args.out)
        return 0 if res["overall"] == "PASS" else 1
    if args.cmd == "certify":
        summary = pipeline.certify_file(args.injection, args.member, args.out)
        print(json.dumps({k: summary[k] for k in ("L_iota", "M", "B_star", "D_star", "max_row_multiplicity",
                                                   "max_closed_conflict_neighbourhood")}, default=str, indent=1))
        return 0
    if args.cmd == "placements":
        if args.seed < 0:
            q.error("--seed must be nonnegative")
        report = pipeline.sweep_placements(args.member, args.seed, args.out)
        print(json.dumps(jsonable(report), indent=1))
        return 0
    if args.cmd == "support-sweep":
        report = pipeline.sweep_support(args.out, args.config)
        print(json.dumps({key: report[key] for key in ("status", "scope", "support_rows",
                                                  "max_quantum_support", "support_limit")}, indent=1))
        return 0 if report["status"] == "PASS" else 1
    if args.cmd == "idle-energy":
        from . import idle_energy
        try:
            member, _ = pipeline.load_member(args.member)
            cfg = read_json(args.config)["m16"]
            durations = pipeline.durations_of(cfg["durations_mu_z_a"])
            report = idle_energy.assess(member, durations, cfg["g_run"], args.gamma_data,
                                        aux_over_data=args.aux_over_data)
        except (ValueError, ZeroDivisionError, OSError, SpecError) as err:
            e.error(str(err))
        print(json.dumps(jsonable(report), indent=1))
        return 0
    if args.cmd == "member-energy":
        from . import member_energy
        try:
            report = member_energy.assess(Path(args.cycle), args.gamma_data, args.aux_over_data, Path(args.out),
                                          local_support=args.local_support)
        except (ValueError, KeyError, ZeroDivisionError, OSError, SpecError) as err:
            v.error(str(err))
        print(json.dumps(jsonable(report), indent=1))
        return 0
    if args.cmd == "native-support":
        from . import native_support
        try:
            report = native_support.run(args.cycle, args.out, distant=args.distant)
        except (ValueError, KeyError, ZeroDivisionError, OSError, SpecError) as err:
            h.error(str(err))
        print(json.dumps(jsonable({key: report[key] for key in ("status", "member", "samples_by_probe",
                                                               "maximum_observed_quantum_support", "complete_groups_compressed")}), indent=1))
        return 0
    if args.cmd == "first-vertical":
        from . import first_vertical
        try:
            report = first_vertical.run(args.cycle, args.out)
        except (ValueError, KeyError, ZeroDivisionError, OSError, SpecError) as err:
            first.error(str(err))
        print(json.dumps({key: report[key] for key in ("status", "member", "affected_data", "affected_original_checks")}, indent=1))
        return 0
    if args.cmd == "admission-example":
        from . import admission
        try:
            report = admission.run(args.out, args.verify)
        except (ValueError, KeyError, ZeroDivisionError, OSError, SpecError) as err:
            adm.error(str(err))
        print(json.dumps({key: report[key] for key in ("status", "good_seed", "symbolic_cycle")}, indent=1))
        return 0
    if args.cmd == "service":
        try:
            cert = read_json(args.certificate) if args.certificate else None
            if cert is not None and not isinstance(cert, dict):
                s.error("--certificate must contain a JSON object")
            report = service.assess(args.l0, args.mu, args.z, args.act, args.gamma_data, args.gamma_aux,
                                    initial=args.initial, certificate=cert)
        except (ValueError, ZeroDivisionError, OSError, SpecError) as err:
            s.error(str(err))
        print(json.dumps(jsonable(report), indent=1))
        return 0
    if args.cmd == "protected":
        res = pipeline.protected_check()
        print(json.dumps(res, indent=1))
        return 0 if res["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
