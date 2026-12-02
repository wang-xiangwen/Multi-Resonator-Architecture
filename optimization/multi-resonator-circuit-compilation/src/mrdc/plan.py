from __future__ import annotations
from mrdc.model_instance import ReplayReport
from types import MappingProxyType
EVENT_CLASS_RANKS = MappingProxyType({'unload': 0, 'load': 1, 'mediated_cz': 2, 'single_qubit': 3})
FALLBACK_GENERATOR_VALIDATION_FAILURE = 'fallback-generator-validation-failure'
M5A_CODES = ('M5-V-GATE-UNKNOWN', 'M5-V-GATE-DUPLICATE', 'M5-V-MOVE-DOMAIN', 'M5-V-MOVE-INCIDENCE', 'M5-V-STREAM-NOT-LINEAR-EXTENSION', 'M5-V-NO-FEASIBLE-LAYER')
from mrdc.errors import _sve as _plan_priority_sve
from mrdc.model_instance import MediatedCZ as _plan_priority_MediatedCZ
from mrdc.model_instance import (
    GateOp as _plan_priority_GateOp,
    Load as _plan_priority_Load,
    StreamEvent as _plan_priority_StreamEvent,
    Unload as _plan_priority_Unload,
)
_plan_priority_EVENT_CLASS_RANKS = EVENT_CLASS_RANKS
from mrdc.replay import ReplayContext as _plan_priority_ReplayContext
_plan_priority_PAD = 0


def _plan_priority_event_class_rank(context, op):
    """The frozen r25 class rank of one operation (M5-D004).

    Deliberately internal (Recorded context E.2). The mediated/1Q split is
    read only from ``Stage2Gate.kind``, never from the operation itself:
    ``GateOp`` carries a gate id and nothing else (M1-D007).
    """
    if isinstance(op, _plan_priority_Unload):
        return _plan_priority_EVENT_CLASS_RANKS['unload']
    if isinstance(op, _plan_priority_Load):
        return _plan_priority_EVENT_CLASS_RANKS['load']
    kind = context.instance.dag.gates[op.gate_id.value].kind
    if isinstance(kind, _plan_priority_MediatedCZ):
        return _plan_priority_EVENT_CLASS_RANKS['mediated_cz']
    return _plan_priority_EVENT_CLASS_RANKS['single_qubit']


def priority_key(context, event, stream_index):
    """Return (position,class_rank,qubit,resonator,gate_id,stream_index).
    
    Undefined ID slots pad zero: gates pad q/r, MOVEs pad gate_id. The caller's
    unique derived stream index is last. Pure integer-tuple comparison fixes order.
    Gate-domain membership is a precondition checked by the stream validator before
    any key is computed; this function does not mint a raised gate-domain refusal.
    """
    if not isinstance(context, _plan_priority_ReplayContext):
        raise _plan_priority_sve('priority_key', 'M5-BIND-TYPE', f'context must be the M4 ReplayContext binding, not {type(context).__name__} (M5-D003)')
    if not isinstance(event, _plan_priority_StreamEvent):
        raise _plan_priority_sve('priority_key', 'M5-BIND-TYPE', f'event must be a StreamEvent value, not {type(event).__name__}')
    if isinstance(stream_index, bool) or not isinstance(stream_index, int):
        raise _plan_priority_sve('priority_key', 'M5-BIND-TYPE', f'stream_index must be int, not {type(stream_index).__name__}')
    if stream_index < 0:
        raise _plan_priority_sve('priority_key', 'M5-BIND-TYPE', 'stream_index must be >= 0 (the M1-D007 derived 0-based stream index)')
    op = event.op
    rank = _plan_priority_event_class_rank(context, op)
    if isinstance(op, _plan_priority_GateOp):
        return (event.position, rank, _plan_priority_PAD, _plan_priority_PAD, op.gate_id.value, stream_index)
    return (event.position, rank, op.qubit.value, op.resonator.value, _plan_priority_PAD, stream_index)


from dataclasses import dataclass
from mrdc.errors import _sve as _plan_blocker_sve
from mrdc.model_instance import (
    MediatedCZ as _plan_blocker_MediatedCZ,
    PhysicalQubitId as _plan_blocker_PhysicalQubitId,
    ResonatorId as _plan_blocker_ResonatorId,
    RoutedGateId as _plan_blocker_RoutedGateId,
    SingleQubit as _plan_blocker_SingleQubit,
)
PhysicalQubitId = _plan_blocker_PhysicalQubitId
ResonatorId = _plan_blocker_ResonatorId
from mrdc.replay import ReplayContext as _plan_blocker_ReplayContext


def _plan_blocker_require_context(name, context):
    if not isinstance(context, _plan_blocker_ReplayContext):
        raise _plan_blocker_sve(name, 'M5-BIND-TYPE', f'context must be the M4 ReplayContext binding, not {type(context).__name__} (M5-D003)')


def _plan_blocker_require_pair(name, qubit, resonator):
    if not isinstance(qubit, _plan_blocker_PhysicalQubitId):
        raise _plan_blocker_sve(name, 'M5-BIND-TYPE', f'qubit must be PhysicalQubitId, not {type(qubit).__name__}')
    if not isinstance(resonator, _plan_blocker_ResonatorId):
        raise _plan_blocker_sve(name, 'M5-BIND-TYPE', f'resonator must be ResonatorId, not {type(resonator).__name__}')


def _plan_blocker_require_scan(name, after, executed):
    if isinstance(after, bool) or not isinstance(after, int):
        raise _plan_blocker_sve(name, 'M5-BIND-TYPE', f'after must be an exact int routed position, not {type(after).__name__}')
    if not isinstance(executed, frozenset):
        raise _plan_blocker_sve(name, 'M5-BIND-TYPE', f'executed must be a frozenset of int gate-id values, not {type(executed).__name__} (A-5.4)')


def _plan_blocker_require_h_base(name, h_base):
    """M5-D010 / G9: explicit, non-defaulted, exact non-negative int."""
    if isinstance(h_base, bool) or not isinstance(h_base, int):
        raise _plan_blocker_sve(name, 'M5-BIND-H-BASE', f'h_base must be an exact int, not {type(h_base).__name__} (M5-D010)')
    if h_base < 0:
        raise _plan_blocker_sve(name, 'M5-BIND-H-BASE', f'h_base must be >= 0, not {h_base} (M5-D010)')


def _plan_blocker_positioned_routed_order(context, executed):
    """Yield (routed position,gate ID,kind) for unexecuted routed gates.
    
    Only positional enumeration of emission_order defines routed positions.
    Executed gates are skipped for both blocker and reuse scans; an empty executed
    set requests the unfiltered frozen order. Gate IDs never substitute for positions.
    """
    gates = context.instance.dag.gates
    for position, gate_id in enumerate(context.precedence_view.emission_order()):
        if gate_id.value in executed:
            continue
        yield (position, gate_id, gates[gate_id.value].kind)


def _plan_blocker_resolvers_of(context, gate_id):
    """R_g, ascending, from the frozen M3 PrecedenceView (the authority)."""
    return context.precedence_view.resolver_set(gate_id)


