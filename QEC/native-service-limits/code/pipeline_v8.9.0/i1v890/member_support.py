"""Finite-member support envelope for the ideal adjoints in ct:backward-support.

At complete macro boundaries only an initially propagating ancilla can add
DATA sites. Other ancillas added by a syndrome CNOT carry the nonpropagating
Pauli. Complete routing permutes tops and fixes ports/bridges. Complete
vertical macros fix their ports. Prep and reset remove helper support;
unread complete groups dephase Pauli terms without extending DATA support.
The final correction adds only the original check's record character.
"""
from collections import Counter, defaultdict

from .canon import require
from .routing import konig_colour
from .rules import groups_of

RULE = "ct:member-backward-support"


def contact_batches(rows):
    """Use the native compiler's deterministic matching order."""
    colours, _ = konig_colour([(i, d) for i, _, support in rows for d in support])
    batches = [[] for _ in range(max(colours.values()) + 1)]
    for contact, beta in colours.items():
        batches[beta].append(contact)
    return batches


def _frontier(cases):
    """Keep only nondominated (DATA, AUX) bounds for positive bath rates."""
    points = []
    max_aux = -1
    for data, aux in sorted(cases, reverse=True):
        if aux > max_aux:
            points.append({"data": data, "aux": aux, "example": cases[data, aux]})
            max_aux = aux
    return points


def _incidence(member, g):
    supports = [tuple(s) for _, s in member.x_checks + member.z_checks]
    incidence = [[] for _ in range(member.n)]
    groups = groups_of(member, g)
    row_group = [None] * len(supports)
    for group, (typ, rows) in enumerate(groups):
        offset = 0 if typ == "X" else len(member.x_checks)
        for row, _, data in rows:
            original = offset + row
            row_group[original] = group
            for d in data:
                incidence[d].append(original)
    return supports, incidence, row_group, groups


def support_envelope(member, g, native_groups=None):
    """Enumerate finite support ceilings, valid at arbitrary times t and u.

    The combined categories are an upper envelope, not exact support sizes.
    DATA incidence refers to original code sites; routing only moves
    auxiliary labels. An earlier partial macro can expand only the support
    already present at the macro's complete boundary.
    """
    supports, incidence, row_group, groups = _incidence(member, g)
    n_x = len(member.x_checks)
    if native_groups is not None:
        require(len(native_groups) == len(groups), RULE, "complete replay group table required")

    cases = {kind: {} for kind in ("complete_boundary", "earlier_route", "earlier_vertical", "same_vertical")}
    max_support = {kind: 0 for kind in cases}
    counts = Counter()

    def insert(kind, data, aux, example):
        cases[kind].setdefault((data, aux), example)
        max_support[kind] = max(max_support[kind], data + aux)

    def visit(data, ports, example):
        incident = {row for d in data for row in incidence[d]}
        counts_by_group = Counter(row_group[row] for row in incident)
        aux = max(counts_by_group.values(), default=0) + ports
        n = len(data)
        insert("complete_boundary", n, aux, example)
        # Disjoint coarse exchanges touch four AUX and no DATA.
        insert("earlier_route", n, 4 * aux, example)
        # Each touched vertical footprint contains one DATA and two AUX.
        # Count also the untouched support, as singleton footprints.
        insert("earlier_vertical", n + aux, 2 * (n + aux), example)

    def label(row):
        return ("X", row) if row < n_x else ("Z", row - n_x)

    # Includes terminals in AUX-only layers and before or after final correction.
    # After correction the inserted ancilla measures this very row and therefore
    # cannot enlarge the DATA set beyond that row's own support.
    for original, support in enumerate(supports):
        counts["terminal_check_cases"] += 1
        visit(support, 0, {"check": label(original), "terminal": "no_partial_vertical"})

    for group, (typ, rows) in enumerate(groups):
        offset = 0 if typ == "X" else n_x
        batches = contact_batches(rows)
        if native_groups is not None:
            native = native_groups[group]
            require(native["group"] == group and native["type"] == typ and native["pass"]
                    and native["verticals_per_batch"] == [len(b) for b in batches],
                    RULE, "matching counts differ from the native replay", group=group)
        for beta, batch in enumerate(batches):
            seeds = defaultdict(list)
            for measured, d in batch:
                for original in incidence[d]:
                    seeds[original].append(measured + offset)
            for original, measured in seeds.items():
                counts["terminal_partial_check_batch_cases"] += 1
                example = {"check": label(original), "terminal": "partial_vertical",
                           "group": group, "batch": beta, "touched_macros": len(measured)}
                # If both times lie in the same vertical layer, only terminal
                # footprints meeting the original check can affect it.
                insert("same_vertical", len(supports[original]), 2 * len(measured), example)
                # If u is earlier, the initial ancillas can add DATA sites only
                # from their own checks. Each initial footprint has one port.
                data = set(supports[original])
                for row in measured:
                    data.update(supports[row])
                visit(data, len(measured), example)

    fronts = {kind: _frontier(pairs) for kind, pairs in cases.items()}
    require(max(max_support.values()) <= 1396, RULE, "finite envelope exceeds the paper's support ceiling")
    return {
        "scope": "All original checks and 0 <= u <= t <= T, including partial parent layers, "
                 "cross-group propagation and both sides of the final correction.",
        "method": "Count finite incidence and disjoint macro footprints using the proven full-macro identities.",
        "cases": counts,
        "max_support_by_category": max_support,
        "nondominated_support_bounds": fronts,
        "maximum_quantum_support_bound": max(max_support.values()),
    }


