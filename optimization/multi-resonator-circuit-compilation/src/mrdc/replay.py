from __future__ import annotations
M4_CODES = ('M4-V-MOVE-DOMAIN', 'M4-V-MOVE-INCIDENCE', 'M4-V-GATE-UNKNOWN', 'M4-V-MOVE-DOUBLE', 'M4-V-LOAD-NOT-LOCAL', 'M4-V-UNLOAD-MISMATCH', 'M4-V-CAPACITY', 'M4-V-TERMINAL-NOT-LOCAL', 'M4-V-EXEC-DUPLICATE', 'M4-V-EXEC-MISSING', 'M4-V-1Q-NOT-LOCAL', 'M4-V-CZ-BOTH-LOCAL', 'M4-V-CZ-BOTH-RESIDENT', 'M4-V-CZ-RESOLVER', 'M4-V-ANCHOR-EXCLUSION', 'M4-V-RESONATOR-EXCLUSION', 'M4-V-PRECEDENCE', 'M4-V-SERIALISATION', 'M4-V-SEPARATION', 'M4-V-RESOLVER-PRESCRIPTION', 'M4-V-DMED-IDENTITY')
from dataclasses import dataclass
from mrdc.errors import _sve as _replay_state_core__replay_context_sve
from mrdc.model_instance import (
    Architecture as _replay_state_core__replay_context_Architecture,
    ResonatorId as _replay_state_core__replay_context_ResonatorId,
    RoutedGateId as _replay_state_core__replay_context_RoutedGateId,
    Stage2Instance as _replay_state_core__replay_context_Stage2Instance,
)
Architecture = _replay_state_core__replay_context_Architecture
Stage2Instance = _replay_state_core__replay_context_Stage2Instance
from mrdc.compile import (
    PrecedenceView as _replay_state_core__replay_context_PrecedenceView,
    precedence_view as _replay_state_core__replay_context_precedence_view,
)
PrecedenceView = _replay_state_core__replay_context_PrecedenceView
from mrdc.topology import (
    TopologyView as _replay_state_core__replay_context_TopologyView,
    view as _replay_state_core__replay_context_view,
)
TopologyView = _replay_state_core__replay_context_TopologyView


@dataclass(frozen=True)
class Restrictions:
    """Caller-declared level restrictions to verify (thesis:775-782).

    ``serialised`` requests the F_ser check, ``separated`` the F_sep
    check, and ``resolver_prescription`` -- ``None`` or a tuple of
    ``(RoutedGateId, ResonatorId)`` pairs, canonically sorted by gate id
    -- the F_res(rho) check. Restrictions declare what T4 must verify;
    they never alter reconstruction or legality semantics (M4-D001).
    Every argument is explicit: there are no defaults, matching the
    explicitness discipline of the M4-D007 label. Deeply immutable; the
    prescription is a pair tuple, never a dict.
    """
    serialised: bool
    separated: bool
    resolver_prescription: tuple | None

    def __init__(self, serialised, separated, resolver_prescription):
        for name, value in (('serialised', serialised), ('separated', separated)):
            if type(value) is not bool:
                raise _replay_state_core__replay_context_sve('Restrictions', 'M4-BIND-TYPE', f'{name} must be an exact bool, not {type(value).__name__}')
        if resolver_prescription is None:
            canonical = None
        else:
            try:
                raw = tuple(resolver_prescription)
            except TypeError:
                raise _replay_state_core__replay_context_sve('Restrictions', 'M4-BIND-PRESCRIPTION', 'resolver_prescription must be None or an iterable of (RoutedGateId, ResonatorId) pairs') from None
            checked = []
            for entry in raw:
                if not (isinstance(entry, tuple) and len(entry) == 2):
                    raise _replay_state_core__replay_context_sve('Restrictions', 'M4-BIND-PRESCRIPTION', 'each prescription entry is a (RoutedGateId, ResonatorId) pair')
                gate_id, resonator = entry
                if not isinstance(gate_id, _replay_state_core__replay_context_RoutedGateId) or not isinstance(resonator, _replay_state_core__replay_context_ResonatorId):
                    raise _replay_state_core__replay_context_sve('Restrictions', 'M4-BIND-PRESCRIPTION', f'prescription pairs must be typed (RoutedGateId, ResonatorId) values, not ({type(gate_id).__name__}, {type(resonator).__name__})')
                checked.append((gate_id, resonator))
            checked.sort(key=lambda pair: pair[0].value)
            for i in range(1, len(checked)):
                if checked[i][0] == checked[i - 1][0]:
                    raise _replay_state_core__replay_context_sve('Restrictions', 'M4-BIND-PRESCRIPTION', f'gate {checked[i][0].value} is prescribed twice; a resolver prescription assigns one resolver per mediated gate')
            canonical = tuple(checked)
        object.__setattr__(self, 'serialised', serialised)
        object.__setattr__(self, 'separated', separated)
        object.__setattr__(self, 'resolver_prescription', canonical)


@dataclass(frozen=True)
class ReplayContext:
    """One bound (architecture, instance) pair plus M4-built derived views.

    Construction performs the single M4 binding check and builds the
    derived views through the frozen public M2/M3 constructors; it never
    touches a schedule. The four fields are the complete public surface.
    """
    architecture: Architecture
    instance: Stage2Instance
    topology_view: TopologyView
    precedence_view: PrecedenceView

    def __init__(self, architecture, instance):
        if not isinstance(architecture, _replay_state_core__replay_context_Architecture):
            raise _replay_state_core__replay_context_sve('ReplayContext', 'M4-BIND-TYPE', f'architecture must be an Architecture value, not {type(architecture).__name__}')
        if not isinstance(instance, _replay_state_core__replay_context_Stage2Instance):
            raise _replay_state_core__replay_context_sve('ReplayContext', 'M4-BIND-TYPE', f'instance must be a Stage2Instance value, not {type(instance).__name__}')
        supplied = architecture.content_hash()
        recorded = instance.architecture_hash
        if supplied != recorded:
            raise _replay_state_core__replay_context_sve('ReplayContext', 'M4-BIND-ARCH-HASH', f'the supplied architecture does not bind to the instance: architecture.content_hash() = {supplied} but instance.architecture_hash = {recorded} (M1-D006 instance identity is the (H_B, DAG-hash) pair)')
        topology = _replay_state_core__replay_context_view(architecture)
        precedence = _replay_state_core__replay_context_precedence_view(instance.dag, topology)
        object.__setattr__(self, 'architecture', architecture)
        object.__setattr__(self, 'instance', instance)
        object.__setattr__(self, 'topology_view', topology)
        object.__setattr__(self, 'precedence_view', precedence)


from mrdc.errors import _sve as _replay_state_core__replay_state_sve
from mrdc.model_instance import (
    PhysicalQubitId as _replay_state_core__replay_state_PhysicalQubitId,
    ResonatorId as _replay_state_core__replay_state_ResonatorId,
)
from mrdc.model_instance import (
    GateOp as _replay_state_core__replay_state_GateOp,
    Load as _replay_state_core__replay_state_Load,
    ResidencyInterval as _replay_state_core__replay_state_ResidencyInterval,
    Schedule as _replay_state_core__replay_state_Schedule,
)
_replay_state_core__replay_state_ReplayContext = ReplayContext
_replay_state_core__replay_state_M4_CODES = M4_CODES
_replay_state_core__replay_state_LOCAL = -1


def _replay_state_core__replay_state_is_printable_ascii(text):
    return all((32 <= ord(ch) <= 126 for ch in text))