def _plan_blocker_requires_release(context, gate_id, kind, qubit, resonator):
    """The three representable clauses of thesis:1318 (Recorded context A.2).

    Evaluated on one not-yet-executed routed gate. Returns True when that
    gate necessarily requires the residency ``(qubit, resonator)`` to be
    released before it can execute.
    """
    if isinstance(kind, _plan_blocker_SingleQubit):
        return kind.anchor == qubit
    if not isinstance(kind, _plan_blocker_MediatedCZ):
        return False
    anchors = kind.anchors
    resolvers = _plan_blocker_resolvers_of(context, gate_id)
    if qubit in anchors:
        return resonator not in resolvers
    return tuple(resolvers) == (resonator,)


def blocker_position(context, qubit, resonator, *, after, executed):
    """The routed position of the first not-yet-executed residency blocker.

    Scans the frozen routed order ``emission_order()`` strictly after the
    exclusive start ``after``, skipping already-executed gates entirely, and
    returns the **routed position** (the index into that order) of the first
    gate satisfying B1, B2 or B3 for the pair ``(qubit, resonator)``.
    Returns ``None`` when no such gate exists (A-5.1, A-5.2).

    **Not bounded by h_base** -- the ``h_base`` cap of thesis:1325 applies to
    the inspected mediated gates, never to this search.

    Already-executed gates are invisible: they cannot be returned, cannot
    fill a clause, and cannot stop the scan.
    """
    _plan_blocker_require_context('blocker_position', context)
    _plan_blocker_require_pair('blocker_position', qubit, resonator)
    _plan_blocker_require_scan('blocker_position', after, executed)
    for position, gate_id, kind in _plan_blocker_positioned_routed_order(context, executed):
        if position <= after:
            continue
        if _plan_blocker_requires_release(context, gate_id, kind, qubit, resonator):
            return position
    return None


def _plan_blocker_reuse_window(context, qubit, resonator, *, after, executed, h_base):
    """The inspected routed positions of thesis:1325 (internal, E.2).

    Strictly after ``after``, strictly before the first not-yet-executed
    blocker, at most ``h_base`` **not-yet-executed mediated** gates, in
    routed order. Executed gates are skipped entirely and single-qubit gates
    never occupy budget -- though a single-qubit gate on ``qubit`` is B1 and
    has already terminated the scan through the bound below.
    """
    stop = blocker_position(context, qubit, resonator, after=after, executed=executed)
    inspected = []
    for position, _gate_id, kind in _plan_blocker_positioned_routed_order(context, executed):
        if position <= after:
            continue
        if stop is not None and position >= stop:
            break
        if not isinstance(kind, _plan_blocker_MediatedCZ):
            continue
        if len(inspected) >= h_base:
            break
        inspected.append(position)
    return tuple(inspected)


def reuse_score(context, qubit, resonator, *, after, executed, h_base):
    """The thesis:1325 reuse score: an exact int in ``0 ... h_base``.

    "The reuse score is the number among those inspected gates that have q
    as one physical operand and satisfy ``r in R_{g'}``."

    Counts gates, not operands and not opportunities. Reads no residency
    state: the score is a pure function of future routed gates, and residency
    enters only the tie-break components of ``select_candidate``.
    """
    _plan_blocker_require_context('reuse_score', context)
    _plan_blocker_require_pair('reuse_score', qubit, resonator)
    _plan_blocker_require_scan('reuse_score', after, executed)
    _plan_blocker_require_h_base('reuse_score', h_base)
    window = _plan_blocker_reuse_window(context, qubit, resonator, after=after, executed=executed, h_base=h_base)
    score = 0
    for position, gate_id, kind in _plan_blocker_positioned_routed_order(context, executed):
        if position not in window:
            continue
        if qubit not in kind.anchors:
            continue
        if resonator in _plan_blocker_resolvers_of(context, gate_id):
            score += 1
    return score


@dataclass(frozen=True)
class Candidate:
    """One enumerated ``(resolver, moved endpoint)`` pair and its tie key.

    Frozen public shape, recorded act T6-A / A-5.5: exactly five fields, in
    this order, and no sixth. The blocker position and the window are
    derivation intermediates and are deliberately excluded.

    **No comparison protocol** (A-5.6): no ``__lt__``, no ``order=True``, no
    public ordering or rank field. ``select_candidate`` owns the chain.

    Carrying a resolver and a moved endpoint does not conflict with Recorded
    context A.1 or A-4: this is the selection object step 3 requires, and
    neither value ever reaches a report surface.
    """
    moved_endpoint: PhysicalQubitId
    resolver: ResonatorId
    reuse_score: int
    execution_legal: bool
    forced_unloads: int


def _plan_blocker_resident_resonator(residency, qubit):
    """The resonator ``qubit`` is resident in, or None if anchor-local.

    ``residency`` is the T5 ``open_pairs()`` representation (A-5.3): an
    ordered tuple of ``(anchor, resonator)`` pairs. It is scanned in the
    order given; no set or dict iteration takes place.
    """
    for anchor, resonator in residency:
        if anchor == qubit:
            return resonator
    return None


def _plan_blocker_occupant_of(residency, resonator):
    """The anchor occupying ``resonator``, or None if it is empty."""
    for anchor, held in residency:
        if held == resonator:
            return anchor
    return None


def _plan_blocker_execution_legal(residency, moved_endpoint, resolver, partner):
    """thesis:1325: "q is currently resident in r, the partner operand is
    anchor-local, and g can execute without any preparatory unload or load"."""
    if _plan_blocker_resident_resonator(residency, moved_endpoint) != resolver:
        return False
    return _plan_blocker_resident_resonator(residency, partner) is None


def _plan_blocker_forced_unloads(residency, moved_endpoint, resolver, partner):
    """The thesis:1326 preparation releases, counted AFTER de-duplication.

    The three clauses in their frozen order: (a) the moved endpoint resident
    in some other resonator; (b) the partner resident anywhere; (c) the
    target resonator occupied by a different anchor. Intervals are collected
    in that order and de-duplicated by identity, so the one overlapping
    configuration -- the partner resident in the target resonator, where (b)
    and (c) name the same interval -- counts once.

    T6 counts; it does not emit. Emission is thesis:1326, which is T7's.
    """
    releases = []
    held = _plan_blocker_resident_resonator(residency, moved_endpoint)
    if held is not None and held != resolver:
        releases.append((moved_endpoint, held))
    partner_held = _plan_blocker_resident_resonator(residency, partner)
    if partner_held is not None:
        releases.append((partner, partner_held))
    occupant = _plan_blocker_occupant_of(residency, resolver)
    if occupant is not None and occupant != moved_endpoint:
        releases.append((occupant, resolver))
    deduplicated = []
    for interval in releases:
        if interval not in deduplicated:
            deduplicated.append(interval)
    return len(deduplicated)