def weighted_support(envelope, data_rate, aux_rate):
    """Upper bound on gamma_D * |S cap D| + gamma_A * |S cap A|."""
    return max(data_rate * row["data"] + aux_rate * row["aux"]
               for points in envelope["nondominated_support_bounds"].values() for row in points)


def integrated_support_areas(member, inst, durations, g, native_groups):
    """Sum carrier-ticks over all check adjoints at stable observation times.

    For a complete or AUX-only terminal layer, the DATA set of a pulled-back
    original check remains inside its original support. Within one earlier
    group only that group's rows incident to this set can carry auxiliary
    factors. A group with no incident rows leaves the check entirely on DATA.

    After correction, the recorded character cancels the DATA check when
    pulled back through its own complete syndrome instrument; before that
    group the observable is the quantum identity.
    """
    supports, incidence, row_group, groups = _incidence(member, g)
    require(len(native_groups) == len(groups), RULE, "complete replay group table required")
    total_weight = sum(map(len, supports))
    all_rows = [[0, 0] for _ in groups]
    after_own_group = [[0, 0] for _ in groups]
    for j, data in enumerate(supports):
        neighbours = {row for d in data for row in incidence[d]}
        for k, count in Counter(row_group[row] for row in neighbours).items():
            all_rows[k][0] += count
            all_rows[k][1] += len(data)
            if k >= row_group[j]:
                after_own_group[k][0] += count
                after_own_group[k][1] += len(data)

    act = durations.ints[2]
    route = durations.i(15 * inst.K * durations.delta_sw)
    vertical = durations.i(2 * durations.delta_sw + durations.tau_cnot)
    clock = 0
    data_area = aux_area = 0
    corrected_extra_data = corrected_aux = 0
    area_at_tick = {0: (0, 0)}

    def advance(span, extra_data, aux):
        nonlocal clock, data_area, aux_area
        clock += span
        data_area += span * (total_weight + extra_data)
        aux_area += span * aux
        area_at_tick[clock] = (data_area, aux_area)

    for k, native in enumerate(native_groups):
        require(native["group"] == k and native["start"] == clock and native["pass"],
                RULE, "incorrect group start for the integrated support budget", group=k)
        batches = native["nu_derived"]
        incident, affected_weight = all_rows[k]
        retained, retained_weight = after_own_group[k]
        advance(act, 0, incident)
        for _ in range(batches):
            advance(route, 0, 4 * incident)
            advance(vertical, incident, 2 * (affected_weight + incident))
        advance(2 * act, 0, incident)
        require(native["end"] == clock, RULE, "incorrect group end for the integrated support budget", group=k)
        corrected_extra_data += batches * vertical * retained
        corrected_aux += (3 * act + 4 * batches * route) * retained
        corrected_aux += 2 * batches * vertical * (retained_weight + retained)

    advance(act, 0, 0)
    corrected_data = corrected_extra_data + sum(
        len(data) * (clock - native_groups[row_group[j]]["start"]) for j, data in enumerate(supports))
    require(corrected_data <= data_area and corrected_aux <= aux_area,
            RULE, "corrected adjoint budget must fit inside the stable aggregate budget")
    return area_at_tick, (corrected_data, corrected_aux)