@dataclass(frozen=True)
class ReplayViolation:
    """One reported semantic violation: (code, layer, detail).

    ``code`` is a member of the frozen ``M4_CODES`` vocabulary. ``layer``
    is the 0-based layer index of detection for operation-level rules,
    and the boundary index for ``M4-V-CAPACITY`` (boundary l+1 after
    layer l) and ``M4-V-TERMINAL-NOT-LOCAL`` (the terminal boundary T).
    ``detail`` is a deterministic printable-ASCII diagnostic; it never
    enters any canonical serialisation or hashed preimage.
    """
    code: str
    layer: int
    detail: str

    def __post_init__(self):
        if self.code not in _replay_state_core__replay_state_M4_CODES:
            raise _replay_state_core__replay_state_sve('ReplayViolation', 'M4-INTERNAL-VIOLATION-SHAPE', f'unknown violation code {self.code}; violation codes are the frozen M4_CODES vocabulary (M4-D002)')
        if type(self.layer) is not int or self.layer < 0:
            raise _replay_state_core__replay_state_sve('ReplayViolation', 'M4-INTERNAL-VIOLATION-SHAPE', 'layer must be a plain nonnegative int')
        if not isinstance(self.detail, str) or len(self.detail) == 0 or (not _replay_state_core__replay_state_is_printable_ascii(self.detail)):
            raise _replay_state_core__replay_state_sve('ReplayViolation', 'M4-INTERNAL-VIOLATION-SHAPE', 'detail must be a nonempty printable-ASCII string')


@dataclass(frozen=True)
class StateReconstruction:
    """State/MOVE evidence from reconstruct, with tiers W/S/I.
    
    states[q][boundary] is None for local or a ResonatorId for resident; the full
    rectangle exists exactly under S. Violations retain detection order. Closed
    intervals retain close order until the report applies its canonical key.
    move_count is the raw MOVE count; 2*len(intervals)==move_count requires I.
    """
    states: tuple | None
    violations: tuple
    tier_w: bool
    tier_s: bool
    tier_i: bool
    intervals: tuple
    move_count: int


def reconstruct(context, schedule):
    """Reconstruct boundary states and MOVE legality for one schedule.

    Single forward sweep realising E.3/E.5/E.8/E.10/E.11 of the frozen M4
    plan; returns a ``StateReconstruction`` for every supplied schedule,
    legal or not -- raising is confined to wrong input types here and to
    the premise-gated internal invariants (M4-D005).
    """
    if not isinstance(context, _replay_state_core__replay_state_ReplayContext):
        raise _replay_state_core__replay_state_sve('reconstruct', 'M4-BIND-TYPE', f'context must be a ReplayContext value, not {type(context).__name__}')
    if not isinstance(schedule, _replay_state_core__replay_state_Schedule):
        raise _replay_state_core__replay_state_sve('reconstruct', 'M4-BIND-TYPE', f'schedule must be the M1 Schedule value, not {type(schedule).__name__}')
    topology = context.topology_view
    n_qubits = topology.n_qubits
    n_resonators = topology.n_resonators
    n_gates = len(context.instance.dag.gates)
    compat_sets = tuple((frozenset((resonator.value for resonator in topology.compat(_replay_state_core__replay_state_PhysicalQubitId(index)))) for index in range(n_qubits)))
    layers = schedule.layers
    horizon = len(layers)
    state = [_replay_state_core__replay_state_LOCAL] * n_qubits
    defined = [True] * n_qubits
    open_layer = [None] * n_qubits
    columns = [tuple(state)]
    violations = []
    intervals = []
    move_count = 0
    tier_w = True
    s_broken = False
    for index, layer in enumerate(layers):
        moves = {}
        for operation in layer.operations:
            if isinstance(operation, _replay_state_core__replay_state_GateOp):
                gate_value = operation.gate_id.value
                if gate_value >= n_gates:
                    tier_w = False
                    violations.append(ReplayViolation('M4-V-GATE-UNKNOWN', index, f'gate id {gate_value} outside the declared gate domain of {n_gates} gates'))
                continue
            move_count += 1
            anchor = operation.qubit.value
            resonator = operation.resonator.value
            if anchor >= n_qubits or resonator >= n_resonators:
                tier_w = False
                violations.append(ReplayViolation('M4-V-MOVE-DOMAIN', index, f'MOVE pair ({anchor},{resonator}) outside the declared domains of {n_qubits} anchors and {n_resonators} resonators'))
                continue
            if resonator not in compat_sets[anchor]:
                tier_w = False
                defined[anchor] = False
                violations.append(ReplayViolation('M4-V-MOVE-INCIDENCE', index, f'MOVE pair ({anchor},{resonator}) is not in the incidence relation B'))
                continue
            moves.setdefault(anchor, []).append((isinstance(operation, _replay_state_core__replay_state_Load), resonator))
        for anchor in sorted(moves):
            entries = moves[anchor]
            if len(entries) > 1:
                s_broken = True
                defined[anchor] = False
                violations.append(ReplayViolation('M4-V-MOVE-DOUBLE', index, f'anchor {anchor} has {len(entries)} MOVE operations in one layer; eq:move-transition-completeness admits at most one'))
                continue
            if not defined[anchor]:
                continue
            is_load, resonator = entries[0]
            if is_load:
                if state[anchor] != _replay_state_core__replay_state_LOCAL:
                    s_broken = True
                    defined[anchor] = False
                    violations.append(ReplayViolation('M4-V-LOAD-NOT-LOCAL', index, f'load of anchor {anchor} into resonator {resonator} while its state is resident in resonator {state[anchor]}'))
                else:
                    state[anchor] = resonator
                    open_layer[anchor] = index
            elif state[anchor] != resonator:
                s_broken = True
                defined[anchor] = False
                location = 'local' if state[anchor] == _replay_state_core__replay_state_LOCAL else f'resident in resonator {state[anchor]}'
                violations.append(ReplayViolation('M4-V-UNLOAD-MISMATCH', index, f'unload of anchor {anchor} from resonator {resonator} while its state is {location}'))
            else:
                state[anchor] = _replay_state_core__replay_state_LOCAL
                intervals.append(_replay_state_core__replay_state_ResidencyInterval(_replay_state_core__replay_state_PhysicalQubitId(anchor), _replay_state_core__replay_state_ResonatorId(resonator), open_layer[anchor], index))
                open_layer[anchor] = None
        residents = {}
        for anchor in range(n_qubits):
            if defined[anchor] and state[anchor] != _replay_state_core__replay_state_LOCAL:
                residents.setdefault(state[anchor], []).append(anchor)
        for resonator in sorted(residents):
            anchors = residents[resonator]
            if len(anchors) > 1:
                joined = ','.join((str(a) for a in anchors))
                violations.append(ReplayViolation('M4-V-CAPACITY', index + 1, f'resonator {resonator} holds {len(anchors)} resident anchors ({joined}) at boundary {index + 1}; capacity is one (thesis:676-681)'))
        columns.append(tuple(state))
    tier_s = tier_w and (not s_broken)
    tier_i = tier_s
    if tier_s:
        for anchor in range(n_qubits):
            if state[anchor] != _replay_state_core__replay_state_LOCAL:
                tier_i = False
                violations.append(ReplayViolation('M4-V-TERMINAL-NOT-LOCAL', horizon, f'anchor {anchor} is resident in resonator {state[anchor]} at the terminal boundary {horizon}; s[q][T] must be local (thesis:676)'))
    if tier_s:
        for anchor in range(n_qubits):
            for boundary in range(horizon + 1):
                value = columns[boundary][anchor]
                if value != _replay_state_core__replay_state_LOCAL and value not in compat_sets[anchor]:
                    raise _replay_state_core__replay_state_sve('reconstruct', 'M4-INTERNAL-STATE-DOMAIN', f'state of anchor {anchor} at boundary {boundary} is resonator {value}, outside {{local}} union compat(q); the transition rules cannot produce this')
    if tier_i:
        if 2 * len(intervals) != move_count:
            raise _replay_state_core__replay_state_sve('reconstruct', 'M4-INTERNAL-INTERVAL-COUNT', f'{len(intervals)} closed intervals against {move_count} MOVE operations under tier I; m = 2*n_res (eq:nres-derived) cannot fail when every anchor is terminal-local')
    if tier_s:
        states = tuple((tuple((None if columns[boundary][anchor] == _replay_state_core__replay_state_LOCAL else _replay_state_core__replay_state_ResonatorId(columns[boundary][anchor]) for boundary in range(horizon + 1))) for anchor in range(n_qubits)))
    else:
        states = None
    return StateReconstruction(states=states, violations=tuple(violations), tier_w=tier_w, tier_s=tier_s, tier_i=tier_i, intervals=tuple(intervals), move_count=move_count)


