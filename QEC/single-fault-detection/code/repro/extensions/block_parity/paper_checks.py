"""Finite checks against the decoder, lower bound, table and figure in P1 v1.3."""

import csv
from fractions import Fraction
from itertools import product


def minimum_basis_weight(weights):
    """Greedy minimum-weight basis of the 32 labelled elements of the Pauli group."""
    span = {0}
    total = 0
    for word, weight in sorted(weights.items(), key=lambda item: item[1]):
        label = int(word, 2)
        if label not in span:
            span |= {v ^ label for v in span}
            total += weight
    assert len(span) == 32
    return total


def check_schedule(calendar, result, appended):
    n = result["width_per_block"]
    raws = ("r_L", "r_XA", "r_XB", "r_LZA", "r_ZB")
    labels = ("xA", "zA", "xB", "zB", "l")
    for bits in product((0, 1), repeat=5):
        raw = dict(zip(raws, bits))
        observed = []
        for label in labels:
            spec = calendar["decoding"][label]
            observed.append((sum(raw[k] for k in spec["raws"]) + spec["xor"]) % 2)
        ell, xa, xb, lza, zb = bits
        assert observed == [xa, ell ^ lza, xb, zb, ell], (bits, observed)

    weights = result["group_weights_by_xA_zA_xB_zB_l"]
    q_lower = minimum_basis_weight(weights)
    assert weights["00001"] == 4 and min(v for k, v in weights.items() if k not in ("00000", "00001")) >= n
    assert q_lower == 4*n + 4 == result["q"]
    duration = {k: Fraction(v) for k, v in calendar["durations"].items()}
    assert (duration["p_x"], duration["iota"], duration["rho"], duration["b"], duration["a_r"]) == (
        Fraction(1, 2), 1, 1, Fraction(3, 2), Fraction(1, 2))
    d_lower = duration["p_x"] + 5*(duration["iota"] + duration["rho"]) + duration["b"]*q_lower + duration["a_r"]
    assert d_lower == 6*n + 17 == Fraction(result["D"])
    assert result["m"] == 10 and Fraction(result["C"]) == result["m"] + d_lower/3

    # Appendix I lists each visit in its physical order, including the retained fifth owner.
    orders = [["A1", "B1", "A2", "B2"], ["A1", "A3", "A2", "A4"],
              ["B1", "B3", "B2", "B4"], ["A3", "B1", "A4", "B2"], ["A1", "B3", "A2", "B4"]]
    for order, block in zip(orders[1:], "ABAB"):
        pos = len(order) if appended else 2
        order[pos:pos] = [f"{block}{i}" for i in range(5, n+1)]
    writers = {r["raw_write"]: r for r in calendar["records"] if "raw_write" in r}
    assert set(writers) == set(raws) and len(result["visits"]) == 5
    # Conjugating each data CZ by its preceding Hadamards recovers the physical control axis.
    data = {c["id"] for c in calendar["carriers"] if c["role"] == "data"}
    rotated = set()
    axes = {}
    for record in sorted(calendar["records"], key=lambda r: (Fraction(r["end"]), r["id"])):
        if record["kind"] == "ACT" and record["carrier"] in data:
            assert record["decoration"] == "H"
            rotated.symmetric_difference_update([record["carrier"]])
        elif record["kind"] == "QRCZ":
            axes[record["id"]] = "X" if record["local"] in rotated else "Z"
    assert not rotated
    controls = ("M", "S_X^A", "S_X^B", "M S_Z^A", "M S_Z^B")
    rows = []
    for i, (visit, owner, raw, order) in enumerate(zip(result["visits"], ("hL", "hXA", "hXB", "hLZA", "hL"), raws, orders)):
        contacts = [site for _, site, _ in visit["contacts"]]
        axis = "X" if i in (1, 2) else "Z"
        assert all(axes[rid] == axis for rid, _, _ in visit["contacts"])
        assert visit["owner"] == owner and contacts == order
        writer = writers[raw]
        assert (writer["decoration"], writer["carrier"], Fraction(writer["start"])) == (
            "MX", owner, Fraction(visit["span"][1]))
        rows.append({"owner": owner, "controlled_pauli": controls[i], "contacts": contacts, "mode_interval": visit["span"],
                     "raw": raw, "readout_end": writer["end"]})
    if n == 6:
        table_xiii = [("1/2", "17/2", "9"), ("17/2", "39/2", "20"), ("39/2", "61/2", "31"),
                      ("61/2", "83/2", "42"), ("83/2", "105/2", "53")]
        assert [(*row["mode_interval"], row["readout_end"]) for row in rows] == table_xiii

    expected_locations = {"QRCZ": 15*result["q"], "IN": 15, "RETURN": 15, "ACT": 3*(4*n+9), "RAWFLIP": 5}
    assert result["by_location"] == expected_locations and sum(expected_locations.values()) == result["fm1"]
    if not appended:
        assert result["classes"]["LOGICAL"] == result["classes"]["PARITY"] == 0
    return {"width_per_block": n, "minimum_basis_weight": q_lower, "duration_lower_bound": str(d_lower),
            "decoder_raw_strings_checked": 32, "visits": rows, "faults_by_location": expected_locations}


def figure_fault(folder, name):
    attaining = name == "S28"
    cut = "v2_cz_A6" if attaining else "v2_cz_A4"
    with (folder / (name + ".fm1.csv")).open(encoding="utf-8", newline="") as stream:
        rows = [row for row in csv.DictReader(stream) if row["record"] == cut and row["pauli"] == "hXA=X"]
    assert len(rows) == 1
    row = rows[0]
    expected = ("r_LZA|r_ZB", "IXIXIIIIIIII", "RAW") if attaining else ("", "IIIIXXIIIIII", "LOGICAL")
    assert row["end"] == "31/2" and (row["raw_flips"], row["residual"], row["class"]) == expected
    return row
