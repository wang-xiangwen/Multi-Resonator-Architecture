"""Literal one-mode calendars, transcribed from the attainment proof of
Theorem pp:one-mode in 02_PRX_v010/selected_parametric_prices.tex
(lines 486-515), with the ideal-protocol MX(A) date pinned to
[S+rho, S+rho+a_r) ("A may write MX after its RETURN while B enters or
works"; the same date is used in R14 UPPER_CONSTRUCTION section 2).

The builder only writes records.  It does not check them; the checker
(native.py / quantum.py) reads the written JSON file.
"""
from fractions import Fraction as Fr


def F(x):
    return Fr(str(x))


def build(profile, n, variant):
    assert variant in ("IDEAL", "SFED")
    assert n >= 4 and n % 2 == 0
    a_u, p_x, a_r = F(profile["a_u"]), F(profile["p_x"]), F(profile["a_r"])
    b, iota, rho = F(profile["b"]), F(profile["iota"]), F(profile["rho"])
    zr = F(profile["other_zero_replacements"])
    a_p = min(a_u, p_x)
    # "Choose PREP_X when p_x <= a_u, including ties, otherwise H on initialized zero."
    prep = "PREP_X" if p_x <= a_u else "H"
    L = iota + rho
    t0 = a_p + iota
    data = ["d%d" % j for j in range(1, n + 1)]
    A, B = "hZ", "hX"           # A = Z-owner (enters first), B = X-owner
    carriers = ([{"id": d, "role": "data", "anchor": "anc_" + d} for d in data]
                + [{"id": A, "role": "helper", "anchor": "anc_" + A},
                   {"id": B, "role": "helper", "anchor": "anc_" + B}])
    recs = []

    def add(rid, kind, s, dur, rule, **kw):
        r = {"id": rid, "kind": kind, "start": str(s), "end": str(s + dur), "rule": rule}
        r.update(kw)
        if kind in ("ACT", "QRCZ"):
            r["occurrence"] = "g_" + rid
        recs.append(r)

    add("PREP_hZ", "ACT", Fr(0), a_p, "plus preparation of A on [0,a_p)",
        carrier=A, decoration=prep)
    add("PREP_hX", "ACT", Fr(0), a_p, "plus preparation of B on [0,a_p)",
        carrier=B, decoration=prep)
    add("IN_hZ", "IN", a_p, iota, "IN A on [a_p,t0)", carrier=A, mode="r")
    if variant == "IDEAL":
        for j in range(1, n + 1):
            add("QZ_%d" % j, "QRCZ", t0 + (j - 1) * b, b,
                "A's Z contacts start at t0+(j-1)b", held=A, local=data[j - 1], mode="r")
        S = t0 + n * b
    else:
        add("FPRE", "QRCZ", t0, b, "F_pre=CZ(A,B) as A's first owned contact",
            held=A, local=B, mode="r")
        for j in range(1, n + 1):
            add("QZ_%d" % j, "QRCZ", t0 + b + (j - 1) * b, b,
                "A's data contacts start at t0+b+(j-1)b", held=A, local=data[j - 1], mode="r")
        S = t0 + (n + 1) * b
    add("RET_hZ", "RETURN", S, rho, "RETURN A at S", carrier=A, mode="r")
    for j in range(1, n + 1):
        add("HMID_%d" % j, "ACT", S, a_u, "middle data H on [S,S+a_u)",
            carrier=data[j - 1], decoration="H")
    add("IN_hX", "IN", S + rho, iota, "IN B at S+rho", carrier=B, mode="r")
    for j in range(1, n + 1):
        add("QX_%d" % j, "QRCZ", S + L + (j - 1) * b, b,
            "B's X contacts start at S+L+(j-1)b", held=B, local=data[j - 1], mode="r")
        add("HPOST_%d" % j, "ACT", S + L + j * b, a_u,
            "restoring H just after its X contact", carrier=data[j - 1], decoration="H")
    T = S + L + n * b
    if variant == "IDEAL":
        add("RET_hX", "RETURN", T, rho, "RETURN B at T", carrier=B, mode="r")
        add("MX_hZ", "ACT", S + rho, a_r, "A writes MX after its RETURN (pinned S+rho)",
            carrier=A, decoration="MX", raw_write="raw_z")
        add("MX_hX", "ACT", T + rho, a_r, "B writes MX after its final RETURN",
            carrier=B, decoration="MX", raw_write="raw_x")
    else:
        add("FPOST", "QRCZ", T, b, "F_post=CZ(B,A) as B's last contact, on [T,T+b)",
            held=B, local=A, mode="r")
        add("RET_hX", "RETURN", T + b, rho, "RETURN B at T+b", carrier=B, mode="r")
        add("MX_hZ", "ACT", T + b, a_r, "A writes MX on [T+b,T+b+a_r)",
            carrier=A, decoration="MX", raw_write="raw_z")
        add("MX_hX", "ACT", T + b + rho, a_r, "B writes MX on [T+b+rho,T+b+rho+a_r)",
            carrier=B, decoration="MX", raw_write="raw_x")
    # computational DAG: union of adjacent edges of each carrier's chronological chain
    by_id = {r["id"]: r for r in recs}

    def chain(ids):
        prev = None
        for rid in ids:
            r = by_id[rid]
            r.setdefault("predecessors", [])
            if prev is not None and ("g_" + prev) not in r["predecessors"]:
                r["predecessors"].append("g_" + prev)
            prev = rid
    for r in recs:
        if r["kind"] in ("ACT", "QRCZ"):
            r.setdefault("predecessors", [])
    if variant == "IDEAL":
        chain(["PREP_hZ"] + ["QZ_%d" % j for j in range(1, n + 1)] + ["MX_hZ"])
        chain(["PREP_hX"] + ["QX_%d" % j for j in range(1, n + 1)] + ["MX_hX"])
    else:
        chain(["PREP_hZ", "FPRE"] + ["QZ_%d" % j for j in range(1, n + 1)] + ["FPOST", "MX_hZ"])
        chain(["PREP_hX", "FPRE"] + ["QX_%d" % j for j in range(1, n + 1)] + ["FPOST", "MX_hX"])
    for j in range(1, n + 1):
        chain(["QZ_%d" % j, "HMID_%d" % j, "QX_%d" % j, "HPOST_%d" % j])
    cal = {
        "schema": "r1-literal-calendar-v1",
        "source": "02_PRX_v010/selected_parametric_prices.tex, proof 'Attainment in Theorem pp:one-mode'",
        "profile_id": profile["id"], "unit": profile["unit"], "n": n, "variant": variant,
        "durations": {"a_u": str(a_u), "p_x": str(p_x), "a_r": str(a_r), "b": str(b),
                      "iota": str(iota), "rho": str(rho), "zero_replacement": str(zr)},
        "derived": {"a_p": str(a_p), "L": str(L), "t0": str(t0), "S": str(S), "T": str(T),
                    "prep_decoration": prep},
        "carriers": carriers,
        "modes": [{"id": "r", "capacity": 1}],
        "incidence": [[c["id"], "r"] for c in carriers],
        "raws": [{"id": "raw_x"}, {"id": "raw_z"}],
        "task": {"ordered_checks": [["x", "X", "+"], ["z", "Z", "+"]],
                 "description": "positive ordered T_n=(X^{(x)n}, Z^{(x)n}), public order (x,z)"},
        "binding": {"x": {"raw": "raw_x", "xor": 0}, "z": {"raw": "raw_z", "xor": 0}},
        "roles": {"A": A, "B": B},
        "records": recs,
    }
    return cal