from mrdc.errors import _sve as _replay_legality_sve
from mrdc.model_instance import (
    MediatedCZ as _replay_legality_MediatedCZ,
    PhysicalQubitId as _replay_legality_PhysicalQubitId,
    RoutedGateId as _replay_legality_RoutedGateId,
)
from mrdc.model_instance import GateOp as _replay_legality_GateOp, Schedule as _replay_legality_Schedule
_replay_legality_ReplayContext = ReplayContext
_replay_legality_ReplayViolation = ReplayViolation
_replay_legality_StateReconstruction = StateReconstruction


@dataclass(frozen=True)
class LegalityResult:
    """Legality findings, tiers X/U, and occurrence-indexed execution evidence.
    
    executions sorts (gate ID,layer); mediated_occurrences also stores derived
    resolver/local operand, including an out-of-R_g read whose membership fails
    separately. Gate-keyed layer_of/resolvers/local_operand project only uniquely
    executed gates. Findings follow layer/operation order, ascending resource IDs,
    then declared-gate multiplicities and canonical dependency edges.
    """
    resolvers: tuple
    layer_of: tuple
    local_operand: tuple
    executions: tuple
    mediated_occurrences: tuple
    violations: tuple
    tier_x: bool
    tier_u: bool


def check_legality(context, schedule, reconstruction):
    """Evaluate gate legality, exclusivity, precedence and exactly-once.

    Realises E.6/E.7/E.9 of the frozen M4 plan against the T1
    reconstruction of the same ``(context, schedule)`` pair, under the
    M4-D008 evidence unit; returns a ``LegalityResult`` for every
    supplied schedule, legal or not -- raising is confined to wrong input
    types and the premise-gated internal invariants (M4-D005). The caller
    supplies the same ``schedule`` from which ``reconstruction`` was
    computed; the pairing is the caller's contract exactly as it is for
    ``reconstruct``.
    """
    if not isinstance(context, _replay_legality_ReplayContext):
        raise _replay_legality_sve('check', 'M4-BIND-TYPE', f'context must be a ReplayContext value, not {type(context).__name__}')
    if not isinstance(schedule, _replay_legality_Schedule):
        raise _replay_legality_sve('check', 'M4-BIND-TYPE', f'schedule must be the M1 Schedule value, not {type(schedule).__name__}')
    if not isinstance(reconstruction, _replay_legality_StateReconstruction):
        raise _replay_legality_sve('check', 'M4-BIND-TYPE', f'reconstruction must be the T1 StateReconstruction value, not {type(reconstruction).__name__}')
    topology = context.topology_view
    n_qubits = topology.n_qubits
    n_resonators = topology.n_resonators
    compat_sets = tuple((frozenset((resonator.value for resonator in topology.compat(_replay_legality_PhysicalQubitId(index)))) for index in range(n_qubits)))
    gates = context.instance.dag.gates
    n_gates = len(gates)
    layers = schedule.layers
    horizon = len(layers)
    precedence = context.precedence_view
    states = reconstruction.states
    have_states = reconstruction.tier_s
    violations = []
    executions = []
    mediated_records = []
    mediated_occurrence_count = 0
    resolved_occurrence_count = 0
    for index, layer in enumerate(layers):
        anchor_move = {}
        anchor_gate = {}
        anchor_local = {}
        resonator_move = {}
        resonator_gate = {}
        for operation in layer.operations:
            if not isinstance(operation, _replay_legality_GateOp):
                anchor = operation.qubit.value
                resonator = operation.resonator.value
                if anchor >= n_qubits or resonator >= n_resonators:
                    continue
                if resonator not in compat_sets[anchor]:
                    continue
                anchor_move[anchor] = anchor_move.get(anchor, 0) + 1
                resonator_move[resonator] = resonator_move.get(resonator, 0) + 1
                continue
            gate_value = operation.gate_id.value
            if gate_value >= n_gates:
                continue
            executions.append((gate_value, index))
            kind = gates[gate_value].kind
            if isinstance(kind, _replay_legality_MediatedCZ):
                mediated_occurrence_count += 1
                if not have_states:
                    continue
                first, second = kind.anchors
                first_state = states[first.value][index]
                second_state = states[second.value][index]
                if first_state is None:
                    anchor_local[first.value] = anchor_local.get(first.value, 0) + 1
                if second_state is None:
                    anchor_local[second.value] = anchor_local.get(second.value, 0) + 1
                if first_state is None and second_state is None:
                    violations.append(_replay_legality_ReplayViolation('M4-V-CZ-BOTH-LOCAL', index, f'mediated gate {gate_value} on anchors ({first.value},{second.value}) has both operands local at boundary {index}; exactly one must be resident (thesis:704-710)'))
                elif first_state is not None and second_state is not None:
                    violations.append(_replay_legality_ReplayViolation('M4-V-CZ-BOTH-RESIDENT', index, f'mediated gate {gate_value} on anchors ({first.value},{second.value}) has both operands resident (resonators {first_state.value},{second_state.value}) at boundary {index}; exactly one must be local (thesis:704-710)'))
                else:
                    if first_state is not None:
                        read = first_state
                        local_anchor = second
                    else:
                        read = second_state
                        local_anchor = first
                    in_rg = read in precedence.resolver_set(_replay_legality_RoutedGateId(gate_value))
                    mediated_records.append((gate_value, index, read, local_anchor, in_rg))
                    if in_rg:
                        resolved_occurrence_count += 1
                        resonator_gate[read.value] = resonator_gate.get(read.value, 0) + 1
                    else:
                        violations.append(_replay_legality_ReplayViolation('M4-V-CZ-RESOLVER', index, f'mediated gate {gate_value} is resolved by resonator {read.value} read from its resident operand, but that resonator is not in R_g (thesis:704-710)'))
            else:
                anchor = kind.anchor
                anchor_gate[anchor.value] = anchor_gate.get(anchor.value, 0) + 1
                if have_states and states[anchor.value][index] is not None:
                    resident = states[anchor.value][index]
                    violations.append(_replay_legality_ReplayViolation('M4-V-1Q-NOT-LOCAL', index, f'single-qubit gate {gate_value} on anchor {anchor.value} while its state is resident in resonator {resident.value} (thesis:700-703)'))
        bound = '' if have_states else '; state-dependent mediated terms are unavailable, so this count is a proven lower bound'
        for anchor in sorted(set(anchor_move) | set(anchor_gate) | set(anchor_local)):
            moves = anchor_move.get(anchor, 0)
            others = anchor_gate.get(anchor, 0) + anchor_local.get(anchor, 0)
            total = moves + others
            if total <= 1:
                continue
            if moves > 1 and others == 0:
                continue
            violations.append(_replay_legality_ReplayViolation('M4-V-ANCHOR-EXCLUSION', index, f'anchor {anchor} is used {total} times in layer {index} (MOVE {moves}, single-qubit {anchor_gate.get(anchor, 0)}, mediated-local {anchor_local.get(anchor, 0)}); eq:anchor-layer-resource admits at most one{bound}'))
        for resonator in sorted(set(resonator_move) | set(resonator_gate)):
            moves = resonator_move.get(resonator, 0)
            resolved = resonator_gate.get(resonator, 0)
            total = moves + resolved
            if total > 1:
                violations.append(_replay_legality_ReplayViolation('M4-V-RESONATOR-EXCLUSION', index, f'resonator {resonator} is consumed {total} times in layer {index} (MOVE {moves}, mediated {resolved}); eq:res-layer-resource admits at most one (thesis:738){bound}'))
    occurrence_layers = {}
    for gate_value, index in executions:
        occurrence_layers.setdefault(gate_value, []).append(index)
    for gate_value in range(n_gates):
        occurrences = occurrence_layers.get(gate_value, ())
        if len(occurrences) == 0:
            violations.append(_replay_legality_ReplayViolation('M4-V-EXEC-MISSING', horizon, f'declared gate {gate_value} is executed in no layer; every routed gate executes exactly once (thesis:665-668)'))
        elif len(occurrences) > 1:
            joined = ','.join((str(value) for value in occurrences))
            violations.append(_replay_legality_ReplayViolation('M4-V-EXEC-DUPLICATE', occurrences[1], f'declared gate {gate_value} is executed in {len(occurrences)} layers ({joined}); every routed gate executes exactly once (thesis:665-668)'))
    for pred, succ in context.instance.dag.deps:
        pred_occurrences = occurrence_layers.get(pred.value, ())
        succ_occurrences = occurrence_layers.get(succ.value, ())
        if len(pred_occurrences) == 1 and len(succ_occurrences) == 1:
            pred_layer = pred_occurrences[0]
            succ_layer = succ_occurrences[0]
            if not pred_layer < succ_layer:
                violations.append(_replay_legality_ReplayViolation('M4-V-PRECEDENCE', succ_layer, f'direct edge ({pred.value} -> {succ.value}) is violated: layer({pred.value}) = {pred_layer} is not strictly before layer({succ.value}) = {succ_layer} (thesis:669, thesis:770)'))
    tier_x = reconstruction.tier_s and mediated_occurrence_count == resolved_occurrence_count
    executed_once = {gate_value for gate_value, occurrences in occurrence_layers.items() if len(occurrences) == 1}
    tier_u = reconstruction.tier_w and len(executed_once) == n_gates
    ordered_records = sorted(mediated_records, key=lambda entry: (entry[0], entry[1]))
    executions_out = tuple(((_replay_legality_RoutedGateId(gate_value), index) for gate_value, index in sorted(executions)))
    mediated_occurrences = tuple(((_replay_legality_RoutedGateId(gate_value), index, read, local_anchor) for gate_value, index, read, local_anchor, _in_rg in ordered_records))
    layer_of = tuple(((_replay_legality_RoutedGateId(gate_value), occurrence_layers[gate_value][0]) for gate_value in sorted(executed_once)))
    resolvers = tuple(((_replay_legality_RoutedGateId(gate_value), read) for gate_value, _index, read, _local, _in_rg in ordered_records if gate_value in executed_once))
    local_operand = tuple(((_replay_legality_RoutedGateId(gate_value), local_anchor) for gate_value, _index, _read, local_anchor, _in_rg in ordered_records if gate_value in executed_once))
    if tier_x:
        if len(mediated_records) != mediated_occurrence_count:
            raise _replay_legality_sve('check', 'M4-INTERNAL-RESOLVER-DOMAIN', f'{mediated_occurrence_count} executed mediated occurrences against {len(mediated_records)} pattern-valid reads under tier X; every executed mediated gate must have exactly one resident/local pattern (thesis:704-710)')
        for gate_value, _index, read, _local, _in_rg in mediated_records:
            if read not in precedence.resolver_set(_replay_legality_RoutedGateId(gate_value)):
                raise _replay_legality_sve('check', 'M4-INTERNAL-RESOLVER-DOMAIN', f'derived resolver {read.value} of mediated gate {gate_value} lies outside R_g under tier X (thesis:704-710)')
    if tier_u:
        if len(layer_of) != n_gates:
            raise _replay_legality_sve('check', 'M4-INTERNAL-EXEC-UNIQUE', f'layer_of carries {len(layer_of)} entries for {n_gates} declared gates under tier U; exactly-once execution makes it total (thesis:665-668)')
    return LegalityResult(resolvers=resolvers, layer_of=layer_of, local_operand=local_operand, executions=executions_out, mediated_occurrences=mediated_occurrences, violations=tuple(violations), tier_x=tier_x, tier_u=tier_u)