def _plan_blocker_selection_key(candidate):
    """The thesis:1325 tie chain, as one total integer/bool tuple.

    Higher reuse score first; an already execution-legal residency before a
    new load; fewer forced unloads; then **resonator id, then qubit id**,
    both ascending -- the opposite of thesis:1328's terminal-unload order
    (recorded act T6-C).
    """
    return (-candidate.reuse_score, not candidate.execution_legal, candidate.forced_unloads, candidate.resolver.value, candidate.moved_endpoint.value)


def select_candidate(context, gate_id, *, residency, executed, h_base):
    """Choose one ``(resolver, moved endpoint)`` pair for a mediated gate.

    thesis:1325: "enumerate every incidence-admissible pair (resolver
    ``r in R_g``, moved endpoint ``q in {u, v}``)". Since
    ``R_g = compat(u) & compat(v)`` by construction, every enumerated pair is
    incidence-admissible and no further filter applies.

    **Total** (A-5): ``R_g`` is non-empty upstream by ``M3-S1-GB-LOCALITY``,
    so the candidate set has at least two members and exactly one is
    returned. Never ``Optional``, never empty.

    A gate id outside the declared domain, or naming a single-qubit gate, is
    refused upstream and unchanged by the frozen M3 view (M5-D006).
    """
    _plan_blocker_require_context('select_candidate', context)
    if not isinstance(gate_id, _plan_blocker_RoutedGateId):
        raise _plan_blocker_sve('select_candidate', 'M5-BIND-TYPE', f'gate_id must be RoutedGateId, not {type(gate_id).__name__}')
    if not isinstance(residency, tuple):
        raise _plan_blocker_sve('select_candidate', 'M5-BIND-TYPE', f'residency must be the ordered (anchor, resonator) tuple, not {type(residency).__name__} (A-5.3)')
    if not isinstance(executed, frozenset):
        raise _plan_blocker_sve('select_candidate', 'M5-BIND-TYPE', f'executed must be a frozenset of int gate-id values, not {type(executed).__name__} (A-5.4)')
    _plan_blocker_require_h_base('select_candidate', h_base)
    resolvers = _plan_blocker_resolvers_of(context, gate_id)
    kind = context.instance.dag.gates[gate_id.value].kind
    after = None
    for position, entry, _kind in _plan_blocker_positioned_routed_order(context, frozenset()):
        if entry == gate_id:
            after = position
            break
    endpoints = sorted(kind.anchors, key=lambda anchor: anchor.value)
    candidates = []
    for resolver in resolvers:
        for index, moved_endpoint in enumerate(endpoints):
            partner = endpoints[1 - index]
            candidates.append(Candidate(moved_endpoint=moved_endpoint, resolver=resolver, reuse_score=reuse_score(context, moved_endpoint, resolver, after=after, executed=executed, h_base=h_base), execution_legal=_plan_blocker_execution_legal(residency, moved_endpoint, resolver, partner), forced_unloads=_plan_blocker_forced_unloads(residency, moved_endpoint, resolver, partner)))
    return min(candidates, key=_plan_blocker_selection_key)


from mrdc.errors import _sve as _plan_layerise_sve
from mrdc.model_instance import (
    MediatedCZ as _plan_layerise_MediatedCZ,
    PhysicalQubitId as _plan_layerise_PhysicalQubitId,
    RoutedGateId as _plan_layerise_RoutedGateId,
)
from mrdc.model_instance import (
    EventStream as _plan_layerise_EventStream,
    GateOp as _plan_layerise_GateOp,
    Layer as _plan_layerise_Layer,
    Load as _plan_layerise_Load,
    Schedule as _plan_layerise_Schedule,
    Unload as _plan_layerise_Unload,
)
_plan_layerise_priority_key = priority_key
_plan_layerise_M5A_CODES = M5A_CODES
from mrdc.replay import ReplayContext as _plan_layerise_ReplayContext
from mrdc.replay import (
    OUTCOME_FAIL as _plan_layerise_OUTCOME_FAIL,
    OUTCOME_NOT_APPLICABLE as _plan_layerise_OUTCOME_NOT_APPLICABLE,
    OUTCOME_PASS as _plan_layerise_OUTCOME_PASS,
)
_plan_layerise_LOCAL = -1


@dataclass(frozen=True)
class LayerPolicy:
    """Two independent placement conjuncts.
    
    occupancy_serialised is an explicit exact bool: True adds inclusive occupancy
    sum_r o[r,l]<=1, False leaves core concurrency. source_blocks defaults to None;
    otherwise its exact-int tuple aligns with stream.events by offset and adds the
    separate-block ordered-layer term. Neither conjunct replaces the other.
    """
    occupancy_serialised: bool
    source_blocks: object

    def __init__(self, occupancy_serialised, source_blocks=None):
        if type(occupancy_serialised) is not bool:
            raise _plan_layerise_sve('LayerPolicy', 'M5-BIND-TYPE', f'occupancy_serialised must be an exact bool with no default, not {type(occupancy_serialised).__name__} (M5-D005)')
        if source_blocks is not None:
            if type(source_blocks) is not tuple:
                raise _plan_layerise_sve('LayerPolicy', 'M5-BIND-TYPE', f'source_blocks must be None or a tuple, not {type(source_blocks).__name__} (M6-A2)')
            for offset, entry in enumerate(source_blocks):
                if type(entry) is not int:
                    raise _plan_layerise_sve('LayerPolicy', 'M5-BIND-TYPE', f'source_blocks entry {offset} must be an exact int, not {type(entry).__name__} (M6-A2)')
        object.__setattr__(self, 'occupancy_serialised', occupancy_serialised)
        object.__setattr__(self, 'source_blocks', source_blocks)


@dataclass(frozen=True)
class LayerisationOutcome:
    """One stream-rule outcome (code,state,detail), produced by layerise.
    
    States use the shared replay outcome vocabulary. detail is the deterministic
    first witness in detection order, empty unless fail, and is not hashed.
    Only Python types are validated here; sole-producer construction fixes membership.
    """
    code: str
    state: str
    detail: str

    def __post_init__(self):
        for name, value in (('code', self.code), ('state', self.state), ('detail', self.detail)):
            if type(value) is not str:
                raise _plan_layerise_sve('LayerisationOutcome', 'M5-BIND-TYPE', f'{name} must be str, not {type(value).__name__}')


@dataclass(frozen=True)
class LayerisationReport:
    """Ordered M5A_CODES outcomes and an emitted schedule or None.
    
    schedule is None iff some stream outcome fails; no partial schedule is returned.
    The report makes no validity claim: independent M4 replay owns that judgment.
    """
    schedule: object
    outcomes: tuple


def _plan_layerise_alternates(moves):
    """Check a layer-sorted anchor MOVE list from the initial local state.
    
    Loads/unloads alternate; each unload matches the preceding resonator and at
    most one MOVE occupies a layer. Inserting before existing MOVEs would break
    their trajectory; affected already-assigned gate prerequisites are rechecked.
    """
    expect_load = True
    held = None
    previous = -1
    for layer, is_load, resonator in moves:
        if layer == previous:
            return False
        previous = layer
        if is_load is not expect_load:
            return False
        if is_load:
            held = resonator
        elif resonator != held:
            return False
        expect_load = not expect_load
    return True


