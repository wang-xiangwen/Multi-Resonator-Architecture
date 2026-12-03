"""All-time noisy energy before the compiled policy first acts on DATA.

Before any nonidentity DATA operation the supplied encoded input evolves under
independent depolarization. MOVE is quantum identity and AUX-only operations
cannot change the reduced DATA state. The bounds use exact rationals.
"""
from collections import Counter
from decimal import Decimal, localcontext
from fractions import Fraction

from . import injection, installation
from .canon import require
from .compiler import CycleCompiler
from .constants import ETA, PREC, dec
from .native import GATE_DECOS, NativeReplay
from .pauli import SparsePauli


def quiet_bounds(weight_counts, gamma, time):
    """Bound sum_w count(w)*(1-exp(-4*gamma*w*time))/2 outward."""
    lower = upper = Fraction(0)
    for weight, count in weight_counts.items():
        x = 4 * gamma * weight * time
        # e^x >= 1+x and e^-x >= 1-x.
        lower += Fraction(count, 2) * x / (1 + x)
        upper += Fraction(count, 2) * min(x, 1)
    return lower, upper


def _quiet_decimal(weight_counts, gamma, time):
    with localcontext() as ctx:
        ctx.prec = PREC
        half = Decimal(1) / 2
        total = sum((count * half * (1 - (-dec(4 * gamma * weight * time)).exp())
                     for weight, count in weight_counts.items()), Decimal(0))
    return format(total, ".14e")


def _zero_on_encoded_aux_input(observable, gates, data, time):
    """Find a zero ideal expectation and upper-bound integrated suffix support."""
    pauli = SparsePauli(observable)
    data_ticks = aux_ticks = 0

    def integrate_to(end):
        nonlocal time, data_ticks, aux_ticks
        data_size = sum(c in data for c in pauli.ops)
        span = time - end
        data_ticks += span * data_size
        aux_ticks += span * (len(pauli.ops) - data_size)
        time = end

    def evidence(reason, carrier, **details):
        return {
            "reason": reason, "carrier": carrier, "pauli": pauli.ops[carrier],
            "support_area_ticks": {"data": data_ticks, "aux": aux_ticks}, **details,
        }

    for op in reversed(gates):
        kind, operands, deco = op[2], op[3], op[5]
        end = op[0] + op[1]
        if kind == "INT":
            if all(c not in pauli.ops for c in operands):
                continue
            integrate_to(end)
            transverse = any(pauli.get(c) in ("X", "Y") for c in operands)
            pauli.cz(*operands)
            if transverse:
                # The full pullback counts its Pauli support until the next
                # completion. A partial CZ may act on both operands instead.
                for c in operands:
                    if c not in pauli.ops:
                        if c in data:
                            data_ticks += op[1]
                        else:
                            aux_ticks += op[1]
            continue
        carrier = operands[0]
        if carrier not in pauli.ops:
            continue
        integrate_to(end)
        if deco in GATE_DECOS:
            pauli.gate1(carrier, deco, backward=True)
        elif deco in ("PREP_Z", "PREP_X", "RESET_Z"):
            expected = "X" if deco == "PREP_X" else "Z"
            if pauli.ops[carrier] != expected:
                return evidence("zero Pauli expectation after preparation", carrier, preparation=deco)
            del pauli.ops[carrier]
        else:
            return None
    integrate_to(0)
    for carrier, letter in sorted(pauli.ops.items()):
        if carrier not in data and letter != "Z":
            return evidence("transverse Pauli on a zero-initialized auxiliary carrier", carrier)
    return None


def _first_int_witness(member, inj, data, completed, ops, first, durations):
    """Try to certify a zero ideal expectation at the end of one full DATA INT."""
    end = first + durations.ints[1]
    touched = {c for o in ops if o[2] == "INT" and o[0] == first for c in o[3] if c in data}
    active = {c for o in ops if o[2] == "INT" and o[0] < end < o[0] + o[1] for c in o[3]}
    gates = completed + _gate_completions(ops, end)
    if any(op[6] for op in gates):
        return None
    for check, support in member.x_checks:
        obs = {inj.carriers[d]: "X" for d in support}
        if touched.isdisjoint(obs) or not active.isdisjoint(obs):
            continue
        zero = _zero_on_encoded_aux_input(obs, gates, data, end)
        if zero:
            return {"time": Fraction(end, durations.scale), "check_type": "X",
                    "check_label": check, "physical_support": sorted(obs),
                    "ideal_check_expectation": 0, "ideal_violation": Fraction(1, 2), **zero}
    return None


def _gate_completions(ops, end):
    return sorted((o for o in ops if o[2] in ("ACT", "INT") and o[0] + o[1] <= end),
                  key=lambda o: o[0] + o[1])