from mrdc.errors import _sve as _replay_derive_sve
from mrdc.model_instance import (
    MediatedCZ as _replay_derive_MediatedCZ,
    Original as _replay_derive_Original,
    PhysicalQubitId as _replay_derive_PhysicalQubitId,
    ResonatorId as _replay_derive_ResonatorId,
)
from mrdc.model_instance import GateOp as _replay_derive_GateOp, Schedule as _replay_derive_Schedule
_replay_derive_ReplayContext = ReplayContext
_replay_derive_LegalityResult = LegalityResult
_replay_derive_StateReconstruction = StateReconstruction
_replay_derive_RESONATOR_EXCLUSION = 'M4-V-RESONATOR-EXCLUSION'


@dataclass(frozen=True)
class Quantities:
    """Exact derived quantities with individual availability flags.
    
    Unavailable fields are None. Per-layer occupancy/utilisation tuples sort IDs;
    serving pairs sort gate IDs. Provenance counts are (n_orig,n_sw,n_mix,n_empty).
    r_used and its cardinality share one flag. Metric order is
    m,D_all,D_med,p,E_hold,E_idle,R_used_count; VState wrapping is validator-owned.
    """
    m: int | None
    d_all: int | None
    d_med: int | None
    p: int | None
    e_hold: int | None
    e_idle: int | None
    r_used_count: int | None
    r_used: tuple | None
    occupancy: tuple | None
    utilisation: tuple | None
    serving: tuple | None
    provenance_counts: tuple | None
    m_available: bool
    d_all_available: bool
    d_med_available: bool
    p_available: bool
    e_hold_available: bool
    e_idle_available: bool
    r_used_available: bool
    occupancy_available: bool
    utilisation_available: bool
    serving_available: bool
    provenance_counts_available: bool