def _plan_layerise_state_at(moves, boundary):
    """``s[q][boundary]`` from one anchor's layer-sorted MOVE list."""
    value = _plan_layerise_LOCAL
    for layer, is_load, resonator in moves:
        if layer >= boundary:
            break
        value = resonator if is_load else _plan_layerise_LOCAL
    return value


def _plan_layerise_residency_extents(moves):
    """Inclusive occupancy extents of one anchor (thesis:734-737).

    ``o_{r,l} = 1 <=> exists q: s[q][l] = r or s[q][l+1] = r`` -- inclusive
    over both boundaries of the layer -- so a load at layer ``L`` and its
    unload at layer ``U`` occupy exactly the layers ``L..U``, mirroring
    ``replay/derive.py`` term for term. A residency still open carries
    ``None`` as its end and occupies every layer from ``L`` onwards, which
    is what makes the precondition independent of the horizon reached so
    far. Requires ``_alternates(moves)``.
    """
    extents = []
    start = None
    held = None
    for layer, is_load, resonator in moves:
        if is_load:
            start = layer
            held = resonator
        else:
            extents.append((held, start, layer))
            start = None
            held = None
    if start is not None:
        extents.append((held, start, None))
    return extents


def _plan_layerise_extents_meet(first, second):
    """Do two inclusive occupancy extents share a layer? ``None`` is open."""
    _, first_start, first_end = first
    _, second_start, second_end = second
    if first_end is not None and first_end < second_start:
        return False
    if second_end is not None and second_end < first_start:
        return False
    return True


class _plan_layerise_Partial:
    """Growing placement with only incrementally required preconditions.
    
    Core state/resource/gate predicates choose placement, not a schedule verdict.
    Optional serialised occupancy uses the same engine. A candidate block index
    activates partition checking; None leaves it inactive. Completeness, terminal
    restoration, validity, and metrics remain independent replay responsibilities.
    """

    def __init__(self, context, occupancy_serialised):
        self._gates = context.instance.dag.gates
        precedence = context.precedence_view
        self._resolvers = {}
        for index in range(len(self._gates)):
            if isinstance(self._gates[index].kind, _plan_layerise_MediatedCZ):
                self._resolvers[index] = frozenset((resonator.value for resonator in precedence.resolver_set(_plan_layerise_RoutedGateId(index))))
        self._serialised = occupancy_serialised
        self._origin = {}
        self._layers = []
        self._moves = {}
        self._anchor_gates = {}
        self._gate_layer = {}

    @property
    def horizon(self):
        return len(self._layers)

    def layer_of(self, gate_value):
        return self._gate_layer.get(gate_value)

    def _state(self, anchor, boundary):
        return _plan_layerise_state_at(self._moves.get(anchor, ()), boundary)

    def _gate_ok(self, gate_value, layer, state_of):
        """The state-location prerequisite of one gate at one layer.

        Mediated: exactly one operand resident and the other anchor-local,
        with the resolver **read** from the resident operand's state
        (thesis:704-710, thesis:1713-1722) lying in ``R_g``, obtained only
        through ``PrecedenceView.resolver_set``. Single-qubit: the operand
        is anchor-local (thesis:700-703).
        """
        kind = self._gates[gate_value].kind
        if not isinstance(kind, _plan_layerise_MediatedCZ):
            return state_of(kind.anchor.value, layer) == _plan_layerise_LOCAL
        first, second = kind.anchors
        first_state = state_of(first.value, layer)
        second_state = state_of(second.value, layer)
        if (first_state == _plan_layerise_LOCAL) == (second_state == _plan_layerise_LOCAL):
            return False
        read = first_state if first_state != _plan_layerise_LOCAL else second_state
        return read in self._resolvers[gate_value]

    def _exclusivity_ok(self, layer, candidate, state_of):
        """The two per-layer resource exclusions, in their derived forms.

        ``eq:anchor-layer-resource``: a MOVE consumes its anchor, a
        single-qubit gate consumes its anchor by presence, and a mediated
        gate consumes the operand that stays **local**, never the resident
        operand's source anchor (thesis:712).
        ``eq:res-layer-resource``: a MOVE consumes its resonator and a
        mediated gate consumes its resolver -- the rule that excludes the
        same-layer hand-off and the same-layer unload of a gate's own
        resident operand (thesis:738).
        """
        if layer < len(self._layers):
            operations = list(self._layers[layer])
        else:
            operations = []
        operations.append(candidate)
        anchor_use = {}
        resonator_use = {}
        for operation in operations:
            if not isinstance(operation, _plan_layerise_GateOp):
                anchor = operation.qubit.value
                resonator = operation.resonator.value
                anchor_use[anchor] = anchor_use.get(anchor, 0) + 1
                resonator_use[resonator] = resonator_use.get(resonator, 0) + 1
                continue
            kind = self._gates[operation.gate_id.value].kind
            if not isinstance(kind, _plan_layerise_MediatedCZ):
                anchor = kind.anchor.value
                anchor_use[anchor] = anchor_use.get(anchor, 0) + 1
                continue
            first, second = kind.anchors
            first_state = state_of(first.value, layer)
            second_state = state_of(second.value, layer)
            for operand, value in ((first, first_state), (second, second_state)):
                if value == _plan_layerise_LOCAL:
                    anchor_use[operand.value] = anchor_use.get(operand.value, 0) + 1
            read = first_state if first_state != _plan_layerise_LOCAL else second_state
            if read != _plan_layerise_LOCAL:
                resonator_use[read] = resonator_use.get(read, 0) + 1
        for counter in (anchor_use, resonator_use):
            for used in counter.values():
                if used > 1:
                    return False
        return True

    def _occupancy_ok(self, anchor, moves):
        """Inclusive occupancy: one anchor per resonator per layer.

        This is the precondition that **subsumes boundary capacity**
        (thesis:676-681, Recorded context A.3): two anchors resident in
        one resonator at one boundary necessarily share an inclusive
        occupancy layer, so no separate capacity code is minted. It also
        independently excludes the same-layer hand-off, whose two extents
        meet on the shared layer.
        """
        extents = _plan_layerise_residency_extents(moves)
        if not extents:
            return True
        for other in sorted(self._moves):
            if other == anchor:
                continue
            for foreign in _plan_layerise_residency_extents(self._moves[other]):
                for extent in extents:
                    if extent[0] == foreign[0] and _plan_layerise_extents_meet(extent, foreign):
                        return False
        return True

    def _serialised_ok(self, layer, anchor, moves):
        """Require at most one inclusively occupied resonator in every prospective layer.
        
        An endpoint-resident boundary occupies its layer, including load/unload layers.
        anchor/moves supply a candidate MOVE's hypothetical trajectory; gates rewrite
        none. Check every layer, not only the candidate's layer.
        """
        inventory = []
        keys = set(self._moves)
        if anchor is not None:
            keys.add(anchor)
        for other in sorted(keys):
            if anchor is not None and other == anchor:
                inventory.extend(_plan_layerise_residency_extents(moves))
            else:
                inventory.extend(_plan_layerise_residency_extents(self._moves[other]))
        horizon = len(self._layers)
        if layer + 1 > horizon:
            horizon = layer + 1
        for index in range(horizon):
            held = None
            for resonator, start, end in inventory:
                if start > index:
                    continue
                if end is not None and end < index:
                    continue
                if held is None:
                    held = resonator
                elif held != resonator:
                    return False
        return True

    def _partition_ok(self, layer, origin):
        """Require earlier source blocks below the candidate, later blocks above it.
        
        origin comes from the out-of-band carrier; existing layer origins never move.
        This strict order also refuses mixing blocks in one layer. Block contiguity and
        nonemptiness follow from event conservation/no-empty-layer construction; they
        are consequences, not extra placement conjuncts.
        """
        for other in sorted(self._origin):
            seen = self._origin[other]
            if seen == origin:
                continue
            if seen < origin:
                if other >= layer:
                    return False
            elif other <= layer:
                return False
        return True

    def feasible(self, operation, layer, origin=None):
        """May ``operation`` occupy ``layer`` of the current placement?"""
        if origin is not None and (not self._partition_ok(layer, origin)):
            return False
        if isinstance(operation, _plan_layerise_GateOp):
            gate_value = operation.gate_id.value
            if not self._gate_ok(gate_value, layer, self._state):
                return False
            if not self._exclusivity_ok(layer, operation, self._state):
                return False
            if self._serialised and (not self._serialised_ok(layer, None, None)):
                return False
            return True
        anchor = operation.qubit.value
        entry = (layer, isinstance(operation, _plan_layerise_Load), operation.resonator.value)
        moves = tuple(sorted(self._moves.get(anchor, ()) + (entry,)))
        if not _plan_layerise_alternates(moves):
            return False
        if not self._occupancy_ok(anchor, moves):
            return False
        if self._serialised and (not self._serialised_ok(layer, anchor, moves)):
            return False

        def state_of(other, boundary):
            if other == anchor:
                return _plan_layerise_state_at(moves, boundary)
            return self._state(other, boundary)
        for gate_layer, gate_value in self._anchor_gates.get(anchor, ()):
            if not self._gate_ok(gate_value, gate_layer, state_of):
                return False
        return self._exclusivity_ok(layer, operation, state_of)

    def place(self, operation, layer, origin=None):
        """Assign ``operation`` to ``layer``; previously assigned events
        are never moved (thesis:1319).

        ``origin`` is recorded only under a supplied partition, and only
        the first event of a layer sets it -- ``_partition_ok`` has already
        established that every later event of that layer carries the same
        block, so the entry is written once and never revised.
        """
        while len(self._layers) <= layer:
            self._layers.append([])
        self._layers[layer].append(operation)
        if origin is not None and layer not in self._origin:
            self._origin[layer] = origin
        if isinstance(operation, _plan_layerise_GateOp):
            gate_value = operation.gate_id.value
            self._gate_layer[gate_value] = layer
            kind = self._gates[gate_value].kind
            if isinstance(kind, _plan_layerise_MediatedCZ):
                operands = kind.anchors
            else:
                operands = (kind.anchor,)
            for operand in operands:
                self._anchor_gates.setdefault(operand.value, []).append((layer, gate_value))
            return
        anchor = operation.qubit.value
        entry = (layer, isinstance(operation, _plan_layerise_Load), operation.resonator.value)
        self._moves[anchor] = tuple(sorted(self._moves.get(anchor, ()) + (entry,)))

    def schedule(self):
        return _plan_layerise_Schedule(tuple((_plan_layerise_Layer(operations) for operations in self._layers)))

    def layer_contents(self):
        return tuple((tuple(operations) for operations in self._layers))


