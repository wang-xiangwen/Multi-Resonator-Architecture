from __future__ import annotations
from dataclasses import dataclass
from types import MappingProxyType
from ortools.sat.python import cp_model
from mrdc.errors import _sve as _exact_model__sve
from mrdc.model_instance import (
    PhysicalQubitId as _exact_model_PhysicalQubitId,
    RoutedGateId as _exact_model_RoutedGateId,
)
from mrdc.replay import ReplayContext as _exact_model_ReplayContext
LOCAL_SLOT = -1


def _exact_model__require_strict_int(value, what, type_name, rule_id='M7-BIND-TYPE'):
    """A strict ``int``: ``bool`` is rejected, since ``True == 1``."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise _exact_model__sve(type_name, rule_id, f'{what} must be a strict int, not {type(value).__name__}')


@dataclass(frozen=True)
class GeneratedCounts:
    """Per-family actual generated-variable counts; measure construction, never post-presolve counts."""
    gate_layer: int
    resolver: int
    load: int
    unload: int
    occupancy: int
    state: int
    local_anchor: int
    layer_used: int
    mediated_layer_used: int
    total: int


@dataclass(frozen=True)
class ExactModel:
    """Built F_core model with immutable canonical index records and read-only stores.

    Full anchor/resonator domains are dense; incidence and gate/resolver ids use
    upstream canonical order. State slots are local first, then compat ascending.
    Layers are 0..T-1; boundaries 0..T. Accessors use plain integer ids. Counting
    and ordering use recorded tuples, never mapping iteration.
    """
    handle: cp_model.CpModel
    horizon: int
    gates: tuple
    mediated: tuple
    single: tuple
    anchors: tuple
    resonators: tuple
    incidence: tuple
    resolvers: tuple
    operands: tuple
    state_slots: tuple
    _gate_layer: MappingProxyType
    _resolver: MappingProxyType
    _load: MappingProxyType
    _unload: MappingProxyType
    _occupancy: MappingProxyType
    _state: MappingProxyType
    _local_anchor: MappingProxyType
    _layer_used: tuple
    _mediated_layer_used: tuple

    def _require_layer(self, layer):
        _exact_model__require_strict_int(layer, 'layer', 'ExactModel', 'M7-BIND-INDEX')
        if not 0 <= layer < self.horizon:
            raise _exact_model__sve('ExactModel', 'M7-BIND-INDEX', f'layer {layer} outside 0..{self.horizon - 1}')

    def _require_boundary(self, boundary):
        _exact_model__require_strict_int(boundary, 'boundary', 'ExactModel', 'M7-BIND-INDEX')
        if not 0 <= boundary <= self.horizon:
            raise _exact_model__sve('ExactModel', 'M7-BIND-INDEX', f'boundary {boundary} outside 0..{self.horizon}')

    def _lookup(self, store, key, what):
        variable = store.get(key)
        if variable is None:
            raise _exact_model__sve('ExactModel', 'M7-BIND-INDEX', f'{what} {key} is outside the declared index domain')
        return variable

    def gate_layer(self, gate, layer):
        """``x_{g,ℓ}`` -- gate ``g`` executes in layer ``ℓ``."""
        _exact_model__require_strict_int(gate, 'gate', 'ExactModel', 'M7-BIND-INDEX')
        self._require_layer(layer)
        return self._lookup(self._gate_layer, (gate, layer), 'gate_layer')

    def resolver(self, gate, resonator, layer):
        """``z_{g,r,ℓ}`` -- mediated ``g`` resolved by ``r ∈ R_g``."""
        _exact_model__require_strict_int(gate, 'gate', 'ExactModel', 'M7-BIND-INDEX')
        _exact_model__require_strict_int(resonator, 'resonator', 'ExactModel', 'M7-BIND-INDEX')
        self._require_layer(layer)
        return self._lookup(self._resolver, (gate, resonator, layer), 'resolver')

    def load(self, anchor, resonator, layer):
        """``L_{q,r,ℓ}`` -- load event for ``(q, r) ∈ B``."""
        _exact_model__require_strict_int(anchor, 'anchor', 'ExactModel', 'M7-BIND-INDEX')
        _exact_model__require_strict_int(resonator, 'resonator', 'ExactModel', 'M7-BIND-INDEX')
        self._require_layer(layer)
        return self._lookup(self._load, (anchor, resonator, layer), 'load')

    def unload(self, anchor, resonator, layer):
        """``U_{q,r,ℓ}`` -- unload event for ``(q, r) ∈ B``."""
        _exact_model__require_strict_int(anchor, 'anchor', 'ExactModel', 'M7-BIND-INDEX')
        _exact_model__require_strict_int(resonator, 'resonator', 'ExactModel', 'M7-BIND-INDEX')
        self._require_layer(layer)
        return self._lookup(self._unload, (anchor, resonator, layer), 'unload')

    def occupancy(self, resonator, layer):
        """Inclusive o[r,l] is fully channelled from both boundary states (thesis:734-736, r39)."""
        _exact_model__require_strict_int(resonator, 'resonator', 'ExactModel', 'M7-BIND-INDEX')
        self._require_layer(layer)
        return self._lookup(self._occupancy, (resonator, layer), 'occupancy')

    def state(self, anchor, boundary, slot):
        """One-hot boundary-state literal: local or a resonator in compat(q); exactly-one declares the domain."""
        _exact_model__require_strict_int(anchor, 'anchor', 'ExactModel', 'M7-BIND-INDEX')
        _exact_model__require_strict_int(slot, 'slot', 'ExactModel', 'M7-BIND-INDEX')
        self._require_boundary(boundary)
        return self._lookup(self._state, (anchor, boundary, slot), 'state')

    def local_anchor(self, gate, anchor, layer):
        """Mediated operand's a_loc is executed AND local, fully channelled rather than fixed by a sum identity (r39)."""
        _exact_model__require_strict_int(gate, 'gate', 'ExactModel', 'M7-BIND-INDEX')
        _exact_model__require_strict_int(anchor, 'anchor', 'ExactModel', 'M7-BIND-INDEX')
        self._require_layer(layer)
        return self._lookup(self._local_anchor, (gate, anchor, layer), 'local_anchor')

    def layer_used(self, layer):
        """Fully channelled u_l: layer l contains a routed gate or MOVE (thesis:640)."""
        self._require_layer(layer)
        return self._layer_used[layer]

    def mediated_layer_used(self, layer):
        """Fully channelled utilde_l: layer l carries a mediated CZ or MOVE (thesis:641)."""
        self._require_layer(layer)
        return self._mediated_layer_used[layer]

    def move_count_expr(self):
        """Return m = sum(L+U) over compatible incidence and layers; this expression posts no objective."""
        terms = []
        for anchor, resonator in self.incidence:
            for layer in range(self.horizon):
                terms.append(self._load[anchor, resonator, layer])
                terms.append(self._unload[anchor, resonator, layer])
        return cp_model.LinearExpr.sum(terms)

    def depth_all_expr(self):
        """Return D_all = sum(u_l) from the fully channelled indicators (thesis:640)."""
        return cp_model.LinearExpr.sum([self._layer_used[layer] for layer in range(self.horizon)])

    def depth_med_expr(self):
        """`D_med = sum_l utilde_l` (thesis:641), over the channelled
        `utilde`, for the reason `depth_all_expr` records."""
        return cp_model.LinearExpr.sum([self._mediated_layer_used[layer] for layer in range(self.horizon)])

    def generated_counts(self):
        """Per-family counts of the constructed variable universe."""
        per_family = (len(self._gate_layer), len(self._resolver), len(self._load), len(self._unload), len(self._occupancy), len(self._state), len(self._local_anchor), len(self._layer_used), len(self._mediated_layer_used))
        return GeneratedCounts(*per_family, total=sum(per_family))