def quantities(context, schedule, reconstruction, legality):
    """Derive every schedule-derived quantity of sec. E.12, once each.

    Realises sec. E.12 of the frozen M4 plan against the T1
    reconstruction and the T2 legality result for the same
    ``(context, schedule)`` triple, under the M4-D001 availability
    lattice; returns a ``Quantities`` for every supplied schedule, legal
    or not -- raising is confined to wrong input types and the
    premise-gated internal invariants (M4-D005). The caller supplies the
    same ``schedule`` from which ``reconstruction`` and ``legality`` were
    computed; the pairing is the caller's contract exactly as it is for
    ``reconstruct`` and ``check``.
    """
    if not isinstance(context, _replay_derive_ReplayContext):
        raise _replay_derive_sve('quantities', 'M4-BIND-TYPE', f'context must be a ReplayContext value, not {type(context).__name__}')
    if not isinstance(schedule, _replay_derive_Schedule):
        raise _replay_derive_sve('quantities', 'M4-BIND-TYPE', f'schedule must be the M1 Schedule value, not {type(schedule).__name__}')
    if not isinstance(reconstruction, _replay_derive_StateReconstruction):
        raise _replay_derive_sve('quantities', 'M4-BIND-TYPE', f'reconstruction must be the T1 StateReconstruction value, not {type(reconstruction).__name__}')
    if not isinstance(legality, _replay_derive_LegalityResult):
        raise _replay_derive_sve('quantities', 'M4-BIND-TYPE', f'legality must be the T2 LegalityResult value, not {type(legality).__name__}')
    topology = context.topology_view
    precedence = context.precedence_view
    n_qubits = topology.n_qubits
    n_resonators = topology.n_resonators
    compat_sets = tuple((frozenset((resonator.value for resonator in topology.compat(_replay_derive_PhysicalQubitId(index)))) for index in range(n_qubits)))
    gates = context.instance.dag.gates
    n_gates = len(gates)
    layers = schedule.layers
    horizon = len(layers)
    tier_w = reconstruction.tier_w
    tier_s = reconstruction.tier_s
    tier_i = reconstruction.tier_i
    tier_x = legality.tier_x
    tier_u = legality.tier_u
    d_all_count = 0
    d_med_count = 0
    move_anchors_by_layer = []
    gate1_anchors_by_layer = []
    for layer in layers:
        any_operation = False
        any_mediated_or_move = False
        move_anchors = set()
        gate1_anchors = set()
        for operation in layer.operations:
            if isinstance(operation, _replay_derive_GateOp):
                gate_value = operation.gate_id.value
                if gate_value >= n_gates:
                    continue
                any_operation = True
                kind = gates[gate_value].kind
                if isinstance(kind, _replay_derive_MediatedCZ):
                    any_mediated_or_move = True
                else:
                    gate1_anchors.add(kind.anchor.value)
                continue
            anchor = operation.qubit.value
            resonator = operation.resonator.value
            if anchor >= n_qubits or resonator >= n_resonators:
                continue
            if resonator not in compat_sets[anchor]:
                continue
            any_operation = True
            any_mediated_or_move = True
            move_anchors.add(anchor)
        if any_operation:
            d_all_count += 1
        if any_mediated_or_move:
            d_med_count += 1
        move_anchors_by_layer.append(move_anchors)
        gate1_anchors_by_layer.append(gate1_anchors)
    m_available = tier_w
    m_value = reconstruction.move_count if m_available else None
    d_all_available = tier_w
    d_all_value = d_all_count if d_all_available else None
    d_med_available = tier_w
    d_med_value = d_med_count if d_med_available else None
    states = reconstruction.states
    occupancy_available = tier_s
    p_available = tier_s
    e_hold_available = tier_s
    e_idle_available = tier_s
    if tier_s:
        occupancy_value = []
        peak = 0
        for index in range(horizon):
            occupied = set()
            for anchor in range(n_qubits):
                start = states[anchor][index]
                end = states[anchor][index + 1]
                if start is not None:
                    occupied.add(start.value)
                if end is not None:
                    occupied.add(end.value)
            occupancy_value.append(tuple((_replay_derive_ResonatorId(value) for value in sorted(occupied))))
            if len(occupied) > peak:
                peak = len(occupied)
        occupancy_value = tuple(occupancy_value)
        p_value = peak
        e_hold_value = 0
        for anchor in range(n_qubits):
            for index in range(horizon):
                start = states[anchor][index]
                if start is not None and start == states[anchor][index + 1]:
                    e_hold_value += 1
        e_idle_value = e_hold_value - precedence.g2
    else:
        occupancy_value = None
        p_value = None
        e_hold_value = None
        e_idle_value = None
    utilisation_available = tier_s and tier_x
    if utilisation_available:
        local_anchors_by_layer = [set() for _ in range(horizon)]
        for _gate_id, index, _read, local_anchor in legality.mediated_occurrences:
            local_anchors_by_layer[index].add(local_anchor.value)
        utilisation_value = tuple((tuple((_replay_derive_PhysicalQubitId(value) for value in sorted(move_anchors_by_layer[index] | gate1_anchors_by_layer[index] | local_anchors_by_layer[index]))) for index in range(horizon)))
    else:
        utilisation_value = None
    derived_available = tier_i and tier_x and tier_u
    serving_available = derived_available
    provenance_counts_available = derived_available
    r_used_available = derived_available
    if derived_available:
        intervals = reconstruction.intervals
        exclusivity_passed = not any((violation.code == _replay_derive_RESONATOR_EXCLUSION for violation in legality.violations))
        served_gates = {position: [] for position in range(len(intervals))}
        serving_entries = []
        for gate_id, index, read, local_anchor in legality.mediated_occurrences:
            anchors = gates[gate_id.value].kind.anchors
            resident = anchors[1] if anchors[0] == local_anchor else anchors[0]
            candidates = [position for position, interval in enumerate(intervals) if interval.qubit == resident and interval.resonator == read and (interval.load_layer < index < interval.unload_layer)]
            if exclusivity_passed and len(candidates) != 1:
                raise _replay_derive_sve('quantities', 'M4-INTERNAL-SERVING-UNIQUE', f'mediated gate {gate_id.value} executed in layer {index} has {len(candidates)} serving intervals under tiers I, X and U with resonator exclusivity satisfied; thesis:758 admits exactly one')
            for position in candidates:
                served_gates[position].append(gate_id)
                serving_entries.append((gate_id, intervals[position]))
        serving_value = tuple(sorted(serving_entries, key=lambda entry: entry[0].value))
        n_orig = 0
        n_sw = 0
        n_mix = 0
        n_empty = 0
        used = set()
        for position, interval in enumerate(intervals):
            gate_ids = served_gates[position]
            if len(gate_ids) == 0:
                n_empty += 1
                continue
            used.add(interval.resonator.value)
            has_original = any((isinstance(gates[gate_id.value].provenance, _replay_derive_Original) for gate_id in gate_ids))
            has_swap = any((not isinstance(gates[gate_id.value].provenance, _replay_derive_Original) for gate_id in gate_ids))
            if has_original and has_swap:
                n_mix += 1
            elif has_original:
                n_orig += 1
            else:
                n_sw += 1
        provenance_counts_value = (n_orig, n_sw, n_mix, n_empty)
        r_used_value = tuple((_replay_derive_ResonatorId(value) for value in sorted(used)))
        r_used_count_value = len(r_used_value)
        route = frozenset((resonator.value for resonator in precedence.r_route()))
        for resonator in r_used_value:
            if resonator.value not in route:
                raise _replay_derive_sve('quantities', 'M4-INTERNAL-RUSED-SUBSET', f'resonator {resonator.value} carries a served interval but is outside R_route under tiers I, X and U; thesis:1116 asserts R_used subset R_route')
        if n_orig + n_sw + n_mix + n_empty != len(intervals):
            raise _replay_derive_sve('quantities', 'M4-INTERNAL-PROVENANCE-SUM', f'provenance classes sum to {n_orig + n_sw + n_mix + n_empty} against {len(intervals)} residency intervals under tiers I, X and U; eq:provenance partitions n_res exactly')
    else:
        serving_value = None
        provenance_counts_value = None
        r_used_value = None
        r_used_count_value = None
    if tier_w:
        if not d_med_count <= d_all_count <= horizon:
            raise _replay_derive_sve('quantities', 'M4-INTERNAL-DEPTH-ORDER', f'D_med = {d_med_count}, D_all = {d_all_count}, T = {horizon} under tier W; the mediated indicator implies the all-operation indicator and both count layers')
    return Quantities(m=m_value, d_all=d_all_value, d_med=d_med_value, p=p_value, e_hold=e_hold_value, e_idle=e_idle_value, r_used_count=r_used_count_value, r_used=r_used_value, occupancy=occupancy_value, utilisation=utilisation_value, serving=serving_value, provenance_counts=provenance_counts_value, m_available=m_available, d_all_available=d_all_available, d_med_available=d_med_available, p_available=p_available, e_hold_available=e_hold_available, e_idle_available=e_idle_available, r_used_available=r_used_available, occupancy_available=occupancy_available, utilisation_available=utilisation_available, serving_available=serving_available, provenance_counts_available=provenance_counts_available)


from mrdc.errors import _sve as _replay_restrictions_sve
_replay_restrictions_ReplayContext = ReplayContext
_replay_restrictions_Restrictions = Restrictions
_replay_restrictions_Quantities = Quantities
_replay_restrictions_LegalityResult = LegalityResult
OUTCOME_PASS = 'pass'
OUTCOME_FAIL = 'fail'
OUTCOME_NOT_APPLICABLE = 'not_applicable'
RESTRICTION_CODES = ('M4-V-SERIALISATION', 'M4-V-SEPARATION', 'M4-V-RESOLVER-PRESCRIPTION', 'M4-V-DMED-IDENTITY')