def _plan_layerise_comparison_key(operation):
    """A total order over operations, used only for multiset equality.

    Any total order serves; this states no frozen rule, is used for
    nothing but an internal equality test, and never reaches a canonical
    byte.
    """
    if isinstance(operation, _plan_layerise_GateOp):
        return (2, operation.gate_id.value, 0)
    return (0 if isinstance(operation, _plan_layerise_Unload) else 1, operation.qubit.value, operation.resonator.value)


def layerise(context, stream, policy):
    """Place one stream by r25 priority into earliest feasible layers.
    
    Validate references/uniqueness before computing priority keys, then stream
    precedence, then placement. Assigned events never move; placement need not be
    monotone in stream index. Search from the precedence bound through horizon H.
    H is exact without a partition; a supplied source-block constraint can refuse
    out-of-order block input. No operation or partial schedule is silently dropped.
    occupancy_serialised and source_blocks add independent conjuncts; block indices
    come from tuple offset, never event.position. Wrong types/carrier-length bindings
    raise M5-BIND-TYPE; stream semantic failures report M5A_CODES outcomes.
    """
    if not isinstance(context, _plan_layerise_ReplayContext):
        raise _plan_layerise_sve('layerise', 'M5-BIND-TYPE', f'context must be the M4 ReplayContext binding, not {type(context).__name__} (M5-D003)')
    if not isinstance(stream, _plan_layerise_EventStream):
        raise _plan_layerise_sve('layerise', 'M5-BIND-TYPE', f'stream must be the M1 EventStream value, not {type(stream).__name__}')
    if not isinstance(policy, LayerPolicy):
        raise _plan_layerise_sve('layerise', 'M5-BIND-TYPE', f'policy must be a LayerPolicy value, not {type(policy).__name__}')
    partition = policy.source_blocks
    if partition is not None and len(partition) != len(stream.events):
        raise _plan_layerise_sve('layerise', 'M5-BIND-TYPE', f'source_blocks carries {len(partition)} entries for a stream of {len(stream.events)} events; the carrier is aligned to the stream by offset and the two must agree (M6-A2)')
    states = {code: _plan_layerise_OUTCOME_NOT_APPLICABLE for code in _plan_layerise_M5A_CODES}
    details = {code: '' for code in _plan_layerise_M5A_CODES}

    def record(code, detail):
        if states[code] is not _plan_layerise_OUTCOME_FAIL:
            states[code] = _plan_layerise_OUTCOME_FAIL
            details[code] = detail

    def report(placed):
        return LayerisationReport(schedule=placed, outcomes=tuple((LayerisationOutcome(code, states[code], details[code]) for code in _plan_layerise_M5A_CODES)))
    topology = context.topology_view
    instance = context.instance
    n_qubits = topology.n_qubits
    n_resonators = topology.n_resonators
    n_gates = len(instance.dag.gates)
    compatible = tuple((frozenset((resonator.value for resonator in topology.compat(_plan_layerise_PhysicalQubitId(index)))) for index in range(n_qubits)))
    events = stream.events
    occurrences = {}
    for index, event in enumerate(events):
        operation = event.op
        if isinstance(operation, _plan_layerise_GateOp):
            gate_value = operation.gate_id.value
            if gate_value >= n_gates:
                record('M5-V-GATE-UNKNOWN', f'stream event {index} names gate id {gate_value} outside the declared gate domain of {n_gates} gates')
                continue
            occurrences.setdefault(gate_value, []).append(index)
            continue
        anchor = operation.qubit.value
        resonator = operation.resonator.value
        if anchor >= n_qubits or resonator >= n_resonators:
            record('M5-V-MOVE-DOMAIN', f'stream event {index} names the MOVE pair ({anchor},{resonator}) outside the declared domains of {n_qubits} anchors and {n_resonators} resonators')
            continue
        if resonator not in compatible[anchor]:
            record('M5-V-MOVE-INCIDENCE', f'stream event {index} names the MOVE pair ({anchor},{resonator}), which is not in the incidence relation B')
    for gate_value in sorted(occurrences):
        found = occurrences[gate_value]
        if len(found) > 1:
            joined = ','.join((str(value) for value in found))
            record('M5-V-GATE-DUPLICATE', f'gate id {gate_value} appears in {len(found)} stream events ({joined}); M5a needs gate-id uniqueness for its own key and predecessor bookkeeping')
    for code in ('M5-V-GATE-UNKNOWN', 'M5-V-GATE-DUPLICATE', 'M5-V-MOVE-DOMAIN', 'M5-V-MOVE-INCIDENCE'):
        if states[code] is _plan_layerise_OUTCOME_NOT_APPLICABLE:
            states[code] = _plan_layerise_OUTCOME_PASS
    if states['M5-V-GATE-UNKNOWN'] is not _plan_layerise_OUTCOME_PASS:
        return report(None)
    order = sorted(range(len(events)), key=lambda index: _plan_layerise_priority_key(context, events[index], index))
    rank = [0] * len(events)
    for position, index in enumerate(order):
        rank[index] = position
    for predecessor, successor in instance.dag.deps:
        before = occurrences.get(predecessor.value, ())
        after = occurrences.get(successor.value, ())
        if len(before) != 1 or len(after) != 1:
            continue
        if not rank[before[0]] < rank[after[0]]:
            record('M5-V-STREAM-NOT-LINEAR-EXTENSION', f'direct edge ({predecessor.value} -> {successor.value}) is inverted in the canonical event-priority order: priority index {rank[before[0]]} is not strictly before {rank[after[0]]}')
    if states['M5-V-STREAM-NOT-LINEAR-EXTENSION'] is _plan_layerise_OUTCOME_NOT_APPLICABLE:
        states['M5-V-STREAM-NOT-LINEAR-EXTENSION'] = _plan_layerise_OUTCOME_PASS
    if any((states[code] is _plan_layerise_OUTCOME_FAIL for code in _plan_layerise_M5A_CODES)):
        return report(None)
    predecessors = {}
    for predecessor, successor in instance.dag.deps:
        predecessors.setdefault(successor.value, []).append(predecessor.value)
    partial = _plan_layerise_Partial(context, policy.occupancy_serialised)
    assigned = []
    for index in order:
        operation = events[index].op
        origin = None if partition is None else partition[index]
        lower = 0
        if isinstance(operation, _plan_layerise_GateOp):
            for value in predecessors.get(operation.gate_id.value, ()):
                placed = partial.layer_of(value)
                if placed is not None and placed + 1 > lower:
                    lower = placed + 1
        chosen = None
        for candidate in range(lower, partial.horizon + 1):
            if partial.feasible(operation, candidate, origin):
                chosen = candidate
                break
        if chosen is None:
            record('M5-V-NO-FEASIBLE-LAYER', f'stream event {index} has no feasible layer in {lower}..{partial.horizon} under the earliest-feasible placement predicate')
            return report(None)
        partial.place(operation, chosen, origin)
        assigned.append((chosen, operation))
    states['M5-V-NO-FEASIBLE-LAYER'] = _plan_layerise_OUTCOME_PASS
    placed_schedule = partial.schedule()
    contents = partial.layer_contents()
    emitted = sorted(((index, _plan_layerise_comparison_key(operation)) for index, operations in enumerate(contents) for operation in operations))
    recorded = sorted(((layer, _plan_layerise_comparison_key(operation)) for layer, operation in assigned))
    if emitted != recorded:
        raise _plan_layerise_sve('layerise', 'M5-INTERNAL-MONOTONE', 'the emitted layer contents differ from the recorded assignments; previously assigned events are never moved (thesis:1319)')
    flattened = sorted((key for _layer, key in emitted))
    supplied = sorted((_plan_layerise_comparison_key(event.op) for event in events))
    if flattened != supplied:
        raise _plan_layerise_sve('layerise', 'M5-INTERNAL-CONSERVATION', f"the layer-flattened operation multiset has {len(flattened)} entries against the stream's {len(supplied)}; layerisation neither adds, deletes, duplicates nor mutates an operation (G2)")
    for index, operations in enumerate(contents):
        if not operations:
            raise _plan_layerise_sve('layerise', 'M5-INTERNAL-CONTIGUOUS', f'layer {index} of {len(contents)} is empty; the earliest-feasible construction extends the horizon only by placing an event in the new final layer, so no layer of an emitted schedule can be empty (M5-D008)')
    return report(placed_schedule)


