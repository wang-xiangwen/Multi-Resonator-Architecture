"""Three-raw (x, z, f) checker for contract qec_t4_one_real_flag_ref_v1.

Built on the unmodified P1 R1-replay primitives, loaded read-only from the
start package and pinned by SHA-256:
  native.py   native guards, footprints, completion-first rule, DAG, endpoint;
  quantum.py  exact dense simulation (amplitudes in Z[i]/sqrt2^e), per-refinement
              data Kraus operators, exact Choi comparison;
  faults.py   FM1 enumeration (all records, every readout's raw flip) and the
              minimal-support Pauli identification.
New here (the P1 acceptance code is two-raw only):
  * binding of exactly three actual raws to the public labels (x, z, f);
  * the eight-branch instrument  I_{xz,0}(rho) = Pi_xz rho Pi_xz,  I_{xz,1} = 0,
    tested branch by branch (proportionality, weights, explicit Choi) plus
    trace preservation of the whole flagged map;
  * FM1 classification with ideal record r0 = (0,0,0) on code inputs, reporting
    the flipped raws, the earliest actual detecting raw and its writer/date, the
    residual syndrome on r0 and the accepted logical.
"""
import hashlib
import os
import sys
from fractions import Fraction as Fr
from itertools import product

import numpy as np

LABELS = ("x", "z", "f")
P1_SRC_PINS = {
    "native.py": "d977b0d00cccd57e1038049034d435c55474aaddf8a8739b73c1143c2e2c5a1d",
    "quantum.py": "867e6be0177c24196a91d508748e3c2d13062a3f787b94a23e1bf7523f44e866",
    "faults.py": "06d7d97b486792514f1dc2c96f46f3c428ccd27d5ba9b6cdc06c6416f98413a6",
    "calendars.py": "a31b81b2a93398b701ef1fe6aa916c9e3f910bd4a41605257da2e9e1c021dbd3",
    "exemplars.py": "315497337ecc6912a42aa70063d9ac2d0c243177ae0fe78dac86a26473d99d62",
}
_MODS = {}


