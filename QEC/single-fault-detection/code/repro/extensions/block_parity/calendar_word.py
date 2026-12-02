"""Literal native calendar for the five-visit cross-block parity word."""

from fractions import Fraction


LABELS = ("xA", "zA", "xB", "zB", "l")
RAWS = ("r_L", "r_XA", "r_XB", "r_LZA", "r_ZB")
OWNERS = ("hL", "hXA", "hXB", "hLZA", "hL")
DECODER = dict(zip(LABELS, (["r_XA"], ["r_L", "r_LZA"], ["r_XB"], ["r_ZB"], ["r_L"])))


def contact_orders(n, append_pair=False):
    if n < 4 or n % 2:
        raise ValueError("block width must be even and at least four")
    base = [
        ["A1", "B1", "A2", "B2"],
        ["A1", "A3", "A2", "A4"],
        ["B1", "B3", "B2", "B4"],
        ["A3", "B1", "A4", "B2"],
        ["A1", "B3", "A2", "B4"],
    ]
    offset = 4 if append_pair else 2
    for visit, block in zip(base[1:], "ABAB"):
        visit[offset:offset] = [f"{block}{i}" for i in range(5, n + 1)]
    return base


def build(n, append_pair=False):
    variant = f"S{4*n+4}" + ("_append_control" if append_pair else "")
    return build_from_orders(n, contact_orders(n, append_pair), variant)


def build_from_orders(n, orders, variant):
    """Schedule the five supplied visit orders with the fixed owners and decoder."""
    if len(orders) != len(OWNERS):
        raise ValueError("the parity calendar requires five visits")
    data = [f"{b}{i}" for b in "AB" for i in range(1, n + 1)]
    helpers = list(dict.fromkeys(OWNERS))
    carriers = [{"id": c, "role": role, "anchor": "anc_" + c}
                for role, names in (("data", data), ("helper", helpers)) for c in names]
    records = []

    # Internal dates in half units. Moves take 2 ticks, CZs 3, ACTs 1.
    def add(start, duration, kind, name, **fields):
        records.append(dict(id=name, kind=kind, start=str(Fraction(start, 2)),
                            end=str(Fraction(start + duration, 2)), **fields))

    for h in helpers:
        add(0, 1, "ACT", "prep_" + h, carrier=h, decoration="PREP_X")
    tick = 1
    first_h = {c: 0 for c in data}
    for v, (h, order, raw) in enumerate(zip(OWNERS, orders, RAWS), 1):
        add(tick, 2, "IN", f"v{v}_in", carrier=h, mode="r")
        tick += 2
        for c in order:
            add(tick, 3, "QRCZ", f"v{v}_cz_{c}", held=h, local=c, mode="r")
            tick += 3
            if v == 1:
                first_h[c] = tick
            if v in (2, 3):
                add(first_h[c], 1, "ACT", "open_" + c, carrier=c, decoration="H")
                add(tick, 1, "ACT", "close_" + c, carrier=c, decoration="H")
        add(tick, 2, "RETURN", f"v{v}_return", carrier=h, mode="r")
        tick += 2
        add(tick, 1, "ACT", f"v{v}_read", carrier=h, decoration="MX", raw_write=raw)

    records.sort(key=lambda r: (Fraction(r["start"]), r["id"]))
    last = {}
    for r in records:
        if r["kind"] in ("IN", "RETURN"):
            continue
        sites = (r["held"], r["local"]) if r["kind"] == "QRCZ" else (r["carrier"],)
        occ = "g_" + r["id"]
        r.update(occurrence=occ, predecessors=sorted({last[c] for c in sites if c in last}))
        for c in sites:
            last[c] = occ
    return {
        "schema": "block-parity-r1-calendar-v1", "profile_id": "CORE_REFERENCE",
        "unit": "reference", "n": 2 * n, "block_width": n,
        "variant": variant,
        "durations": {"a_u": "1/2", "p_x": "1/2", "a_r": "1/2", "b": "3/2",
                      "iota": "1", "rho": "1", "zero_replacement": "1/2"},
        "carriers": carriers, "modes": [{"id": "r", "capacity": 1}],
        "incidence": [[c["id"], "r"] for c in carriers], "raws": [{"id": u} for u in RAWS],
        "binding": None, "decoding": {k: {"raws": v, "xor": 0} for k, v in DECODER.items()},
        "records": records,
    }