from mrdc.errors import _sve as _plan_fallback_sve
from mrdc.model_instance import SingleQubit as _plan_fallback_SingleQubit
from mrdc.model_instance import (
    EventStream as _plan_fallback_EventStream,
    GateOp as _plan_fallback_GateOp,
    Load as _plan_fallback_Load,
    StreamEvent as _plan_fallback_StreamEvent,
    Unload as _plan_fallback_Unload,
)
_plan_EventStream = _plan_fallback_EventStream
EventStream = _plan_EventStream
_plan_fallback_reuse_score = reuse_score
_plan_fallback_select_candidate = select_candidate
_plan_fallback_LayerPolicy = LayerPolicy
_plan_fallback_layerise = layerise
_plan_fallback_FALLBACK_GENERATOR_VALIDATION_FAILURE = FALLBACK_GENERATOR_VALIDATION_FAILURE
from mrdc.replay import ReplayContext as _plan_fallback_ReplayContext, Restrictions as _plan_fallback_Restrictions
from mrdc.replay import replay as _plan_fallback_replay


@dataclass(frozen=True)
class FallbackReport:
    """The generated semantic-plan event stream, and nothing else.

    Frozen public shape, recorded act T5-B: exactly one public field. See
    the module docstring for the twelve quantities it must not carry and
    for their owning authorities.
    """
    stream: EventStream


