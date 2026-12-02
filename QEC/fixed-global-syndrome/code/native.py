"""Native schedule checks for the ordered-tree construction in Appendix L."""

from collections import defaultdict
from fractions import Fraction


def require_check(name, valid):
    if not valid:
        raise ValueError(f"Native schedule check failed: {name}")


def operands(rec):
    return [rec["owner"], rec["local"]] if rec["kind"] == "QRCZ" else [rec["carrier"]]


def footprint(rec):
    fp = {(kind, c) for kind in ("CARRIER", "HOST") for c in operands(rec)}
    for field, kind in (("mode", "MODE"), ("occurrence", "OCCURRENCE"), ("raw", "RAW")):
        if field in rec:
            fp.add((kind, rec[field]))
    return fp


def validate(case):
    """Check each scheduled start and completion and return its measured costs."""
    durations = case["profile_half_units"]
    tag, recs = case["id"]+".", case["records"]
    data, helpers, carriers = map(set, (case["data"], case["helpers"], case["carriers"]))
    modes = set(case["modes"])
    incidence = {tuple(e) for e in case["incidence"]}
    require_check(tag+"partition", not data & helpers and data | helpers == carriers and
                  len(data) == case["n"] and len(helpers) == 2*case["p"] and
                  case["initial_helpers"] == "PRODUCT_ZERO")
    require_check(tag+"IDs", len({r["id"] for r in recs}) == len(recs))
    comp = {r["occurrence"]: r for r in recs if r["kind"] in ("ACT", "QRCZ")}
    require_check(tag+"occurrence_bijection", len(comp) == sum(r["kind"] in ("ACT", "QRCZ") for r in recs))
    for r in recs:
        k = r["kind"]
        require_check(tag+r["id"]+".types_duration", k in durations and
                      r["start_half"] >= 0 and r["end_half"]-r["start_half"] == durations[k] and
                      all(c in carriers for c in operands(r)) and
                      ("mode" not in r or r["mode"] in modes))
        if k in ("ACT", "QRCZ"):
            require_check(tag+r["id"]+".occurrence_schema", r["reads"] == [] and
                          len(r["predecessors"]) == len(set(r["predecessors"])) and
                          all(g in comp and g != r["occurrence"] for g in r["predecessors"]))
        else:
            require_check(tag+r["id"]+".transport_schema", not any(key in r for key in
                          ("occurrence", "predecessors", "reads", "raw", "decoration")))
        if k == "ACT":
            require_check(tag+r["id"]+".ACT_schema", r["decoration"] in {"H", "PREP_X", "MX"} and
                          (r["decoration"] == "H" or r["carrier"] in helpers) and
                          (("raw" in r) == (r["decoration"] == "MX")))
        else:
            require_check(tag+r["id"]+".no_raw", "raw" not in r)
    closure, visiting = {}, set()

    def ancestors(g):
        if g in closure:
            return closure[g]
        require_check(tag+"acyclic."+g, g not in visiting)
        visiting.add(g)
        answer = set(comp[g]["predecessors"])
        for q in comp[g]["predecessors"]:
            answer.update(ancestors(q))
        visiting.remove(g)
        closure[g] = answer
        return answer

    for g in comp:
        ancestors(g)
    by_carrier = defaultdict(list)
    for record in comp.values():
        for carrier in operands(record):
            by_carrier[carrier].append(record)
    for c in carriers:
        chain = sorted(by_carrier[c], key=lambda r: (r["start_half"], r["id"]))
        require_check(tag+f"carrier_DAG_total.{c}", all(chain[i]["occurrence"] in
                      closure[chain[i+1]["occurrence"]] for i in range(len(chain)-1)))
    location = {c: None for c in carriers}
    reserved, active, done, raw = set(), {}, set(), set()
    owner = {m: None for m in modes}
    episodes = []
    current = {}
    starts, ends = defaultdict(list), defaultdict(list)
    for record in recs:
        starts[record["start_half"]].append(record)
        ends[record["end_half"]].append(record)

    for t in sorted(starts.keys() | ends.keys()):
        for r in ends[t]:
            require_check(tag+"completion."+r["id"], r["id"] in active)
            active.pop(r["id"])
            if r["kind"] == "IN":
                c, m = r["carrier"], r["mode"]
                location[c], owner[m] = m, c
                reserved.add(c)
            elif r["kind"] == "RETURN":
                c, m = r["carrier"], r["mode"]
                location[c], owner[m] = None, None
                reserved.remove(c)
                episodes[current.pop(c)]["end_half"] = t
            else:
                done.add(r["occurrence"])
                if "raw" in r:
                    raw.add(r["raw"])
        busy = set().union(*(footprint(r) for r in active.values())) if active else set()
        batch = set()
        for r in starts[t]:
            k, fp = r["kind"], footprint(r)
            require_check(tag+r["id"]+".footprint", not fp & busy and not fp & batch)
            batch.update(fp)
            if "occurrence" in r:
                require_check(tag+r["id"]+".predecessors", r["occurrence"] not in done and
                              all(g in done for g in r["predecessors"]))
            if k == "IN":
                c, m = r["carrier"], r["mode"]
                require_check(tag+r["id"]+".IN_guard", location[c] is None and
                              c not in reserved and owner[m] is None and (c, m) in incidence)
                current[c] = len(episodes)
                episodes.append({"owner": c, "mode": m, "start_half": t})
            elif k == "RETURN":
                c, m = r["carrier"], r["mode"]
                require_check(tag+r["id"]+".RETURN_guard", location[c] == m and
                              owner[m] == c and c in reserved)
            elif k == "QRCZ":
                c, q, m = r["owner"], r["local"], r["mode"]
                require_check(tag+r["id"]+".CZ_guard", c != q and location[c] == m and
                              owner[m] == c and c in reserved and location[q] is None and
                              q not in reserved and (c, m) in incidence and (q, m) in incidence)
            else:
                c = r["carrier"]
                require_check(tag+r["id"]+".ACT_guard", location[c] is None and c not in reserved)
                if "raw" in r:
                    require_check(tag+r["id"]+".fresh_raw", r["raw"] not in raw)
            active[r["id"]] = r
    require_check(tag+"endpoint", not active and not current and not reserved and
                  all(x is None for x in location.values()) and all(x is None for x in owner.values()) and done == set(comp))
    require_check(tag+"two_outputs", raw == {0, 1} and
                  case["target"] == {"checks": ["X"*case["n"], "Z"*case["n"]], "labels": ["X", "Z"]} and
                  case["raw_binding"] == [{"label": "X", "raw": 1, "xor": 0},
                                          {"label": "Z", "raw": 0, "xor": 0}] and
                  sum(r["kind"] == "ACT" and r["decoration"] == "MX" for r in recs) == 2)
    n, p = case["n"], case["p"]
    m = sum(r["kind"] in ("IN", "RETURN") for r in recs)
    q = sum(r["kind"] == "QRCZ" for r in recs)
    require_check(tag+"counts", m == 4*p and q == 2*n+4*(p-1) and
                  len(recs) == 4*n+16*p-8 and len(episodes) == 2*p and
                  sorted(ep["owner"] for ep in episodes) == case["helpers"])
    return {"case_id": case["id"], "n": n, "p": p, "widths": case["widths"],
            "D": str(Fraction(max(r["end_half"] for r in recs), 2)),
            "m": m, "q": q, "records": len(recs), "occurrences": len(comp),
            "episodes": episodes, "raws": sorted(raw)}