def _replay_restrictions_serialisation(quantities_result, restrictions):
    """F_ser: sum_r o_{r,l} <= 1 in every layer (thesis:778)."""
    if not restrictions.serialised:
        return OUTCOME_NOT_APPLICABLE
    if not quantities_result.occupancy_available:
        return OUTCOME_NOT_APPLICABLE
    for occupied in quantities_result.occupancy:
        if len(occupied) > 1:
            return OUTCOME_FAIL
    return OUTCOME_PASS


def _replay_restrictions_separation(context, quantities_result, restrictions):
    """F_sep: intersecting-cell resonators are never co-occupied
    (thesis:779). Distinct resonators with DISJOINT cells may be
    occupied in the same layer -- F_ser subset F_sep is strict."""
    if not restrictions.separated:
        return OUTCOME_NOT_APPLICABLE
    if not quantities_result.occupancy_available:
        return OUTCOME_NOT_APPLICABLE
    topology = context.topology_view
    cells = {}
    for occupied in quantities_result.occupancy:
        for position in range(len(occupied)):
            for other in range(position + 1, len(occupied)):
                first = occupied[position]
                second = occupied[other]
                for resonator in (first, second):
                    if resonator.value not in cells:
                        cells[resonator.value] = frozenset((anchor.value for anchor in topology.cell(resonator)))
                if cells[first.value] & cells[second.value]:
                    return OUTCOME_FAIL
    return OUTCOME_PASS


def _replay_restrictions_resolver_prescription(context, legality, restrictions):
    """F_res(rho): every mediated gate uses the prescribed resolver
    (thesis:780). The compared value is the T2 occurrence READ, never a
    resolver accepted as data and never inferred from |R_g| = 1."""
    prescription = restrictions.resolver_prescription
    if prescription is None:
        return OUTCOME_NOT_APPLICABLE
    if not legality.tier_x:
        return OUTCOME_NOT_APPLICABLE
    prescribed = {gate_id.value: resonator.value for gate_id, resonator in prescription}
    observed = set()
    violated = False
    for gate_id, _index, read, _local_anchor in legality.mediated_occurrences:
        observed.add(gate_id.value)
        if read.value != prescribed[gate_id.value]:
            violated = True
    if violated:
        return OUTCOME_FAIL
    declared = {gate_id.value for gate_id in context.precedence_view.mediated_gates()}
    if declared - observed:
        return OUTCOME_NOT_APPLICABLE
    return OUTCOME_PASS


def _replay_restrictions_dmed_identity(context, quantities_result, serialisation_outcome, core_clean):
    """The M4-D004 four-case table, as corrected by M4-D004 Amendment 1.

    ``core_clean`` is the caller-established second half of the theorem's
    premise: every core-feasibility code is ``pass``. Together with a
    ``pass`` ``F_ser`` check it is exactly ``sigma in F_ser``.
    """
    if serialisation_outcome != OUTCOME_PASS or not core_clean:
        return OUTCOME_NOT_APPLICABLE
    if quantities_result.d_med == context.precedence_view.g2 + quantities_result.m:
        return OUTCOME_PASS
    raise _replay_restrictions_sve('check', 'M4-INTERNAL-DMED-IDENTITY', f'D_med = {quantities_result.d_med} against g_2 + m = {context.precedence_view.g2} + {quantities_result.m} on a schedule established to lie in F_ser -- every core-feasibility code passes and the F_ser check passes; Prop. serial-depth (thesis:1179-1190) makes the identity hold on every schedule of F_ser')


def check_restrictions(context, quantities, legality, restrictions, *, core_clean):
    """Return ordered restriction-code outcomes for one paired replay result.
    
    context, quantities, and legality must describe the same schedule. core_clean
    is the caller's explicit all-core-checks-pass fact, not recomputed here.
    Undeclared restrictions are not_applicable. Wrong types and established-premise
    depth-identity contradictions raise; ordinary restriction violations report.
    """
    if not isinstance(context, _replay_restrictions_ReplayContext):
        raise _replay_restrictions_sve('check', 'M4-BIND-TYPE', f'context must be a ReplayContext value, not {type(context).__name__}')
    if not isinstance(quantities, _replay_restrictions_Quantities):
        raise _replay_restrictions_sve('check', 'M4-BIND-TYPE', f'quantities must be the T3 Quantities value, not {type(quantities).__name__}')
    if not isinstance(legality, _replay_restrictions_LegalityResult):
        raise _replay_restrictions_sve('check', 'M4-BIND-TYPE', f'legality must be the T2 LegalityResult value, not {type(legality).__name__}')
    if not isinstance(restrictions, _replay_restrictions_Restrictions):
        raise _replay_restrictions_sve('check', 'M4-BIND-TYPE', f'restrictions must be the M4 Restrictions value, not {type(restrictions).__name__}')
    if type(core_clean) is not bool:
        raise _replay_restrictions_sve('check', 'M4-BIND-TYPE', f'core_clean must be an exact bool stating whether every core-feasibility code passes, not {type(core_clean).__name__}')
    serialisation = _replay_restrictions_serialisation(quantities, restrictions)
    separation = _replay_restrictions_separation(context, quantities, restrictions)
    prescription = _replay_restrictions_resolver_prescription(context, legality, restrictions)
    identity = _replay_restrictions_dmed_identity(context, quantities, serialisation, core_clean)
    return ((RESTRICTION_CODES[0], serialisation), (RESTRICTION_CODES[1], separation), (RESTRICTION_CODES[2], prescription), (RESTRICTION_CODES[3], identity))


from mrdc.canonical import (
    CInt as _replay_validator_CInt,
    CMap as _replay_validator_CMap,
    CSeq as _replay_validator_CSeq,
    CStr as _replay_validator_CStr,
    vstate_incumbent_diag as _replay_validator_vstate_incumbent_diag,
    vstate_unavail as _replay_validator_vstate_unavail,
    vstate_val as _replay_validator_vstate_val,
)
from mrdc.errors import _sve as _replay_validator__sve
from mrdc.model_instance import (
    ReplayReport as _replay_validator_ReplayReport,
    check_fail as _replay_validator_check_fail,
    check_not_applicable as _replay_validator_check_not_applicable,
    check_pass as _replay_validator_check_pass,
    intervals_value as _replay_validator_intervals_value,
    occupancy_value as _replay_validator_occupancy_value,
    qubit_utilisation_value as _replay_validator_qubit_utilisation_value,
    serving_value as _replay_validator_serving_value,
    state_local as _replay_validator_state_local,
    state_resident as _replay_validator_state_resident,
    verdict_invalid as _replay_validator_verdict_invalid,
    verdict_valid as _replay_validator_verdict_valid,
)
from mrdc.model_instance import Schedule as _replay_validator_Schedule
_replay_validator_ReplayContext = ReplayContext
_replay_validator_Restrictions = Restrictions
_replay_validator_derive_quantities = quantities
_replay_validator_check_legality = check_legality
_replay_validator_OUTCOME_FAIL = OUTCOME_FAIL
_replay_validator_OUTCOME_NOT_APPLICABLE = OUTCOME_NOT_APPLICABLE
_replay_validator_OUTCOME_PASS = OUTCOME_PASS
_replay_validator_RESTRICTION_CODES = RESTRICTION_CODES
_replay_validator_check_restrictions = check_restrictions
_replay_validator_reconstruct = reconstruct
_replay_validator_M4_CODES = M4_CODES
METRIC_LABEL_CERTIFIED = 'certified'
METRIC_LABEL_INCUMBENT = 'incumbent'
METRIC_LABELS = (METRIC_LABEL_CERTIFIED, METRIC_LABEL_INCUMBENT)
_replay_validator__CORE_CODES = tuple((code for code in _replay_validator_M4_CODES if code not in _replay_validator_RESTRICTION_CODES))
_replay_validator__ALWAYS_DECIDABLE = frozenset({'M4-V-MOVE-DOMAIN', 'M4-V-GATE-UNKNOWN', 'M4-V-MOVE-DOUBLE', 'M4-V-EXEC-DUPLICATE', 'M4-V-EXEC-MISSING', 'M4-V-ANCHOR-EXCLUSION', 'M4-V-RESONATOR-EXCLUSION'})
_replay_validator__STATE_DEPENDENT = frozenset({'M4-V-LOAD-NOT-LOCAL', 'M4-V-UNLOAD-MISMATCH', 'M4-V-CAPACITY', 'M4-V-TERMINAL-NOT-LOCAL', 'M4-V-1Q-NOT-LOCAL', 'M4-V-CZ-BOTH-LOCAL', 'M4-V-CZ-BOTH-RESIDENT', 'M4-V-CZ-RESOLVER'})
_replay_validator__INCIDENCE = 'M4-V-MOVE-INCIDENCE'
_replay_validator__PRECEDENCE = 'M4-V-PRECEDENCE'
_replay_validator__MOVE_DOMAIN = 'M4-V-MOVE-DOMAIN'