class _plan_fallback_SerialState:
    """Internal generator residency map, initially all-local.
    
    Absent anchors are local; present anchors occupy the recorded resonator.
    Each anchor/resonator has at most one residency. This bookkeeping is never
    exported, serialized, or shared with the layeriser's internal state.
    """
    __slots__ = ('_resident', '_scan_anchor')

    def __init__(self):
        self._resident = {}
        self._scan_anchor = {}

    def is_local(self, anchor_value):
        return anchor_value not in self._resident

    def open_residency(self, anchor, resonator):
        self._resident[anchor.value] = (anchor, resonator)

    def close_residency(self, anchor_value):
        del self._resident[anchor_value]
        self._scan_anchor.pop(anchor_value, None)

    def set_scan_anchor(self, anchor_value, position):
        self._scan_anchor[anchor_value] = position

    def scan_anchor(self, anchor_value):
        return self._scan_anchor[anchor_value]

    def open_pairs(self):
        """Open residencies in fixed qubit-then-resonator identifier order.

        thesis:1328 fixes this order for the terminal unloads. Sorting is
        explicit over an integer key, never dict iteration order, so the
        result is independent of process and ``PYTHONHASHSEED``.
        """
        return tuple(sorted(self._resident.values(), key=lambda pair: (pair[0].value, pair[1].value)))


class _plan_fallback_Emitter:
    """The single emission site, owning the dense position counter.

    Recorded context A.4 convention 2: fallback-generated events receive a
    dense generation-order counter **over gates and MOVEs alike**
    (thesis:1328). Exactly one method appends an event, so density,
    uniqueness and strict increase hold by construction. No position is
    derived from a gate id (G11).
    """
    __slots__ = ('_events', '_next_position')

    def __init__(self):
        self._events = []
        self._next_position = 0

    def emit(self, operation):
        self._events.append(_plan_fallback_StreamEvent(self._next_position, operation))
        self._next_position += 1

    def emitted(self):
        return len(self._events)

    def stream(self):
        return _plan_fallback_EventStream(tuple(self._events))


def _plan_fallback_direct_predecessors(dag):
    """Map each gate id to the gate ids of its direct predecessors.

    Built from the frozen hash-bearing ``dag.deps`` edge set (M3-D021). No
    transitive closure and no ordering is derived from it: the execution
    order comes from ``emission_order()`` alone.
    """
    predecessors = {}
    for predecessor, successor in dag.deps:
        predecessors.setdefault(successor.value, []).append(predecessor.value)
    return predecessors


def _plan_fallback_first_unexecuted(order, executed):
    """The minimum-position not-yet-executed gate of the frozen order.

    ``order`` is the frozen routed order as supplied by
    ``PrecedenceView.emission_order()``; this scans it, and derives nothing.
    """
    for gate_id in order:
        if gate_id.value not in executed:
            return gate_id
    return None


def _plan_fallback_routed_position(order, gate_id):
    """The positional index of ``gate_id`` in the supplied frozen order.

    ``order`` is the frozen routed order exactly as
    ``PrecedenceView.emission_order()`` supplies it. The position is derived
    **only** by positional enumeration of that sequence, and the gate is
    located by comparing ``RoutedGateId`` objects -- never by reading
    ``gate_id.value`` and never by sorting or reordering the sequence
    (M3-D010, G11). Returns ``None`` when the gate is absent.
    """
    for position, entry in enumerate(order):
        if entry == gate_id:
            return position
    return None


def _plan_fallback_resident_in(residency, anchor):
    """The resonator ``anchor`` is resident in, or ``None`` if it is local.

    ``residency`` is the ordered ``open_pairs()`` tuple of
    ``(anchor, resonator)`` pairs (A-5.3). It is scanned in the order given;
    no set or dict iteration takes place, and nothing is mutated.
    """
    for held_anchor, resonator in residency:
        if held_anchor == anchor:
            return resonator
    return None


def _plan_fallback_occupant_of(residency, resonator):
    """The anchor occupying ``resonator``, or ``None`` if it is unoccupied.

    The same ordered scan over ``open_pairs()``; nothing is mutated. One
    resonator holds at most one anchor, so the first match is the only one.
    """
    for anchor, held_resonator in residency:
        if held_resonator == resonator:
            return anchor
    return None


def _plan_fallback_releases(residency, q, r, p):
    """Compute preparation unloads in thesis:1326 clause order, without mutation.
    
    Release q from a different resonator; then the resident partner; then another
    anchor occupying target r. De-duplicate by scan, never sort: partner-in-r makes
    the last two clauses name one interval. Each clause has at most one candidate.
    """
    releases = []
    held = _plan_fallback_resident_in(residency, q)
    if held is not None and held != r:
        releases.append((q, held))
    partner_held = _plan_fallback_resident_in(residency, p)
    if partner_held is not None:
        releases.append((p, partner_held))
    occupant = _plan_fallback_occupant_of(residency, r)
    if occupant is not None and occupant != q:
        releases.append((occupant, r))
    deduplicated = []
    for interval in releases:
        if interval not in deduplicated:
            deduplicated.append(interval)
    return tuple(deduplicated)


def _plan_fallback_require_ready(gate_id, predecessors, executed):
    """thesis:1330's readiness theorem, as a guard on M5's bookkeeping.

    "Because every predecessor of the minimum-position not-yet-executed
    gate lies earlier in that linear extension and has therefore already
    executed, that gate is always ready." Recorded context A.2 records that
    this is an **upstream structural guarantee** -- ``PrecedenceView``
    raises ``M3-PREC-LINEAR-EXTENSION`` unless every direct edge points
    forward in gate-id order -- so the assertion guards this module's own
    executed-set bookkeeping, not the input.
    """
    for predecessor in predecessors.get(gate_id.value, ()):
        if predecessor not in executed:
            raise _plan_fallback_sve('generate', 'M5-INTERNAL-READY-MIN-ID', f'the minimum-id not-yet-executed gate {gate_id.value} is not ready: direct predecessor {predecessor} has not executed (thesis:1330)')


def _plan_fallback_require_operand_local(gate_id, anchor, state):
    """thesis:1324: a ready 1Q gate on a still-resident operand is a defect.

    "Under the blocker rule, the frozen routed-order discipline, and the
    construction of P ... a ready single-qubit gate whose operand is still
    resident is unreachable in a correct fallback execution. If
    encountered, it is asserted as a fallback-generator/replay failure
    rather than silently corrected."
    """
    if not state.is_local(anchor.value):
        raise _plan_fallback_sve('generate', 'M5-INTERNAL-READY-1Q-RESIDENT', f'single-qubit gate {gate_id.value} is ready while its operand {anchor.value} is still resident (thesis:1324)')


def _plan_fallback_require_prep_pattern(gate_id, q, r, p, state):
    """Require q resident in r and its partner local after preparation.
    
    Check state alone. A failed completed-preparation premise raises the declared
    internal generator error; it is not a reported schedule-validity outcome.
    """
    if _plan_fallback_resident_in(state.open_pairs(), q) != r or not state.is_local(p.value):
        raise _plan_fallback_sve('generate', 'M5-INTERNAL-PREP-PATTERN', f'after preparing mediated gate {gate_id.value} the pattern is not exactly anchor {q.value} resident in resonator {r.value} with partner {p.value} local (thesis:1326)')


def _plan_fallback_terminal_unloads(state):
    """thesis:1328 step 6: every still-required terminal unload, in order.

    Same-anchor by construction -- each pair names the anchor that holds
    the residency and the resonator it is resident in -- so no
    different-anchor return can be introduced (thesis:1326).
    """
    return tuple((_plan_fallback_Unload(anchor, resonator) for anchor, resonator in state.open_pairs()))