def build_model(context, *, horizon):
    """Build at an explicit positive horizon, validating all inputs before creating variables."""
    if not isinstance(context, _exact_model_ReplayContext):
        raise _exact_model__sve('build_model', 'M7-BIND-TYPE', f'context must be the frozen M4 ReplayContext, not {type(context).__name__}; M7 never rebuilds the bound views')
    _exact_model__require_strict_int(horizon, 'horizon', 'build_model')
    if horizon < 1:
        raise _exact_model__sve('build_model', 'M7-BIND-HORIZON', f'horizon must be >= 1, not {horizon}; thesis:620 fixes T in N_{{>0}}, so a zero-layer model is not representable even for the empty instance')
    architecture = context.architecture
    topology = context.topology_view
    precedence = context.precedence_view
    n_qubits = architecture.n_qubits
    n_resonators = architecture.n_resonators
    anchors = tuple(range(n_qubits))
    resonators = tuple(range(n_resonators))
    layers = tuple(range(horizon))
    boundaries = tuple(range(horizon + 1))
    incidence = tuple(((qubit.value, resonator.value) for qubit, resonator in architecture.incidence))
    gates = tuple((gate.gate_id.value for gate in context.instance.dag.gates))
    mediated = tuple((gate.value for gate in precedence.mediated_gates()))
    mediated_set = frozenset(mediated)
    single = tuple((gate for gate in gates if gate not in mediated_set))
    resolvers = []
    operands = []
    for gate in mediated:
        resolver_set = tuple((resonator.value for resonator in precedence.resolver_set(_exact_model_RoutedGateId(gate))))
        if not resolver_set:
            raise _exact_model__sve('build_model', 'M7-INTERNAL-RESOLVER-EMPTY', f'mediated gate {gate} has an empty resolver set; thesis:628 makes R_g nonempty part of Stage-2 well-formedness, so this is a broken premise and not a scientific infeasibility, and encoding it would be misreported as one')
        resolvers.append(resolver_set)
        operands.append(tuple((anchor.value for anchor in precedence.support(_exact_model_RoutedGateId(gate)))))
    resolvers = tuple(resolvers)
    operands = tuple(operands)
    state_slots = tuple(((LOCAL_SLOT,) + tuple((resonator.value for resonator in topology.compat(_exact_model_PhysicalQubitId(anchor)))) for anchor in anchors))
    handle = cp_model.CpModel()
    gate_layer = {}
    for gate in gates:
        for layer in layers:
            gate_layer[gate, layer] = handle.new_bool_var(f'x[g={gate},l={layer}]')
    resolver = {}
    for position, gate in enumerate(mediated):
        for resonator in resolvers[position]:
            for layer in layers:
                resolver[gate, resonator, layer] = handle.new_bool_var(f'z[g={gate},r={resonator},l={layer}]')
    load = {}
    for anchor, resonator in incidence:
        for layer in layers:
            load[anchor, resonator, layer] = handle.new_bool_var(f'L[q={anchor},r={resonator},l={layer}]')
    unload = {}
    for anchor, resonator in incidence:
        for layer in layers:
            unload[anchor, resonator, layer] = handle.new_bool_var(f'U[q={anchor},r={resonator},l={layer}]')
    occupancy = {}
    for resonator in resonators:
        for layer in layers:
            occupancy[resonator, layer] = handle.new_bool_var(f'o[r={resonator},l={layer}]')
    state = {}
    for anchor in anchors:
        slots = state_slots[anchor]
        for boundary in boundaries:
            literals = []
            for slot in slots:
                name = 'local' if slot == LOCAL_SLOT else f'r{slot}'
                literal = handle.new_bool_var(f's[q={anchor},b={boundary},slot={name}]')
                state[anchor, boundary, slot] = literal
                literals.append(literal)
            handle.add_exactly_one(literals)
    local_anchor = {}
    for position, gate in enumerate(mediated):
        for anchor in operands[position]:
            for layer in layers:
                local_anchor[gate, anchor, layer] = handle.new_bool_var(f'aloc[g={gate},q={anchor},l={layer}]')
    layer_used = tuple((handle.new_bool_var(f'u[l={layer}]') for layer in layers))
    mediated_layer_used = tuple((handle.new_bool_var(f'utilde[l={layer}]') for layer in layers))
    for anchor in anchors:
        handle.add(state[anchor, 0, LOCAL_SLOT] == 1)
        handle.add(state[anchor, horizon, LOCAL_SLOT] == 1)
    for resonator in resonators:
        for boundary in boundaries:
            residents = [state[anchor, boundary, resonator] for anchor in anchors if (anchor, boundary, resonator) in state]
            if residents:
                handle.add_at_most_one(residents)
    for anchor, resonator in incidence:
        for layer in layers:
            here_local = state[anchor, layer, LOCAL_SLOT]
            next_local = state[anchor, layer + 1, LOCAL_SLOT]
            here_resident = state[anchor, layer, resonator]
            next_resident = state[anchor, layer + 1, resonator]
            load_event = load[anchor, resonator, layer]
            handle.add_implication(load_event, here_local)
            handle.add_implication(load_event, next_resident)
            handle.add_bool_or([load_event, here_local.negated(), next_resident.negated()])
            unload_event = unload[anchor, resonator, layer]
            handle.add_implication(unload_event, here_resident)
            handle.add_implication(unload_event, next_local)
            handle.add_bool_or([unload_event, here_resident.negated(), next_local.negated()])
    for anchor in anchors:
        slots = state_slots[anchor]
        if len(slots) < 2:
            continue
        compatible = slots[1:]
        for layer in layers:
            moves = [load[anchor, resonator, layer] for resonator in compatible] + [unload[anchor, resonator, layer] for resonator in compatible]
            for here in slots:
                for following in slots:
                    changed = 0 if here == following else 1
                    handle.add(sum(moves) == changed).only_enforce_if([state[anchor, layer, here], state[anchor, layer + 1, following]])
    for gate in gates:
        handle.add(sum((gate_layer[gate, layer] for layer in layers)) == 1)
    for predecessor, successor in context.instance.dag.deps:
        earlier = predecessor.value
        later = successor.value
        for layer in layers:
            handle.add_at_most_one([gate_layer[later, layer]] + [gate_layer[earlier, other] for other in layers if other >= layer])
    for position, gate in enumerate(mediated):
        for layer in layers:
            handle.add(sum((resolver[gate, resonator, layer] for resonator in resolvers[position])) == gate_layer[gate, layer])
    single_anchor = {}
    for gate in single:
        anchor, = tuple((value.value for value in precedence.support(_exact_model_RoutedGateId(gate))))
        single_anchor[gate] = anchor
        for layer in layers:
            handle.add_implication(gate_layer[gate, layer], state[anchor, layer, LOCAL_SLOT])
    for position, gate in enumerate(mediated):
        first, second = operands[position]
        for resonator in resolvers[position]:
            for layer in layers:
                chosen = resolver[gate, resonator, layer].negated()
                first_resident = state[first, layer, resonator]
                second_resident = state[second, layer, resonator]
                first_local = state[first, layer, LOCAL_SLOT]
                second_local = state[second, layer, LOCAL_SLOT]
                handle.add_bool_or([chosen, first_resident, second_resident])
                handle.add_bool_or([chosen, first_resident.negated(), second_local])
                handle.add_bool_or([chosen, second_resident.negated(), first_local])
    for position, gate in enumerate(mediated):
        for anchor in operands[position]:
            for layer in layers:
                indicator = local_anchor[gate, anchor, layer]
                executes = gate_layer[gate, layer]
                resides_locally = state[anchor, layer, LOCAL_SLOT]
                handle.add_implication(indicator, executes)
                handle.add_implication(indicator, resides_locally)
                handle.add_bool_or([indicator, executes.negated(), resides_locally.negated()])
    resonator_moves = {}
    for anchor, resonator in incidence:
        resonator_moves.setdefault(resonator, []).append(anchor)
    resonator_gates = {}
    for position, gate in enumerate(mediated):
        for resonator in resolvers[position]:
            resonator_gates.setdefault(resonator, []).append(gate)
    for resonator in resonators:
        for layer in layers:
            consumers = [load[anchor, resonator, layer] for anchor in resonator_moves.get(resonator, ())] + [unload[anchor, resonator, layer] for anchor in resonator_moves.get(resonator, ())] + [resolver[gate, resonator, layer] for gate in resonator_gates.get(resonator, ())]
            if consumers:
                handle.add_at_most_one(consumers)
    anchor_single_gates = {}
    for gate, anchor in single_anchor.items():
        anchor_single_gates.setdefault(anchor, []).append(gate)
    anchor_mediated_gates = {}
    for position, gate in enumerate(mediated):
        for anchor in operands[position]:
            anchor_mediated_gates.setdefault(anchor, []).append(gate)
    for anchor in anchors:
        compatible = state_slots[anchor][1:]
        for layer in layers:
            consumers = [load[anchor, resonator, layer] for resonator in compatible] + [unload[anchor, resonator, layer] for resonator in compatible] + [gate_layer[gate, layer] for gate in sorted(anchor_single_gates.get(anchor, ()))] + [local_anchor[gate, anchor, layer] for gate in sorted(anchor_mediated_gates.get(anchor, ()))]
            if consumers:
                handle.add_at_most_one(consumers)
    for resonator in resonators:
        for layer in layers:
            indicator = occupancy[resonator, layer]
            witnesses = []
            for anchor in resonator_moves.get(resonator, ()):
                witnesses.append(state[anchor, layer, resonator])
                witnesses.append(state[anchor, layer + 1, resonator])
            for witness in witnesses:
                handle.add_implication(witness, indicator)
            handle.add_bool_or([indicator.negated()] + witnesses)
    for layer in layers:
        indicator = layer_used[layer]
        witnesses = [gate_layer[gate, layer] for gate in gates]
        for anchor, resonator in incidence:
            witnesses.append(load[anchor, resonator, layer])
            witnesses.append(unload[anchor, resonator, layer])
        for witness in witnesses:
            handle.add_implication(witness, indicator)
        handle.add_bool_or([indicator.negated()] + witnesses)
    for layer in layers:
        indicator = mediated_layer_used[layer]
        witnesses = [gate_layer[gate, layer] for gate in mediated]
        for anchor, resonator in incidence:
            witnesses.append(load[anchor, resonator, layer])
            witnesses.append(unload[anchor, resonator, layer])
        for witness in witnesses:
            handle.add_implication(witness, indicator)
        handle.add_bool_or([indicator.negated()] + witnesses)
    return ExactModel(handle=handle, horizon=horizon, gates=gates, mediated=mediated, single=single, anchors=anchors, resonators=resonators, incidence=incidence, resolvers=resolvers, operands=operands, state_slots=state_slots, _gate_layer=MappingProxyType(gate_layer), _resolver=MappingProxyType(resolver), _load=MappingProxyType(load), _unload=MappingProxyType(unload), _occupancy=MappingProxyType(occupancy), _state=MappingProxyType(state), _local_anchor=MappingProxyType(local_anchor), _layer_used=layer_used, _mediated_layer_used=mediated_layer_used)