def _replay_validator__validate_prescription(context, restrictions):
    """Refuse an A1 resolver prescription that is not an admissible
    ``rho: G_2 -> R`` for this instance (thesis:775-782).

    Totality over ``G_2`` and ``rho(g) in R_g`` are properties of the
    REQUEST, not of the schedule, so they raise rather than report
    (M4-D005). ``R_g`` is read from the frozen ``PrecedenceView``; the
    intersection is never reimplemented (M2 contract A4).
    """
    prescription = restrictions.resolver_prescription
    if prescription is None:
        return
    precedence = context.precedence_view
    declared = {gate_id.value for gate_id in precedence.mediated_gates()}
    prescribed = set()
    for gate_id, resonator in prescription:
        if gate_id.value not in declared:
            raise _replay_validator__sve('replay', 'M4-BIND-PRESCRIPTION', f'gate {gate_id.value} is prescribed a resolver but is not a declared mediated gate of this instance; a resolver prescription is a total map on G_2 (thesis:775-782)')
        if resonator not in precedence.resolver_set(gate_id):
            raise _replay_validator__sve('replay', 'M4-BIND-PRESCRIPTION', f'prescribed resolver {resonator.value} for mediated gate {gate_id.value} is outside R_g; every admissible prescription satisfies rho(g) in R_g (thesis:775-782)')
        prescribed.add(gate_id.value)
    missing = declared - prescribed
    if missing:
        joined = ','.join((str(value) for value in sorted(missing)))
        raise _replay_validator__sve('replay', 'M4-BIND-PRESCRIPTION', f'mediated gates ({joined}) carry no prescribed resolver; a resolver prescription is total over G_2 (thesis:775-782)')


def _replay_validator__precedence_evidence_complete(context, legality):
    """Whether every direct edge of ``dag.deps`` was decidable.

    An edge is decidable exactly when both declared endpoints have one
    unambiguous execution layer, because thesis:667's "the layer of g"
    presupposes exactly-once (M4-D008 clause 5). The execution
    multiplicities are CONSUMED from the T2 occurrence evidence; nothing
    is re-derived from the schedule.
    """
    counts = {}
    for gate_id, _index in legality.executions:
        counts[gate_id.value] = counts.get(gate_id.value, 0) + 1
    for pred, succ in context.instance.dag.deps:
        if counts.get(pred.value, 0) != 1 or counts.get(succ.value, 0) != 1:
            return False
    return True


def _replay_validator__core_outcomes(context, reconstruction, legality):
    """Map every core semantic-rule code to pass / fail / not_applicable.

    ``fail`` iff at least one violation instance of that code was proven
    and reported by the checkpoint that owns it; otherwise ``pass`` iff
    every instance of the family was decided on available evidence, and
    ``not_applicable`` iff some instance's evidence was unavailable
    (M4-D001, M4-D008, M4-D010).
    """
    reported = {violation.code for violation in reconstruction.violations}
    reported |= {violation.code for violation in legality.violations}
    stray = reported - set(_replay_validator__CORE_CODES)
    if stray:
        joined = ','.join(sorted(stray))
        raise _replay_validator__sve('replay', 'M4-INTERNAL-CHECKS-TOTAL', f"T1/T2 reported the non-core codes ({joined}); the declared level restrictions are T4's and are never reported as violation instances (M4-D002)")
    tier_s = reconstruction.tier_s
    incidence_complete = _replay_validator__MOVE_DOMAIN not in reported
    precedence_complete = _replay_validator__precedence_evidence_complete(context, legality)
    outcomes = {}
    for code in _replay_validator__CORE_CODES:
        if code in reported:
            outcomes[code] = _replay_validator_OUTCOME_FAIL
            continue
        if code in _replay_validator__ALWAYS_DECIDABLE:
            complete = True
        elif code in _replay_validator__STATE_DEPENDENT:
            complete = tier_s
        elif code == _replay_validator__INCIDENCE:
            complete = incidence_complete
        elif code == _replay_validator__PRECEDENCE:
            complete = precedence_complete
        else:
            raise _replay_validator__sve('replay', 'M4-INTERNAL-CHECKS-TOTAL', f'core code {code} has no evidence premise; every member of M4_CODES must carry exactly one (M4-D001)')
        outcomes[code] = _replay_validator_OUTCOME_PASS if complete else _replay_validator_OUTCOME_NOT_APPLICABLE
    return outcomes


def _replay_validator__assemble_checks(core_outcomes, restriction_outcomes):
    """The total ordered ``(code, outcome)`` tuple over ``M4_CODES``."""
    merged = dict(core_outcomes)
    for code, outcome in restriction_outcomes:
        merged[code] = outcome
    if len(merged) != len(_replay_validator_M4_CODES) or any((code not in merged for code in _replay_validator_M4_CODES)):
        raise _replay_validator__sve('replay', 'M4-INTERNAL-CHECKS-TOTAL', f'the assembled checks carry {len(merged)} codes for {len(_replay_validator_M4_CODES)} frozen M4_CODES entries; checks is total over M4_CODES exactly once for every input (M4-D002)')
    return tuple(((code, merged[code]) for code in _replay_validator_M4_CODES))


def _replay_validator__derive_verdict(checks):
    """``valid`` iff no entry is ``fail``; else the failing codes in the
    frozen ``M4_CODES`` order (M4-D002). Derived from the map, never
    recomputed from the violations."""
    failing = tuple((code for code, outcome in checks if outcome == _replay_validator_OUTCOME_FAIL))
    if failing:
        return (_replay_validator_verdict_invalid(failing), False)
    return (_replay_validator_verdict_valid(), True)


_replay_validator__OUTCOME_BUILDERS = {_replay_validator_OUTCOME_PASS: _replay_validator_check_pass, _replay_validator_OUTCOME_FAIL: _replay_validator_check_fail, _replay_validator_OUTCOME_NOT_APPLICABLE: _replay_validator_check_not_applicable}