def generate(context, *, h_base):
    """Generate the fallback event stream for one bound instance (partial).

    T5 surface: routed-order execution over a serial state, single-qubit
    emission, terminal restoration, and dense generation-order positions.
    A mediated gate cannot be consumed at T5; see recorded act T5-A in the
    module docstring for the authorised behaviour and its seven binding
    constraints.

    ``h_base`` is explicit, keyword-only and non-defaulted (M5-D010 / G9).
    It is validated here and deliberately not consumed at T5, so output is
    invariant across its value.

    Returns a ``FallbackReport`` wrapping one ``EventStream@1``. Raises,
    never reports: M5b has no report vocabulary (M5-D011).
    """
    if not isinstance(context, _plan_fallback_ReplayContext):
        raise _plan_fallback_sve('generate', 'M5-BIND-TYPE', f'context must be the M4 ReplayContext binding, not {type(context).__name__} (M5-D003)')
    if isinstance(h_base, bool) or not isinstance(h_base, int):
        raise _plan_fallback_sve('generate', 'M5-BIND-H-BASE', f'h_base must be an exact int, not {type(h_base).__name__} (M5-D010)')
    if h_base < 0:
        raise _plan_fallback_sve('generate', 'M5-BIND-H-BASE', f'h_base must be >= 0, not {h_base} (M5-D010)')
    instance = context.instance
    gates = instance.dag.gates
    order = context.precedence_view.emission_order()
    n_gates = len(order)
    predecessors = _plan_fallback_direct_predecessors(instance.dag)
    state = _plan_fallback_SerialState()
    emitter = _plan_fallback_Emitter()
    executed = set()
    iterations = 0
    while len(executed) < n_gates:
        iterations += 1
        if iterations > n_gates:
            raise _plan_fallback_sve('generate', 'M5-INTERNAL-TERMINATION', f'the gate loop exceeded {n_gates} iterations with {len(executed)} of {n_gates} routed gates executed (thesis:1330, guarantee G8)')
        ready = _plan_fallback_first_unexecuted(order, executed)
        position = _plan_fallback_routed_position(order, ready)
        _plan_fallback_require_ready(ready, predecessors, executed)
        kind = gates[ready.value].kind
        if isinstance(kind, _plan_fallback_SingleQubit):
            _plan_fallback_require_operand_local(ready, kind.anchor, state)
            emitter.emit(_plan_fallback_GateOp(ready))
            executed.add(ready.value)
        else:
            residency = state.open_pairs()
            candidate = _plan_fallback_select_candidate(context, ready, residency=residency, executed=frozenset(executed), h_base=h_base)
            q = candidate.moved_endpoint
            r = candidate.resolver
            first, second = kind.anchors
            partner = second if q == first else first
            for anchor, resonator in _plan_fallback_releases(residency, q, r, partner):
                emitter.emit(_plan_fallback_Unload(anchor, resonator))
                state.close_residency(anchor.value)
            if _plan_fallback_resident_in(state.open_pairs(), q) != r:
                emitter.emit(_plan_fallback_Load(q, r))
                state.open_residency(q, r)
            _plan_fallback_require_prep_pattern(ready, q, r, partner, state)
            emitter.emit(_plan_fallback_GateOp(ready))
            executed.add(ready.value)
            state.set_scan_anchor(q.value, position)
            for anchor, resonator in state.open_pairs():
                score = _plan_fallback_reuse_score(context, anchor, resonator, after=state.scan_anchor(anchor.value), executed=frozenset(executed), h_base=h_base)
                if score < 1:
                    emitter.emit(_plan_fallback_Unload(anchor, resonator))
                    state.close_residency(anchor.value)
    for operation in _plan_fallback_terminal_unloads(state):
        emitter.emit(operation)
    return FallbackReport(emitter.stream())


def _plan_fallback_require_h_base(type_name, h_base):
    """The shared M5-D010 / G9 binding refusal for an M5b entry point.

    ``h_base`` is an explicit, non-defaulted, exact non-negative ``int`` with
    ``bool`` rejected, at **every** M5b entry point. ``generate`` states the
    same three refusals inline and is deliberately left untouched.
    """
    if isinstance(h_base, bool) or not isinstance(h_base, int):
        raise _plan_fallback_sve(type_name, 'M5-BIND-H-BASE', f'h_base must be an exact int, not {type(h_base).__name__} (M5-D010)')
    if h_base < 0:
        raise _plan_fallback_sve(type_name, 'M5-BIND-H-BASE', f'h_base must be >= 0, not {h_base} (M5-D010)')


@dataclass(frozen=True)
class FallbackValidation:
    """Relay the layeriser and M4 replay reports with the one fallback outcome.
    
    Reports are neither rebuilt nor adjusted. M4 alone owns semantic validity;
    generator_failure is FALLBACK_GENERATOR_VALIDATION_FAILURE on rejection,
    otherwise None. Embedded reports carry diagnostics. No resolver selection or
    moved endpoint is exported, and annotations do not construct report objects.
    """
    layerisation: LayerisationReport
    replay: ReplayReport
    generator_failure: object


def validated_fallback(context, *, h_base):
    """Generate, layerise, independently replay, and relay one fallback attempt.
    
    h_base is explicit, keyword-only, and checked before generation. The layeriser
    uses occupancy_serialised=False; replay uses incumbent metrics because the
    fallback has no optimality certificate. Core-placement failure raises its
    premise-gated generator error before passing a missing schedule to replay.
    No branching, aggregation, persistence, or second validity authority is added.
    """
    _plan_fallback_require_h_base('validated_fallback', h_base)
    if not isinstance(context, _plan_fallback_ReplayContext):
        raise _plan_fallback_sve('validated_fallback', 'M5-BIND-TYPE', f'context must be the M4 ReplayContext binding, not {type(context).__name__} (M5-D003)')
    generated = generate(context, h_base=h_base)
    layerisation = _plan_fallback_layerise(context, generated.stream, _plan_fallback_LayerPolicy(occupancy_serialised=False))
    if layerisation.schedule is None:
        raise _plan_fallback_sve('validated_fallback', 'M5-INTERNAL-CORE-PLACEMENT', 'core-mode layerisation of a generated stream emitted no schedule, so the chain has no Schedule@1 to hand to the frozen M4 validator; M5a reported ' + ', '.join((outcome.code + ' ' + outcome.detail for outcome in layerisation.outcomes if outcome.state == 'fail')))
    replayed = _plan_fallback_replay(context, layerisation.schedule, _plan_fallback_Restrictions(False, False, None), metric_label='incumbent')
    return FallbackValidation(layerisation, replayed, None if replayed.verdict.tag == 'valid' else _plan_fallback_FALLBACK_GENERATOR_VALIDATION_FAILURE)


from mrdc.model_instance import EventStream as _a0_blocks_EventStream
_baseline_EventStream = _a0_blocks_EventStream
EventStream = _baseline_EventStream