def sha256_file(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def load_p1(src_dir):
    """Pin-check and import the P1 primitives from the start package."""
    if _MODS:
        return _MODS
    src_dir = os.path.abspath(src_dir)
    for name, pin in P1_SRC_PINS.items():
        got = sha256_file(os.path.join(src_dir, name))
        if got != pin:
            raise RuntimeError("P1 source pin mismatch for %s: %s" % (name, got))
    sys.path.insert(0, src_dir)
    import native, quantum, faults, calendars  # noqa: E401  (pinned P1 code)
    _MODS.update(native=native, quantum=quantum, faults=faults, calendars=calendars,
                 src_dir=src_dir)
    return _MODS


def M():
    return _MODS


# ----------------------------------------------------------------- native layer
def validate3(cal):
    """P1 native guards + three-raw binding guards.  Raises on any violation."""
    native = M()["native"]
    rep = native.validate(cal)
    raws = [u["id"] for u in cal["raws"]]
    b = cal["binding"]
    if len(raws) != 3 or len(set(raws)) != 3:
        raise native.NativeError("exactly three declared raws required")
    if set(b) != set(LABELS):
        raise native.NativeError("binding must cover exactly the labels x, z, f")
    if sorted(b[k]["raw"] for k in LABELS) != sorted(raws):
        raise native.NativeError("binding is not a bijection raws -> (x,z,f)")
    if any(b[k]["xor"] not in (0, 1) for k in LABELS):
        raise native.NativeError("binding xor must be a bit")
    if len(cal["modes"]) != 1:
        raise native.NativeError("contract has exactly one installed resonator")
    reads = [r for r in cal["records"] if r["kind"] == "ACT" and r["decoration"] in ("MX", "MZ")]
    if len(reads) != 3:
        raise native.NativeError("exactly three readouts required")
    helpers = [c["id"] for c in cal["carriers"] if c["role"] == "helper"]
    used = set()
    for r in cal["records"]:
        for c in (r.get("carrier"), r.get("held"), r.get("local")):
            if c in helpers:
                used.add(c)
    writer = {r["raw_write"]: r for r in reads}
    rep["h_used"] = len(used)
    rep["helpers_used"] = sorted(used)
    rep["r"] = len(reads)
    rep["raw_writers"] = {k: {"raw": b[k]["raw"], "xor": b[k]["xor"],
                              "record": writer[b[k]["raw"]]["id"],
                              "carrier": writer[b[k]["raw"]]["carrier"],
                              "basis": writer[b[k]["raw"]]["decoration"],
                              "interval": [writer[b[k]["raw"]]["start"], writer[b[k]["raw"]]["end"]]}
                          for k in LABELS}
    return rep


# ----------------------------------------------------------------- simulation
def label3(cal, raws):
    b = cal["binding"]
    return tuple(raws[b[k]["raw"]] ^ b[k]["xor"] for k in LABELS)


def simulate3(cal, fault=None):
    refs = M()["quantum"].simulate(cal, fault)
    for r in refs:
        r["label3"] = label3(cal, r["raws"])
    return refs


def instrument8(cal, refs, full_choi=True):
    """Eight-branch exactness on arbitrary data--reference inputs."""
    q = M()["quantum"]
    n = cal["n"]
    dim = 2 ** n
    es = {r["e"] for r in refs}
    assert len(es) == 1
    e = es.pop()
    out = {"refinements": len(refs),
           "zero_refinements": sum(1 for r in refs if q.is_zero(r["re"], r["im"])),
           "labels": {}}
    tp_re = np.zeros((dim, dim), dtype=np.int64)
    tp_im = np.zeros((dim, dim), dtype=np.int64)
    allok = True
    for lab in product((0, 1), repeat=3):
        rows = [r for r in refs if r["label3"] == lab]
        for r in rows:
            tp_re += r["re"].T @ r["re"] + r["im"].T @ r["im"]
            tp_im += r["re"].T @ r["im"] - r["im"].T @ r["re"]
        nonzero = [r for r in rows if not q.is_zero(r["re"], r["im"])]
        ent = {"refinements": len(rows), "nonzero": len(nonzero)}
        # probability of the public label on the maximally entangled data--reference input:
        # sum_k ||K_k||_F^2 / 2^n  (amplitudes carry 1/sqrt2^e); target Tr(Pi_xz)/2^n or 0
        fro = sum(int((r["re"].astype(object) ** 2).sum() + (r["im"].astype(object) ** 2).sum()) for r in rows)
        ent["probability_on_max_entangled_input"] = str(Fr(fro, (2 ** e) * dim))
        ent["target_probability"] = str(Fr(dim // 4, dim) if lab[2] == 0 else Fr(0))
        if lab[2] == 0:
            T = q.target_pi4(n, lab[0], lab[1])
            prop_all, weight = True, Fr(0)
            for r in rows:
                ok, (cr, ci, tpq) = q.proportional(r["re"], r["im"], T)
                prop_all &= ok
                weight += Fr((cr * cr + ci * ci) * 16, tpq * tpq * (2 ** e))
            ent["target"] = "Pi_%d%d" % (lab[0], lab[1])
            ent["all_refinements_proportional_to_target"] = bool(prop_all)
            ent["sum_abs_c_squared"] = str(weight)
            if full_choi:
                ent["full_choi_equal"] = bool(q.full_choi_equal(rows, T, e))
            ok = prop_all and weight == 1 and ent.get("full_choi_equal", True) \
                and ent["probability_on_max_entangled_input"] == ent["target_probability"]
        else:
            ent["target"] = "0"
            ok = len(nonzero) == 0
            if full_choi:
                ent["full_choi_equal"] = bool(ok)
        ent["pass"] = bool(ok)
        allok &= bool(ok)
        out["labels"]["%d%d%d" % lab] = ent
    tp_ok = np.array_equal(tp_re, (2 ** e) * np.eye(dim, dtype=np.int64)) and not tp_im.any()
    out["trace_preserving"] = bool(tp_ok)
    out["sqrt2_exponent"] = e
    out["pass"] = bool(allok and tp_ok)
    return out


def find_binding3(cal, f_raw=None, full_choi=False):
    """Search the 3! * 8 fixed bindings (optionally with f pinned to f_raw); first exact or None."""
    raws = [u["id"] for u in cal["raws"]]
    base = dict(cal["binding"]) if "binding" in cal else None
    for perm in __import__("itertools").permutations(raws):
        if f_raw is not None and perm[2] != f_raw:
            continue
        for xs in product((0, 1), repeat=3):
            cal["binding"] = {k: {"raw": perm[i], "xor": xs[i]} for i, k in enumerate(LABELS)}
            refs = simulate3(cal)
            if instrument8(cal, refs, full_choi=full_choi)["pass"]:
                return dict(cal["binding"])
    if base is not None:
        cal["binding"] = base
    return None


# ----------------------------------------------------------------- FM1
def enumerate_fm1(cal):
    return M()["faults"].enumerate_fm1(cal)


def fault_tuple(f):
    if f["type"] == "RAWFLIP":
        return ("RAWFLIP", f["record"])
    return ("PAULI", f["record"], f["paulis"])


def classify3(cal, f, P4=None, expect_logical=None, writers=None):
    q, flt = M()["quantum"], M()["faults"]
    n = cal["n"]
    if P4 is None:
        P4 = q.target_pi4(n, 0, 0)
    refs = simulate3(cal, fault_tuple(f))
    r0 = (0, 0, 0)
    code_labels, syn = set(), set()
    r0_nonzero = r0_accept_nonzero = logical = False
    pf = Fr(0)
    wit = None
    for r in refs:
        Ar, Ai = r["re"] @ P4, r["im"] @ P4
        if not (Ar.any() or Ai.any()):
            continue
        lab = r["label3"]
        code_labels.add(lab)
        for sx, sz in product((0, 1), repeat=2):
            S4 = q.target_pi4(n, sx, sz)
            if (S4 @ Ar).any() or (S4 @ Ai).any():
                syn.add((lab, (sx, sz)))
        if lab != r0:
            continue
        r0_nonzero = True
        Br, Bi = P4 @ Ar, P4 @ Ai
        if not (Br.any() or Bi.any()):
            continue
        r0_accept_nonzero = True
        ok, (cr, ci, tpq) = q.proportional(Br, Bi, P4)
        if ok:
            pf += Fr(cr * cr + ci * ci, 16 * tpq * tpq * (2 ** r["e"]))
        else:
            logical = True
            if wit is None:
                wit = (Br, Bi)
    if logical:
        cls = "LOGICAL"
    elif not r0_nonzero:
        cls = "RAW"
    elif not r0_accept_nonzero:
        cls = "RESIDUAL"
    else:
        cls = "HARMLESS"
    labs = sorted(code_labels)
    flipped = sorted({k for lab in labs if lab != r0 for i, k in enumerate(LABELS) if lab[i]})
    out = {"class": cls,
           "code_input_labels": ["%d%d%d" % l for l in labs],
           "label_residual_syndrome": sorted("%d%d%d/%d%d" % (l + s) for l, s in syn),
           "mixed_records": len(labs) > 1,
           "flipped_raws": flipped,
           "accepted_weight_p_f": str(pf) if cls == "HARMLESS" else ("0" if cls != "LOGICAL" else None)}
    if cls == "RAW" and writers is not None:
        # earliest actual detection: earliest written raw that differs from r0 in EVERY code branch
        always = [k for i, k in enumerate(LABELS) if all(lab[i] == 1 for lab in labs)]
        cand = always if always else flipped
        if cand:
            k0 = min(cand, key=lambda k: (Fr(writers[k]["interval"][1]), k))
            out["earliest_detection"] = {"label": k0, "record": writers[k0]["record"],
                                         "carrier": writers[k0]["carrier"],
                                         "raw_available_at": writers[k0]["interval"][1]}
    if cls == "RESIDUAL":
        out["residual_syndrome_on_r0"] = sorted("%d%d" % s for l, s in syn if l == r0)
    if logical:
        s, mx, mz = flt.identify_pauli(n, wit[0], wit[1], P4)
        out["accepted_logical"] = s
        if s is not None:
            E = q.pauli_matrix(n, mx, mz)
            out["logical_commutes_with_checks"] = bool(sum(mz) % 2 == 0 and sum(mx) % 2 == 0)
            out["logical_nontrivial_on_code"] = bool(
                not q.proportional(E @ P4, np.zeros_like(P4), P4)[0])
    if expect_logical is not None:
        mx = [1 if ch in "XY" else 0 for ch in expect_logical]
        mz = [1 if ch in "ZY" else 0 for ch in expect_logical]
        E4 = q.pauli_matrix(n, mx, mz) @ P4
        allm, anym = True, False
        for r in refs:
            if r["label3"] != r0:
                continue
            Br, Bi = P4 @ (r["re"] @ P4), P4 @ (r["im"] @ P4)
            if not (Br.any() or Bi.any()):
                continue
            anym = True
            allm &= q.proportional(Br, Bi, E4)[0]
        out["accepted_map_equals_expected_logical"] = bool(allm and anym)
    return out


def record_attribution(cal):
    """Per record: dates, carriers, episode membership (A/B by owner span) and role."""
    recs = cal["records"]
    ins = sorted([r for r in recs if r["kind"] == "IN"], key=lambda r: Fr(r["start"]))
    spans = []
    for k, rin in enumerate(ins):
        ret = min([r for r in recs if r["kind"] == "RETURN" and r["carrier"] == rin["carrier"]
                   and Fr(r["start"]) >= Fr(rin["end"])], key=lambda r: Fr(r["start"]))
        spans.append(("AB"[k] if k < 2 else "E%d" % k, rin["carrier"], Fr(rin["start"]), Fr(ret["end"])))
    att = {}
    for r in recs:
        car = [r["held"], r["local"]] if r["kind"] == "QRCZ" else [r["carrier"]]
        ep = ""
        for name, own, s, e in spans:
            if s <= Fr(r["start"]) and Fr(r["end"]) <= e and (r["kind"] != "QRCZ" or r["held"] == own) \
                    and (r["kind"] == "QRCZ" or r.get("carrier") == own):
                ep = name
        att[r["id"]] = {"start": r["start"], "end": r["end"], "carriers": car, "episode": ep}
    return att


def fm1_table(cal, writers, P4=None, progress=None):
    q = M()["quantum"]
    if P4 is None:
        P4 = q.target_pi4(cal["n"], 0, 0)
    att = record_attribution(cal)
    rows = []
    for i, f in enumerate(enumerate_fm1(cal)):
        c = classify3(cal, f, P4, writers=writers)
        a = att[f["record"]]
        rows.append({
            "record": f["record"], "kind": f["kind"], "type": f["type"],
            "record_start": a["start"], "record_end": a["end"],
            "carriers": "|".join(a["carriers"]), "episode": a["episode"],
            "pauli": ";".join("%s=%s" % kv for kv in sorted(f["paulis"].items())),
            "class": c["class"],
            "code_input_records": "|".join(c["code_input_labels"]),
            "flipped_raws": "|".join(c["flipped_raws"]),
            "earliest_detection_label": c.get("earliest_detection", {}).get("label", ""),
            "earliest_detection_record": c.get("earliest_detection", {}).get("record", ""),
            "earliest_detection_date": c.get("earliest_detection", {}).get("raw_available_at", ""),
            "residual_syndrome_on_r0": "|".join(c.get("residual_syndrome_on_r0", [])),
            "label/residual_syndrome": "|".join(c["label_residual_syndrome"]),
            "mixed_records": c["mixed_records"],
            "p_f": c["accepted_weight_p_f"],
            "accepted_logical": c.get("accepted_logical", ""),
            "logical_commutes_with_checks": c.get("logical_commutes_with_checks", ""),
            "logical_nontrivial_on_code": c.get("logical_nontrivial_on_code", ""),
        })
        if progress:
            progress(i)
    return rows


def summarize_fm1(rows):
    cnt = {k: 0 for k in ("RAW", "RESIDUAL", "HARMLESS", "LOGICAL")}
    for r in rows:
        cnt[r["class"]] += 1
    by_src = {}
    for r in rows:
        if r["class"] == "RAW":
            by_src[r["earliest_detection_label"]] = by_src.get(r["earliest_detection_label"], 0) + 1
    flag_only = sum(1 for r in rows if r["class"] == "RAW" and r["flipped_raws"] == "f")
    return {"total": len(rows), "counts": cnt, "raw_class_by_earliest_detecting_label": by_src,
            "detected_only_by_flag": flag_only,
            "mixed_record_rows": sum(1 for r in rows if r["mixed_records"]),
            "harmless_p_f_values": sorted({r["p_f"] for r in rows if r["class"] == "HARMLESS"}),
            "logical_rows": [r for r in rows if r["class"] == "LOGICAL"],
            "sfed": cnt["LOGICAL"] == 0}