def _replay_validator__verify_assembly(checks_map, verdict):
    """Read the EMITTED objects back and re-check the two T4 assembly
    invariants against them, not against the intermediates they were
    built from.

    Input-independent by construction, so no supplied schedule can reach
    either raise; they guard T4's own wiring between the ``checks`` map
    and the verdict union (frozen plan T4 invariants; M4-D002).
    """
    keys = tuple((key.value for key, _value in checks_map.pairs))
    if keys != tuple(sorted(_replay_validator_M4_CODES)):
        raise _replay_validator__sve('replay', 'M4-INTERNAL-CHECKS-TOTAL', f'the emitted checks map carries {len(keys)} keys against the {len(_replay_validator_M4_CODES)} frozen M4_CODES entries; checks is total over M4_CODES exactly once for every input (M4-D002)')
    emitted = {key.value: value.tag for key, value in checks_map.pairs}
    failing = tuple((code for code in _replay_validator_M4_CODES if emitted[code] == _replay_validator_OUTCOME_FAIL))
    if failing:
        payload = tuple((item.value for item in verdict.payload.items)) if verdict.tag == 'invalid' else ()
        if verdict.tag != 'invalid' or payload != failing:
            raise _replay_validator__sve('replay', 'M4-INTERNAL-VERDICT-CHECKS', 'the emitted verdict does not carry exactly the failing codes in frozen M4_CODES order (M4-D002)')
    elif verdict.tag != 'valid':
        raise _replay_validator__sve('replay', 'M4-INTERNAL-VERDICT-CHECKS', 'the emitted verdict is invalid while no checks entry is fail; verdict == valid iff no checks entry is fail (M4-D002)')


def _replay_validator__metric(value, available, metric_label):
    """One ``metrics`` slot: ``unavail`` when M4-D001 withholds it, else
    ``val`` or ``incumbent_diag`` per the M4-D007 label."""
    if not available:
        return _replay_validator_vstate_unavail()
    payload = _replay_validator_CInt(value)
    if metric_label == METRIC_LABEL_INCUMBENT:
        return _replay_validator_vstate_incumbent_diag(payload)
    return _replay_validator_vstate_val(payload)


def _replay_validator__boundary_states_payload(states, horizon):
    """The dense M1-D009/M1-D020 array: ascending anchor id, then
    boundary ``0..T``; length exactly ``|Q| * (T + 1)``."""
    flat = []
    for column in states:
        for boundary in range(horizon + 1):
            location = column[boundary]
            flat.append(_replay_validator_state_local() if location is None else _replay_validator_state_resident(location))
    return _replay_validator_CSeq(flat)


def _replay_validator__report_fields(reconstruction, quantities_result, horizon, metric_label):
    """Every non-``verdict``/``checks`` field with its M4-D001 variant.

    The seven metric slots are the complete and exhaustive scope of the
    M4-D007 label; the six non-metric fields below carry ``val`` or
    ``unavail`` only, and never ``incumbent_diag``.
    """
    metrics = (_replay_validator__metric(quantities_result.m, quantities_result.m_available, metric_label), _replay_validator__metric(quantities_result.d_all, quantities_result.d_all_available, metric_label), _replay_validator__metric(quantities_result.d_med, quantities_result.d_med_available, metric_label), _replay_validator__metric(quantities_result.p, quantities_result.p_available, metric_label), _replay_validator__metric(quantities_result.e_hold, quantities_result.e_hold_available, metric_label), _replay_validator__metric(quantities_result.e_idle, quantities_result.e_idle_available, metric_label), _replay_validator__metric(quantities_result.r_used_count, quantities_result.r_used_available, metric_label))
    boundary_states = _replay_validator_vstate_val(_replay_validator__boundary_states_payload(reconstruction.states, horizon)) if reconstruction.tier_s else _replay_validator_vstate_unavail()
    intervals = _replay_validator_vstate_val(_replay_validator_intervals_value(reconstruction.intervals)) if reconstruction.tier_i else _replay_validator_vstate_unavail()
    serving = _replay_validator_vstate_val(_replay_validator_serving_value(quantities_result.serving)) if quantities_result.serving_available else _replay_validator_vstate_unavail()
    utilisation = _replay_validator_vstate_val(_replay_validator_qubit_utilisation_value(quantities_result.utilisation)) if quantities_result.utilisation_available else _replay_validator_vstate_unavail()
    occupancy = _replay_validator_vstate_val(_replay_validator_occupancy_value(quantities_result.occupancy)) if quantities_result.occupancy_available else _replay_validator_vstate_unavail()
    provenance = _replay_validator_vstate_val(_replay_validator_CSeq([_replay_validator_CInt(count) for count in quantities_result.provenance_counts])) if quantities_result.provenance_counts_available else _replay_validator_vstate_unavail()
    return (metrics, boundary_states, intervals, serving, utilisation, occupancy, provenance)


def replay(context, schedule, restrictions, *, metric_label):
    """Replay one supplied ``Schedule@1`` and return its ``ReplayReport``.

    ``metric_label`` is the explicit, non-defaulted M4-D007 caller
    declaration -- ``"certified"`` or ``"incumbent"`` -- and affects only
    the ``VState`` tag of the seven ``metrics`` slots.

    A structured ``ReplayReport@1`` is returned for every supplied
    schedule, valid or invalid. Raising is confined to the M4-D005 bright
    line: wrong Python types, the caller-binding refusals
    ``M4-BIND-METRIC-LABEL`` / ``M4-BIND-PRESCRIPTION``, the
    premise-gated ``M4-INTERNAL-*`` contradictions, and refusals
    propagated unchanged from M1/M2/M3.
    """
    if not isinstance(context, _replay_validator_ReplayContext):
        raise _replay_validator__sve('replay', 'M4-BIND-TYPE', f'context must be a ReplayContext value, not {type(context).__name__}')
    if not isinstance(schedule, _replay_validator_Schedule):
        raise _replay_validator__sve('replay', 'M4-BIND-TYPE', f'schedule must be the M1 Schedule value, not {type(schedule).__name__}')
    if not isinstance(restrictions, _replay_validator_Restrictions):
        raise _replay_validator__sve('replay', 'M4-BIND-TYPE', f'restrictions must be the M4 Restrictions value, not {type(restrictions).__name__}')
    if type(metric_label) is not str or metric_label not in METRIC_LABELS:
        raise _replay_validator__sve('replay', 'M4-BIND-METRIC-LABEL', f'metric_label is the explicit caller declaration {METRIC_LABEL_CERTIFIED!r} or {METRIC_LABEL_INCUMBENT!r} (M4-D007); it has no default and no third value')
    _replay_validator__validate_prescription(context, restrictions)
    reconstruction = _replay_validator_reconstruct(context, schedule)
    legality = _replay_validator_check_legality(context, schedule, reconstruction)
    quantities_result = _replay_validator_derive_quantities(context, schedule, reconstruction, legality)
    core_outcomes = _replay_validator__core_outcomes(context, reconstruction, legality)
    core_clean = all((outcome == _replay_validator_OUTCOME_PASS for outcome in core_outcomes.values()))
    restriction_outcomes = _replay_validator_check_restrictions(context, quantities_result, legality, restrictions, core_clean=core_clean)
    checks = _replay_validator__assemble_checks(core_outcomes, restriction_outcomes)
    verdict, is_valid = _replay_validator__derive_verdict(checks)
    checks_map = _replay_validator_CMap([(_replay_validator_CStr(code), _replay_validator__OUTCOME_BUILDERS[outcome]()) for code, outcome in checks])
    _replay_validator__verify_assembly(checks_map, verdict)
    if is_valid and quantities_result.e_idle is not None:
        if quantities_result.e_idle < 0:
            raise _replay_validator__sve('replay', 'M4-INTERNAL-EHOLD-BOUND', f'E_hold = {quantities_result.e_hold} is below g_2 = {context.precedence_view.g2} on a schedule whose verdict is valid; gate legality plus resonator exclusivity make the g_2 resident anchor-layer pairs pairwise distinct, so E_idle >= 0 (eq:Eidle, thesis:1067)')
    horizon = len(schedule.layers)
    metrics, boundary_states, intervals, serving, utilisation, occupancy, provenance = _replay_validator__report_fields(reconstruction, quantities_result, horizon, metric_label)
    return _replay_validator_ReplayReport(verdict, metrics, boundary_states, intervals, serving, utilisation, occupancy, provenance, checks_map)