def first_data_action(member, inst, inj, durations, group_size):
    """Find the initial window and check one possible full INT energy witness."""
    replay = NativeReplay(inst, durations)
    data = set(inj.carriers)
    compiler = CycleCompiler(member, inst, inj, durations, group_size)
    operations = 0
    completed_gates = []
    last_layer_end = 0
    for layer, ops in compiler.layers(0, 0, only_groups=[0]):
        require(layer["start"] >= last_layer_end, "ct:cycle-cost", "the prefix layers overlap")
        require(all(layer["start"] <= op[0] and op[0] + op[1] <= layer["end"] for op in ops),
                "ct:cycle-cost", "operation outside its layer in the initial window")
        last_layer_end = layer["end"]
        actions = []
        for start, span, kind, operands, *_ in ops:
            if kind in ("INT", "ACT") and not data.isdisjoint(operands):
                actions.append((start if kind == "INT" else start + span, kind))
        if actions:
            first = min(t for t, _ in actions)
            prefix = [op for op in ops if op[0] <= first]
            first_actions = Counter(kind for t, kind in actions if t == first)
            witness = None
            if set(first_actions) == {"INT"} and first + durations.ints[1] <= layer["end"]:
                witness = _first_int_witness(member, inj, data, completed_gates, ops, first, durations)
            check_until = first if witness is None else int(witness["time"] * durations.scale)
            replay.feed(op for op in ops if op[0] <= check_until)
            replay.settle(check_until)
            require(not replay.errors, "mod:native", "initial native operations failed replay",
                    errors=replay.errors)
            return ({
                "end": Fraction(first, durations.scale),
                "end_bound_side": "left limit",
                "first_actions": dict(first_actions),
                "first_layer": {key: layer[key] for key in ("layer", "group", "start", "end")},
                "native_ops_checked_at_or_before_end": operations + len(prefix),
            }, witness)
        replay.feed(ops)
        operations += len(ops)
        completed_gates.extend(_gate_completions(ops, layer["end"]))
    raise RuntimeError("The first compiled group has no DATA action")


def assess(member, durations, group_size, rates, *, aux_over_data="2"):
    rates = tuple(Fraction(rate) for rate in rates)
    aux_over_data = Fraction(aux_over_data)
    require(rates and min(rates) > 0 and aux_over_data > 0, "ct:generator",
            "choose positive DATA rates and positive AUX-to-DATA rate ratio")
    inst = installation.installation_for(member.n)
    inj = injection.canonical_injection(member, inst)
    window, witness = first_data_action(member, inst, inj, durations, group_size)
    counts = Counter(len(support) for _, support in member.x_checks + member.z_checks)
    cap = ETA * member.n
    endpoint = window["end"]
    thresholds = None
    quiet_limit = None
    if endpoint > 0 and counts:
        slope = 2 * endpoint * sum(w * n for w, n in counts.items())
        widest = 4 * endpoint * max(counts)
        # V >= slope * gamma / (1 + widest * gamma).
        excess_slope = slope - widest * cap
        if excess_slope > 0:
            quiet_limit = cap / excess_slope
        thresholds = {
            "at_or_below_guarantees_cap_until_end": cap / slope,
            "strictly_above_guarantees_cap_violation_by_end": quiet_limit,
        }
    rate_factor = 3 * (member.n + (inst.N - member.n) * aux_over_data)
    local_factor = None
    rate_exclusion = None
    if witness is not None:
        area = witness["support_area_ticks"]
        local_factor = 3 * (area["data"] + area["aux"] * aux_over_data) / durations.scale
    if quiet_limit is not None and local_factor and witness["ideal_violation"] > cap:
        ideal = witness["ideal_violation"]
        # Either the global no-jump event or the local Duhamel bound suffices.
        no_jump_limit = (1 - cap / ideal) / (rate_factor * witness["time"])
        local_limit = (ideal - cap) / local_factor
        first_int_limit = max(no_jump_limit, local_limit)
        rate_exclusion = {
            "gamma_aux_over_gamma_data": aux_over_data,
            "quiet_violation_strictly_above": quiet_limit,
            "first_int_violation_strictly_below": first_int_limit,
            "first_int_no_jump_limit": no_jump_limit,
            "first_int_local_duhamel_limit": local_limit,
            "all_positive_data_rates_excluded_for_this_policy": quiet_limit < first_int_limit,
        }
    profiles = []
    for rate in rates:
        lo, hi = quiet_bounds(counts, rate, endpoint)
        if lo > cap:
            status = "CAP_VIOLATED_IN_WINDOW"
        elif hi <= cap:
            status = "CAP_HOLDS_THROUGH_WINDOW"
        else:
            status = "BOUND_INCONCLUSIVE"
        contact = None
        if witness is not None:
            no_jump_lower = max(0, 1 - rate * rate_factor * witness["time"])
            no_jump_energy = no_jump_lower * witness["ideal_violation"]
            local_energy = max(0, witness["ideal_violation"] - rate * local_factor)
            contact_lower = max(no_jump_energy, local_energy)
            contact = {
                "energy_lower_bound": contact_lower, "cap_violated": contact_lower > cap,
                "no_jump_probability_lower": no_jump_lower, "no_jump_energy_lower_bound": no_jump_energy,
                "local_duhamel_energy_lower_bound": local_energy,
            }
        profiles.append({
            "gamma_data": rate, "gamma_aux": rate * aux_over_data,
            "status": status, "energy_lower_at_end": lo, "energy_upper_at_end": hi,
            "energy_at_end_approx": _quiet_decimal(counts, rate, endpoint), "first_int": contact,
            "samples": [{"time": endpoint * Fraction(i, 4),
                         "energy_approx": _quiet_decimal(counts, rate, endpoint * Fraction(i, 4))}
                        for i in range(5)],
        })
    return {
        "schema": "i1-v8.9.0-first-noisy-window-v1",
        "scope": "Encoded DATA under the compiled initial window, plus a one-time lower bound if a full-INT witness is found.",
        "member": member.name, "data_qubits": member.n, "carriers": inst.N,
        "group_size": group_size, "durations": durations.as_json(),
        "member_sha256": member.sha256, "injection_sha256": inj.sha256, "check_weight_counts": counts,
        "energy_cap": cap, "window": window, "first_int_witness": witness,
        "rate_threshold_bracket": thresholds, "rate_exclusion": rate_exclusion, "profiles": profiles,
    }