from mrdc.errors import StructuralValidationError as _exact_witness_StructuralValidationError
_exact_witness_ExactModel = ExactModel
from mrdc.model_instance import (
    PhysicalQubitId as _exact_witness_PhysicalQubitId,
    ResonatorId as _exact_witness_ResonatorId,
    RoutedGateId as _exact_witness_RoutedGateId,
)
from mrdc.model_instance import (
    GateOp as _exact_witness_GateOp,
    Layer as _exact_witness_Layer,
    Load as _exact_witness_Load,
    Schedule as _exact_witness_Schedule,
    Unload as _exact_witness_Unload,
)


def _exact_witness__sve(rule_id, detail):
    return _exact_witness_StructuralValidationError(type_name='reconstruct', rule_id=rule_id, detail=detail)


def _exact_witness__checked_assignment(model, assignment):
    """Validate the plain integer assignment against the model before constructing any schedule operation."""
    if isinstance(assignment, (str, bytes)) or not isinstance(assignment, (tuple, list)):
        raise _exact_witness__sve('M7-BIND-TYPE', f"assignment must be the backend's plain-integer tuple, not {type(assignment).__name__}")
    values = tuple(assignment)
    for position, value in enumerate(values):
        if isinstance(value, bool) or not isinstance(value, int):
            raise _exact_witness__sve('M7-BIND-TYPE', f'assignment[{position}] must be a strict int, not {type(value).__name__}')
        if value not in (0, 1):
            raise _exact_witness__sve('M7-BIND-TYPE', f'assignment[{position}] = {value} is outside the Boolean domain of every M7 variable')
    expected = model.generated_counts().total
    if len(values) != expected:
        raise _exact_witness__sve('M7-INTERNAL-ASSIGNMENT-INCOMPLETE', f"assignment carries {len(values)} values for a model of {expected} variables; one value per model variable is the backend's contract, and a missing value is never read as zero")
    return values


def reconstruct(model, assignment):
    """Map one indexed integer assignment to exactly T layers, retaining empty layers and Layer's ordering."""
    if not isinstance(model, _exact_witness_ExactModel):
        raise _exact_witness__sve('M7-BIND-TYPE', f'model must be the accepted ExactModel, not {type(model).__name__}; T3.0 reconstructs from a built model and never rebuilds one')
    values = _exact_witness__checked_assignment(model, assignment)

    def selected(variable):
        return values[variable.index] == 1
    layers = []
    for layer in range(model.horizon):
        operations = []
        for gate in model.gates:
            if selected(model.gate_layer(gate, layer)):
                operations.append(_exact_witness_GateOp(_exact_witness_RoutedGateId(gate)))
        for anchor, resonator in model.incidence:
            if selected(model.load(anchor, resonator, layer)):
                operations.append(_exact_witness_Load(_exact_witness_PhysicalQubitId(anchor), _exact_witness_ResonatorId(resonator)))
            if selected(model.unload(anchor, resonator, layer)):
                operations.append(_exact_witness_Unload(_exact_witness_PhysicalQubitId(anchor), _exact_witness_ResonatorId(resonator)))
        layers.append(_exact_witness_Layer(operations))
    return _exact_witness_Schedule(layers)
