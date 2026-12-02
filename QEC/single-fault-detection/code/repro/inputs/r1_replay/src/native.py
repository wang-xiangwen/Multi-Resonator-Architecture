"""Native-contract validator for literal calendars (R1 independent replay).

Implements, from the written contract (selected_native_contracts.tex,
Table "Complete four-kind native contract", paragraph "Simultaneous
events", and selected_native_foundations.tex Definition qec:control):

  * typed footprints  CARRIER / HOST / MODE / OCCURRENCE / RAW,
  * per-kind start guards evaluated on the committed state after all
    completions at the same date (completion-first rule),
  * pairwise footprint disjointness of tied starts and of starts versus
    continuing active records, half-open protection [s, e),
  * completion effects (location, entry memory, zero host certificate,
    ready-empty mode set, occurrence and raw bookkeeping),
  * occurrence binding, predecessor completion, unique raw writers,
  * the complete endpoint.

All dates are exact rationals (fractions.Fraction).  Nothing here is
imported from the historical R14 checker.
"""
from fractions import Fraction as Fr

UNITARY_DECOS = ("H", "S", "X", "Z", "Y+", "Y-")
REPLACEMENT_DECOS = ("PREP_X", "PREP_Z", "RESET_Z")
READ_DECOS = ("MX", "MZ")
PALETTE = UNITARY_DECOS + REPLACEMENT_DECOS + READ_DECOS


class NativeError(Exception):
    pass


def frac(x):
    return x if isinstance(x, Fr) else Fr(str(x))


def profile_duration(rec, prof):
    k = rec["kind"]
    if k == "ACT":
        d = rec["decoration"]
        if d in UNITARY_DECOS:
            return prof["a_u"]
        if d == "PREP_X":
            return prof["p_x"]
        if d in ("PREP_Z", "RESET_Z"):
            return prof["zero_replacement"]
        if d in READ_DECOS:
            return prof["a_r"]
        raise NativeError("decoration outside palette: %r" % d)
    if k == "QRCZ":
        return prof["b"]
    if k == "IN":
        return prof["iota"]
    if k == "RETURN":
        return prof["rho"]
    raise NativeError("unknown kind %r" % k)


def footprint(rec, anchor):
    k = rec["kind"]
    if k == "ACT":
        c = rec["carrier"]
        fp = {("CARRIER", c), ("HOST", anchor[c]), ("OCCURRENCE", rec["occurrence"])}
        if rec.get("raw_write"):
            fp.add(("RAW", rec["raw_write"]))
        return fp
    if k in ("IN", "RETURN"):
        c = rec["carrier"]
        return {("CARRIER", c), ("HOST", anchor[c]), ("MODE", rec["mode"])}
    if k == "QRCZ":
        c, d = rec["held"], rec["local"]
        return {("CARRIER", c), ("CARRIER", d), ("MODE", rec["mode"]),
                ("HOST", anchor[c]), ("HOST", anchor[d]),
                ("OCCURRENCE", rec["occurrence"])}
    raise NativeError("unknown kind %r" % k)


def record_carriers(rec):
    k = rec["kind"]
    if k == "QRCZ":
        return (rec["held"], rec["local"])
    return (rec["carrier"],)


def validate(cal):
    """Validate a literal calendar; return a report dict (raises NativeError)."""
    prof = {k: frac(v) for k, v in cal["durations"].items()}
    carriers = [c["id"] for c in cal["carriers"]]
    role = {c["id"]: c["role"] for c in cal["carriers"]}
    anchor = {c["id"]: c["anchor"] for c in cal["carriers"]}
    if len(set(anchor.values())) != len(anchor):
        raise NativeError("anchors are not private/distinct")
    modes = [m["id"] for m in cal["modes"]]
    for m in cal["modes"]:
        if int(m["capacity"]) != 1:
            raise NativeError("mode capacity must be one")
    incidence = {(c, r) for c, r in cal["incidence"]}
    raws = [u["id"] for u in cal["raws"]]
    recs = cal["records"]
    ids = [r["id"] for r in recs]
    if len(set(ids)) != len(ids):
        raise NativeError("duplicate record ids")

    # ---- static checks: durations, palette, roles, occurrence bijection
    occ_of = {}
    writers = {}
    for r in recs:
        r["_s"] = frac(r["start"])
        r["_e"] = frac(r["end"])
        if r["_s"] < 0:
            raise NativeError("negative start %s" % r["id"])
        dur = profile_duration(r, prof)
        if dur <= 0:
            raise NativeError("nonpositive duration")
        if r["_e"] - r["_s"] != dur:
            raise NativeError("record %s has duration %s, profile requires %s"
                              % (r["id"], r["_e"] - r["_s"], dur))
        if r["kind"] == "ACT":
            d = r["decoration"]
            if d not in PALETTE:
                raise NativeError("decoration outside palette")
            if d not in UNITARY_DECOS and role[r["carrier"]] != "helper":
                raise NativeError("nonunitary ACT on a data carrier: %s" % r["id"])
            if d in READ_DECOS:
                u = r.get("raw_write")
                if u not in raws:
                    raise NativeError("read %s writes undeclared raw" % r["id"])
                if u in writers:
                    raise NativeError("raw %s has two writers" % u)
                writers[u] = r["id"]
            elif r.get("raw_write"):
                raise NativeError("non-read ACT writes a raw")
        if r["kind"] in ("ACT", "QRCZ"):
            g = r["occurrence"]
            if g in occ_of:
                raise NativeError("occurrence bound twice: %s" % g)
            occ_of[g] = r["id"]
        else:
            if r.get("occurrence") or r.get("raw_write"):
                raise NativeError("MOVE record carries occurrence/raw")
    if set(writers) != set(raws):
        raise NativeError("some declared raw has no writer")
    preds = {r["occurrence"]: list(r.get("predecessors", [])) for r in recs
             if r["kind"] in ("ACT", "QRCZ")}
    for g, ps in preds.items():
        for p in ps:
            if p not in preds:
                raise NativeError("unknown predecessor %s" % p)

    # DAG acyclicity and per-carrier total order by reachability
    reach = {g: set() for g in preds}

    def dfs(g, stack):
        if g in stack:
            raise NativeError("cyclic DAG")
        stack.add(g)
        for p in preds[g]:
            dfs(p, stack)
            reach[g].add(p)
            reach[g] |= reach[p]
        stack.discard(g)
    for g in preds:
        dfs(g, set())
    rec_by_occ = {r["occurrence"]: r for r in recs if r["kind"] in ("ACT", "QRCZ")}
    per_carrier = {c: [] for c in carriers}
    for g, r in rec_by_occ.items():
        for c in record_carriers(r):
            per_carrier[c].append(g)
    for c, gs in per_carrier.items():
        for i in range(len(gs)):
            for j in range(i + 1, len(gs)):
                a, b = gs[i], gs[j]
                if a not in reach[b] and b not in reach[a]:
                    raise NativeError("occurrences %s,%s on carrier %s are DAG-incomparable"
                                      % (a, b, c))

    # ---- dynamic event simulation
    fps = {r["id"]: footprint(r, anchor) for r in recs}
    loc = {c: ("ANCHOR", anchor[c]) for c in carriers}
    entry = {c: None for c in carriers}
    zhost = set()
    vmode = set(modes)
    done = set()
    rawavail = set()
    active = {}           # id -> record
    dates = sorted({r["_s"] for r in recs} | {r["_e"] for r in recs})
    trace = []
    mode_log = []

    def owner(rm):
        for c in carriers:
            if loc[c] == ("MODE", rm):
                return c
        return None

    def anchor_occupied(a):
        return any(loc[c] == ("ANCHOR", a) for c in carriers)

    def reserved_by(a):
        for c in carriers:
            if entry[c] == a and loc[c][0] == "MODE":
                return c
        return None

    for t in dates:
        comps = sorted([r for r in recs if r["_e"] == t], key=lambda r: r["id"])
        # completions: must be active, footprint-compatible
        for i in range(len(comps)):
            for j in range(i + 1, len(comps)):
                if fps[comps[i]["id"]] & fps[comps[j]["id"]]:
                    raise NativeError("tied completions share footprint")
        for r in comps:
            if r["id"] not in active:
                raise NativeError("completion of inactive record %s" % r["id"])
            k = r["kind"]
            if k == "ACT":
                done.add(r["occurrence"])
                if r.get("raw_write"):
                    rawavail.add(r["raw_write"])
            elif k == "QRCZ":
                done.add(r["occurrence"])
            elif k == "IN":
                c, rm = r["carrier"], r["mode"]
                loc[c] = ("MODE", rm)
                entry[c] = anchor[c]
                zhost.add(anchor[c])
                vmode.discard(rm)
                mode_log.append((str(t), "OWNED_BY", c, rm))
            elif k == "RETURN":
                c, rm = r["carrier"], r["mode"]
                loc[c] = ("ANCHOR", anchor[c])
                entry[c] = None
                zhost.discard(anchor[c])
                vmode.add(rm)
                mode_log.append((str(t), "READY_EMPTY", c, rm))
            del active[r["id"]]
        starts = sorted([r for r in recs if r["_s"] == t], key=lambda r: r["id"])
        for i in range(len(starts)):
            for j in range(i + 1, len(starts)):
                if fps[starts[i]["id"]] & fps[starts[j]["id"]]:
                    raise NativeError("tied starts %s,%s share footprint"
                                      % (starts[i]["id"], starts[j]["id"]))
        for r in starts:
            for a in active.values():
                if fps[r["id"]] & fps[a["id"]]:
                    raise NativeError("start %s overlaps continuing %s on %s"
                                      % (r["id"], a["id"], sorted(fps[r["id"]] & fps[a["id"]])))
            k = r["kind"]
            if k in ("ACT", "QRCZ"):
                g = r["occurrence"]
                if g in done:
                    raise NativeError("occurrence already completed")
                for p in preds[g]:
                    if p not in done:
                        raise NativeError("start %s before predecessor %s completed"
                                          % (r["id"], p))
            if k == "ACT":
                c = r["carrier"]
                if loc[c] != ("ANCHOR", anchor[c]) or entry[c] is not None:
                    raise NativeError("ACT %s on non-local carrier" % r["id"])
                u = r.get("raw_write")
                if u and u in rawavail:
                    raise NativeError("raw slot already written")
            elif k == "IN":
                c, rm = r["carrier"], r["mode"]
                if loc[c] != ("ANCHOR", anchor[c]) or entry[c] is not None:
                    raise NativeError("IN %s: carrier not local" % r["id"])
                if reserved_by(anchor[c]) is not None:
                    raise NativeError("IN %s: anchor reserved" % r["id"])
                if (c, rm) not in incidence:
                    raise NativeError("IN %s: not incident" % r["id"])
                if owner(rm) is not None or rm not in vmode:
                    raise NativeError("IN %s: mode not ready-empty" % r["id"])
            elif k == "RETURN":
                c, rm = r["carrier"], r["mode"]
                if loc[c] != ("MODE", rm) or entry[c] != anchor[c]:
                    raise NativeError("RETURN %s: carrier not resident" % r["id"])
                if owner(rm) != c:
                    raise NativeError("RETURN %s: mode not owned" % r["id"])
                if anchor_occupied(anchor[c]) or anchor[c] not in zhost \
                        or reserved_by(anchor[c]) != c:
                    raise NativeError("RETURN %s: anchor not unowned/zero/reserved" % r["id"])
            elif k == "QRCZ":
                c, d, rm = r["held"], r["local"], r["mode"]
                if c == d:
                    raise NativeError("QRCZ with equal operands")
                if loc[c] != ("MODE", rm) or owner(rm) != c or entry[c] != anchor[c]:
                    raise NativeError("QRCZ %s: held owner guard" % r["id"])
                if loc[d] != ("ANCHOR", anchor[d]) or entry[d] is not None:
                    raise NativeError("QRCZ %s: local operand guard" % r["id"])
                if (c, rm) not in incidence or (d, rm) not in incidence:
                    raise NativeError("QRCZ %s: incidence" % r["id"])
                if anchor_occupied(anchor[c]) or anchor[c] not in zhost \
                        or reserved_by(anchor[c]) != c:
                    raise NativeError("QRCZ %s: entry host guard" % r["id"])
        for r in starts:
            active[r["id"]] = r
        trace.append({"date": str(t),
                      "completions": [r["id"] for r in comps],
                      "starts": [r["id"] for r in starts]})
    # ---- endpoint
    if active:
        raise NativeError("records still active at end")
    if set(preds) - done:
        raise NativeError("uncompleted occurrences")
    if rawavail != set(raws):
        raise NativeError("raw slots not all written")
    for c in carriers:
        if loc[c] != ("ANCHOR", anchor[c]) or entry[c] is not None:
            raise NativeError("carrier %s not home at endpoint" % c)
    if zhost or vmode != set(modes):
        raise NativeError("zero/mode ledgers not restored")
    t0 = min(r["_s"] for r in recs)
    D = max(r["_e"] for r in recs) - t0
    m = sum(1 for r in recs if r["kind"] in ("IN", "RETURN"))
    q = sum(1 for r in recs if r["kind"] == "QRCZ")
    # episodes (one mode): IN ... RETURN intervals and owned contacts
    episodes = []
    ins = sorted([r for r in recs if r["kind"] == "IN"], key=lambda r: r["_s"])
    for rin in ins:
        c = rin["carrier"]
        rret = min([r for r in recs if r["kind"] == "RETURN" and r["carrier"] == c
                    and r["_s"] >= rin["_e"]], key=lambda r: r["_s"])
        contacts = sorted([r for r in recs if r["kind"] == "QRCZ" and r["held"] == c
                           and rin["_e"] <= r["_s"] and r["_e"] <= rret["_s"]],
                          key=lambda r: r["_s"])
        episodes.append({"owner": c, "mode": rin["mode"],
                         "span": [str(rin["_s"]), str(rret["_e"])],
                         "contacts": [[r["id"], r["local"], str(r["_s"])] for r in contacts]})
    # one-mode serialization of complete spans
    spans = sorted([(frac(e["span"][0]), frac(e["span"][1]), e["mode"]) for e in episodes])
    for i in range(len(spans)):
        for j in range(i + 1, len(spans)):
            if spans[i][2] == spans[j][2] and spans[j][0] < spans[i][1]:
                raise NativeError("episode spans overlap on one mode")
    return {"legal": True, "t0": str(t0), "D": D, "m": m, "q": q,
            "records": len(recs), "event_trace": trace, "mode_log": mode_log,
            "episodes": episodes,
            "footprints": {rid: sorted("%s:%s" % x for x in fp) for rid, fp in fps.items()}}
