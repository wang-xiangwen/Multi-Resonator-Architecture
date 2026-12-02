from __future__ import annotations
M3_LOGICAL_OPS = (('cz', 2, 0), ('h', 1, 0), ('swap', 2, 0))
M3_STAGE2_1Q_OPS = (('h', 0),)
M3_PHASE_CLASS_OPS = ('rz',)
SWAP_DECOMPOSITION_TRANSFORM = 'swap_decomposition_m3d019'
M3_TRANSFORMS = (SWAP_DECOMPOSITION_TRANSFORM,)
M3_PROVENANCE_KEYS = ('router_implementation', 'router_version', 'router_settings', 'router_seed', 'routed_output_hash', 'backend_versions', 'stage1_source')


def logical_op_signature(label):
    """The (arity, n_params) declared for a logical op label, else None.

    Pure lookup over the frozen M3_LOGICAL_OPS tuple in declared order; no
    set/dict iteration, no fallback, no normalisation of the label.
    """
    for entry_label, arity, n_params in M3_LOGICAL_OPS:
        if entry_label == label:
            return (arity, n_params)
    return None


from dataclasses import dataclass
from mrdc.errors import _sve as _stage1_ingest__stage1_logical_sve
from mrdc.model_instance import (
    Circuit as _stage1_ingest__stage1_logical_Circuit,
    LogicalGate as _stage1_ingest__stage1_logical_LogicalGate,
    LogicalQubitId as _stage1_ingest__stage1_logical_LogicalQubitId,
    ParamPiRational as _stage1_ingest__stage1_logical_ParamPiRational,
    ParamRational as _stage1_ingest__stage1_logical_ParamRational,
)
Circuit = _stage1_ingest__stage1_logical_Circuit
_stage1_ingest__stage1_logical_M3_TRANSFORMS = M3_TRANSFORMS
_stage1_ingest__stage1_logical_logical_op_signature = logical_op_signature
_stage1_ingest__stage1_logical_PARAM_TYPES = (_stage1_ingest__stage1_logical_ParamRational, _stage1_ingest__stage1_logical_ParamPiRational)


def _stage1_ingest__stage1_logical_is_printable_ascii(text):
    return all((32 <= ord(ch) <= 126 for ch in text))


def _stage1_ingest__stage1_logical_require_plain_index(type_name, rule_id_type, rule_id_value, value, what):
    """Require an exact plain nonnegative int (M3-D003 plain-type sweep)."""
    if type(value) is not int:
        raise _stage1_ingest__stage1_logical_sve(type_name, rule_id_type, f'{what} must be a plain int, not {type(value).__name__}; the M3 boundary accepts only exact plain types (M3-D003)')
    if value < 0:
        raise _stage1_ingest__stage1_logical_sve(type_name, rule_id_value, f'{what} must be >= 0')


@dataclass(frozen=True)
class LogicalOpData:
    """One pre-indexed logical operation of the plain-data boundary.

    Fields in declared order: ``label`` (member of the frozen M3 logical
    op vocabulary), ``operands`` (ordered tuple of plain logical-qubit
    indices, preserved verbatim, pairwise distinct per the M1-D019
    hand-off), ``params`` (ordered tuple of exact M1 Param values whose
    count the vocabulary declares). Never serialized, never hashed, not in
    TYPE_REGISTRY (M3-D001).
    """
    label: str
    operands: tuple
    params: tuple

    def __init__(self, label, operands, params=()):
        if type(label) is not str or len(label) == 0 or (not _stage1_ingest__stage1_logical_is_printable_ascii(label)):
            raise _stage1_ingest__stage1_logical_sve('LogicalOpData', 'M3-LOGICAL-OP-LABEL', 'label must be a nonempty printable-ASCII plain str (M3-D003)')
        signature = _stage1_ingest__stage1_logical_logical_op_signature(label)
        if signature is None:
            raise _stage1_ingest__stage1_logical_sve('LogicalOpData', 'M3-VOCAB-UNKNOWN-LABEL', f'label {label} is not a member of the frozen M3 logical op vocabulary; membership is extended only by a recorded append-only act (M1-D012), never silently')
        arity, n_params = signature
        try:
            operands_tuple = tuple(operands)
        except TypeError:
            raise _stage1_ingest__stage1_logical_sve('LogicalOpData', 'M3-LOGICAL-OPERANDS-SHAPE', 'operands must be an ordered iterable of plain ints') from None
        for operand in operands_tuple:
            _stage1_ingest__stage1_logical_require_plain_index('LogicalOpData', 'M3-LOGICAL-OPERAND-TYPE', 'M3-LOGICAL-OPERAND-VALUE', operand, 'each operand')
        if len(operands_tuple) != arity:
            raise _stage1_ingest__stage1_logical_sve('LogicalOpData', 'M3-VOCAB-ARITY', f'label {label} declares arity {arity}, got {len(operands_tuple)} operands')
        for position, operand in enumerate(operands_tuple):
            if operand in operands_tuple[:position]:
                raise _stage1_ingest__stage1_logical_sve('LogicalOpData', 'M3-LOGICAL-OPERAND-DISTINCT', f'operand {operand} repeats within one operation; operands within one gate are pairwise distinct (M1-D019 hand-off)')
        try:
            params_tuple = tuple(params)
        except TypeError:
            raise _stage1_ingest__stage1_logical_sve('LogicalOpData', 'M3-LOGICAL-PARAMS-SHAPE', 'params must be an ordered iterable of exact M1 Param values') from None
        for param in params_tuple:
            if type(param) not in _stage1_ingest__stage1_logical_PARAM_TYPES:
                raise _stage1_ingest__stage1_logical_sve('LogicalOpData', 'M3-LOGICAL-PARAM-TYPE', f'each parameter must be exactly ParamRational or ParamPiRational, not {type(param).__name__}; no float and no foreign object enters the M3 boundary (M3-D003)')
        if len(params_tuple) != n_params:
            raise _stage1_ingest__stage1_logical_sve('LogicalOpData', 'M3-VOCAB-PARAM-COUNT', f'label {label} declares {n_params} parameters, got {len(params_tuple)}')
        object.__setattr__(self, 'label', label)
        object.__setattr__(self, 'operands', operands_tuple)
        object.__setattr__(self, 'params', params_tuple)


@dataclass(frozen=True)
class LogicalCircuitData:
    """The M3 indexed plain-data logical boundary (M3-D003).

    The logical domain is declared by count: for ``n_logical_qubits = n``
    the valid identifiers are exactly ``0 .. n-1`` (M3-D004, discharging
    M1-D002 clause 4). Density is a property of the declared domain, never
    of the used operand support: isolated logical qubits are legal members
    and are never removed, and the domain is never shrunk to the support.
    ``ops`` is an ordered sequence whose order is the logical emission
    order preserved verbatim by normalisation. Never serialized, never
    hashed, not in TYPE_REGISTRY (M3-D001).
    """
    n_logical_qubits: int
    ops: tuple

    def __init__(self, n_logical_qubits, ops):
        _stage1_ingest__stage1_logical_require_plain_index('LogicalCircuitData', 'M3-LOGICAL-COUNT', 'M3-LOGICAL-COUNT', n_logical_qubits, 'n_logical_qubits')
        try:
            ops_tuple = tuple(ops)
        except TypeError:
            raise _stage1_ingest__stage1_logical_sve('LogicalCircuitData', 'M3-LOGICAL-OPS-SHAPE', 'ops must be an ordered iterable of LogicalOpData values') from None
        for position, op in enumerate(ops_tuple):
            if type(op) is not LogicalOpData:
                raise _stage1_ingest__stage1_logical_sve('LogicalCircuitData', 'M3-LOGICAL-OP-TYPE', f'ops[{position}] must be exactly LogicalOpData, not {type(op).__name__} (M3-D003 plain-type sweep)')
            for operand in op.operands:
                if operand >= n_logical_qubits:
                    raise _stage1_ingest__stage1_logical_sve('LogicalCircuitData', 'M3-LOGICAL-OPERAND-DOMAIN', f'ops[{position}] operand {operand} lies outside the declared logical domain 0..{n_logical_qubits - 1} (M3-D004)')
        object.__setattr__(self, 'n_logical_qubits', n_logical_qubits)
        object.__setattr__(self, 'ops', ops_tuple)


@dataclass(frozen=True)
class NormalisedLogical:
    """Result record of ``normalise_logical`` (accepted plan rev. 2, T1).

    ``circuit`` is the M1 ``Circuit@1`` value — the sole canonical carrier;
    this record adds no identity of its own (never serialized, never
    hashed). ``d_logical`` is the candidate-pool depth of that circuit.
    ``transforms`` is the ordered subsequence of ``M3_TRANSFORMS`` actually
    applied (thesis:1314 names transformations actually applied, in order;
    the T1 boundary applies none, so it is empty at T1).
    """
    circuit: Circuit
    d_logical: int
    transforms: tuple

    def __post_init__(self):
        if not isinstance(self.circuit, _stage1_ingest__stage1_logical_Circuit):
            raise _stage1_ingest__stage1_logical_sve('NormalisedLogical', 'M3-LOGICAL-RESULT-CIRCUIT', f'circuit must be the M1 Circuit value, not {type(self.circuit).__name__} (M3-D001: no shadow type)')
        _stage1_ingest__stage1_logical_require_plain_index('NormalisedLogical', 'M3-LOGICAL-RESULT-DEPTH', 'M3-LOGICAL-RESULT-DEPTH', self.d_logical, 'd_logical')
        try:
            transforms_tuple = tuple(self.transforms)
        except TypeError:
            raise _stage1_ingest__stage1_logical_sve('NormalisedLogical', 'M3-LOGICAL-TRANSFORMS', 'transforms must be an ordered iterable of ASCII names') from None
        cursor = 0
        for name in transforms_tuple:
            if type(name) is not str:
                raise _stage1_ingest__stage1_logical_sve('NormalisedLogical', 'M3-LOGICAL-TRANSFORMS', 'each transform name must be a plain str')
            while cursor < len(_stage1_ingest__stage1_logical_M3_TRANSFORMS) and _stage1_ingest__stage1_logical_M3_TRANSFORMS[cursor] != name:
                cursor += 1
            if cursor >= len(_stage1_ingest__stage1_logical_M3_TRANSFORMS):
                raise _stage1_ingest__stage1_logical_sve('NormalisedLogical', 'M3-LOGICAL-TRANSFORMS', f'transform name {name} is not an in-order member of the frozen M3_TRANSFORMS vocabulary; extension is a recorded act (M1-D012)')
            cursor += 1
        object.__setattr__(self, 'transforms', transforms_tuple)


def normalise_logical(data):
    """The frozen T1 normalisation ``LogicalCircuitData -> Circuit@1``.

    Validates nothing the boundary construction has not already enforced;
    performs no reindexing of any kind (M3-D004); preserves the supplied
    identifiers, operand order, and op emission order verbatim; and emits
    through the existing M1 constructors only — exactly one code path
    produces the canonical bytes (M3-D002). Applies no circuit
    transformation, so the recorded transform list is empty at T1.
    """
    if type(data) is not LogicalCircuitData:
        raise _stage1_ingest__stage1_logical_sve('normalise_logical', 'M3-LOGICAL-INPUT-TYPE', f'input must be exactly LogicalCircuitData, not {type(data).__name__}; foreign representations enter only through their own recorded boundary adapter (M3-D006)')
    gates = tuple((_stage1_ingest__stage1_logical_LogicalGate(op.label, tuple((_stage1_ingest__stage1_logical_LogicalQubitId(operand) for operand in op.operands)), op.params) for op in data.ops))
    circuit = _stage1_ingest__stage1_logical_Circuit(data.n_logical_qubits, gates)
    return NormalisedLogical(circuit=circuit, d_logical=logical_depth(circuit), transforms=())


def logical_depth(circuit):
    """The candidate-pool depth D_logical of a normalised logical circuit.

    The depth of the circuit immediately before Stage-1 placement/routing
    (thesis, sec:exact-model): deterministic as-soon-as-possible layering
    over all gates in emission order, where a gate is placed one layer
    after the latest layer occupied by any of its operands. Two gates
    conflict exactly when they share a logical operand; no commutation
    relaxation applies at the logical level. The empty circuit has depth 0.
    Exact integer arithmetic only.
    """
    if not isinstance(circuit, _stage1_ingest__stage1_logical_Circuit):
        raise _stage1_ingest__stage1_logical_sve('logical_depth', 'M3-LOGICAL-DEPTH-INPUT', f'input must be the M1 Circuit value, not {type(circuit).__name__}')
    wire_depth = [0] * circuit.n_logical_qubits
    depth = 0
    for position, gate in enumerate(circuit.gates):
        if len(gate.operands) == 0:
            raise _stage1_ingest__stage1_logical_sve('logical_depth', 'M3-LOGICAL-DEPTH-NULLARY', f'gates[{position}] has no operands; the frozen text defines D_logical over wire conflicts and fixes no depth semantics for an operand-less gate — refused rather than guessed')
        layer = 1 + max((wire_depth[operand.value] for operand in gate.operands))
        for operand in gate.operands:
            wire_depth[operand.value] = layer
        if layer > depth:
            depth = layer
    return depth


from mrdc.canonical import CMap as _stage1_ingest__stage1_routed_CMap, CStr as _stage1_ingest__stage1_routed_CStr
CMap = _stage1_ingest__stage1_routed_CMap
from mrdc.errors import _sve as _stage1_ingest__stage1_routed_sve
from mrdc.model_instance import (
    LogicalQubitId as _stage1_ingest__stage1_routed_LogicalQubitId,
    ParamPiRational as _stage1_ingest__stage1_routed_ParamPiRational,
    ParamRational as _stage1_ingest__stage1_routed_ParamRational,
    PhysicalQubitId as _stage1_ingest__stage1_routed_PhysicalQubitId,
    Placement as _stage1_ingest__stage1_routed_Placement,
)
Placement = _stage1_ingest__stage1_routed_Placement
_stage1_ingest__stage1_routed_M3_PROVENANCE_KEYS = M3_PROVENANCE_KEYS
from mrdc.topology import TopologyView as _stage1_ingest__stage1_routed_TopologyView
STAGE1_CHECK_CODES = ('M3-S1-PLACEMENT-TOTAL', 'M3-S1-PLACEMENT-INJECTIVE', 'M3-S1-PLACEMENT-DOMAIN', 'M3-S1-ANCHOR-DOMAIN', 'M3-S1-GB-LOCALITY', 'M3-S1-PROVENANCE-KEYS')
_stage1_ingest__stage1_routed_STATUS_PASS = 'pass'
_stage1_ingest__stage1_routed_STATUS_FAIL = 'fail'
_stage1_ingest__stage1_routed_STATUSES = (_stage1_ingest__stage1_routed_STATUS_PASS, _stage1_ingest__stage1_routed_STATUS_FAIL)
_stage1_ingest__stage1_routed_PARAM_TYPES = (_stage1_ingest__stage1_routed_ParamRational, _stage1_ingest__stage1_routed_ParamPiRational)


def _stage1_ingest__stage1_routed_is_printable_ascii(text):
    return all((32 <= ord(ch) <= 126 for ch in text))


def _stage1_ingest__stage1_routed_require_plain_anchor(type_name, value, what):
    """Require an exact plain nonnegative int physical anchor."""
    if type(value) is not int:
        raise _stage1_ingest__stage1_routed_sve(type_name, 'M3-ROUTED-ANCHOR-TYPE', f'{what} must be a plain int, not {type(value).__name__}; the M3 routed boundary accepts only exact plain types (M3-D003)')
    if value < 0:
        raise _stage1_ingest__stage1_routed_sve(type_name, 'M3-ROUTED-ANCHOR-VALUE', f'{what} must be >= 0')


def _stage1_ingest__stage1_routed_require_distinct_pair(type_name, a, b):
    if a == b:
        raise _stage1_ingest__stage1_routed_sve(type_name, 'M3-ROUTED-OPERAND-DISTINCT', f'anchors ({a}, {b}) must be distinct; a routed two-anchor operation acts on two distinct physical anchors (M1-D005)')


@dataclass(frozen=True)
class RoutedOneQubit:
    """One routed single-qubit operation on a physical anchor.

    ``label`` is a structurally valid ASCII label preserved verbatim;
    its classification (materialised pulse, diagonal/frame class, or
    unknown) is T3's, so that the pending 1Q/frame policy can fail
    closed there rather than being silently resolved here (M3-D012).
    ``params`` are exact M1 Param values preserved verbatim; their count
    is validated against the vocabulary at T3 with the label. Never
    serialized, never hashed, not in TYPE_REGISTRY (M3-D001).
    """
    label: str
    anchor: int
    params: tuple

    def __init__(self, label, anchor, params=()):
        if type(label) is not str or len(label) == 0 or (not _stage1_ingest__stage1_routed_is_printable_ascii(label)):
            raise _stage1_ingest__stage1_routed_sve('RoutedOneQubit', 'M3-ROUTED-OP-LABEL', 'label must be a nonempty printable-ASCII plain str')
        _stage1_ingest__stage1_routed_require_plain_anchor('RoutedOneQubit', anchor, 'anchor')
        try:
            params_tuple = tuple(params)
        except TypeError:
            raise _stage1_ingest__stage1_routed_sve('RoutedOneQubit', 'M3-ROUTED-PARAMS-SHAPE', 'params must be an ordered iterable of exact M1 Param values') from None
        for param in params_tuple:
            if type(param) not in _stage1_ingest__stage1_routed_PARAM_TYPES:
                raise _stage1_ingest__stage1_routed_sve('RoutedOneQubit', 'M3-ROUTED-PARAM-TYPE', f'each parameter must be exactly ParamRational or ParamPiRational, not {type(param).__name__} (M3-D003)')
        object.__setattr__(self, 'label', label)
        object.__setattr__(self, 'anchor', anchor)
        object.__setattr__(self, 'params', params_tuple)


@dataclass(frozen=True)
class RoutedTwoQubit:
    """One routed two-qubit operation on two distinct physical anchors.

    The operand order ``(a, b)`` is preserved verbatim exactly as the
    Stage-1 artefact emitted it — it feeds the pending SWAP-fragment
    direction convention's sibling rule at T3 and is never sorted here
    (M1 ``MediatedCZ`` sorts at Stage-2 construction, which is T3's).
    Carries no label and no parameters, mirroring M1-D005 (a mediated CZ
    has neither). Never serialized, never hashed (M3-D001).
    """
    a: int
    b: int

    def __init__(self, a, b):
        _stage1_ingest__stage1_routed_require_plain_anchor('RoutedTwoQubit', a, 'anchor a')
        _stage1_ingest__stage1_routed_require_plain_anchor('RoutedTwoQubit', b, 'anchor b')
        _stage1_ingest__stage1_routed_require_distinct_pair('RoutedTwoQubit', a, b)
        object.__setattr__(self, 'a', a)
        object.__setattr__(self, 'b', b)


@dataclass(frozen=True)
class RoutedSwap:
    """SWAP on two distinct physical anchors with explicit inserted provenance.
    
    routing_inserted must be an exact bool with no default. Only inserted SWAPs
    count toward N_SWAP; original SWAPs retain Original provenance after expansion.
    Operand order is preserved for the fixed decomposition.
    """
    a: int
    b: int
    routing_inserted: bool

    def __init__(self, a, b, routing_inserted):
        _stage1_ingest__stage1_routed_require_plain_anchor('RoutedSwap', a, 'anchor a')
        _stage1_ingest__stage1_routed_require_plain_anchor('RoutedSwap', b, 'anchor b')
        _stage1_ingest__stage1_routed_require_distinct_pair('RoutedSwap', a, b)
        if type(routing_inserted) is not bool:
            raise _stage1_ingest__stage1_routed_sve('RoutedSwap', 'M3-ROUTED-SWAP-MARKER', f'routing_inserted must be an exact bool, not {type(routing_inserted).__name__}; N_SWAP counts only SWAPs inserted by Stage-1 routing (thesis:600)')
        object.__setattr__(self, 'a', a)
        object.__setattr__(self, 'b', b)
        object.__setattr__(self, 'routing_inserted', routing_inserted)


@dataclass(frozen=True)
class RoutedBarrier:
    """One explicit routing/decomposition barrier over physical anchors.

    Inert at T2: stored verbatim, never a gate, never resource-consuming,
    never dropped or reordered. Its only semantics — closing
    CZ-commutation blocks and contributing dependencies to the fixed
    precedence construction (thesis:616/763/766) — are realised at T4.
    The anchor scope is explicit and nonempty: an implicit-scope barrier
    has no defined meaning at this boundary, so the constructing adapter
    must materialise the anchor set rather than rely on a convention.
    Anchor order is preserved verbatim; anchors are pairwise distinct.
    Never serialized, never hashed (M3-D001).
    """
    anchors: tuple

    def __init__(self, anchors):
        try:
            anchors_tuple = tuple(anchors)
        except TypeError:
            raise _stage1_ingest__stage1_routed_sve('RoutedBarrier', 'M3-ROUTED-BARRIER-ANCHORS', 'anchors must be an ordered iterable of plain ints') from None
        if len(anchors_tuple) == 0:
            raise _stage1_ingest__stage1_routed_sve('RoutedBarrier', 'M3-ROUTED-BARRIER-ANCHORS', 'a barrier names its anchors explicitly and nonemptily; an implicit-scope barrier has no defined meaning at this boundary — refused rather than guessed')
        for anchor in anchors_tuple:
            _stage1_ingest__stage1_routed_require_plain_anchor('RoutedBarrier', anchor, 'each anchor')
        for position, anchor in enumerate(anchors_tuple):
            if anchor in anchors_tuple[:position]:
                raise _stage1_ingest__stage1_routed_sve('RoutedBarrier', 'M3-ROUTED-OPERAND-DISTINCT', f'anchor {anchor} repeats within one barrier')
        object.__setattr__(self, 'anchors', anchors_tuple)


_stage1_ingest__stage1_routed_ROUTED_OP_TYPES = (RoutedOneQubit, RoutedTwoQubit, RoutedSwap, RoutedBarrier)


@dataclass(frozen=True)
class RoutedCircuitData:
    """Immutable plain routed input; declared logical IDs and all pair/order data stay intact.
    
    placement_pairs and ops retain supplied order. provenance retains printable
    ASCII pairs and rejects duplicate keys. Construction validates shape only;
    architecture binding, provenance-key membership, and placement admission are
    validate_stage1's responsibility. This record is not canonical state.
    """
    n_logical_qubits: int
    placement_pairs: tuple
    ops: tuple
    provenance: tuple

    def __init__(self, n_logical_qubits, placement_pairs, ops, provenance=()):
        if type(n_logical_qubits) is not int:
            raise _stage1_ingest__stage1_routed_sve('RoutedCircuitData', 'M3-ROUTED-COUNT', f'n_logical_qubits must be a plain int, not {type(n_logical_qubits).__name__} (M3-D003)')
        if n_logical_qubits < 0:
            raise _stage1_ingest__stage1_routed_sve('RoutedCircuitData', 'M3-ROUTED-COUNT', 'n_logical_qubits must be >= 0')
        try:
            pairs_tuple = tuple(placement_pairs)
        except TypeError:
            raise _stage1_ingest__stage1_routed_sve('RoutedCircuitData', 'M3-ROUTED-PLACEMENT-SHAPE', 'placement_pairs must be an ordered iterable of (logical, physical) plain int pairs') from None
        for entry in pairs_tuple:
            if type(entry) is not tuple or len(entry) != 2:
                raise _stage1_ingest__stage1_routed_sve('RoutedCircuitData', 'M3-ROUTED-PLACEMENT-SHAPE', 'each placement entry must be an exact (logical, physical) 2-tuple')
            for component, what in zip(entry, ('logical id', 'physical id')):
                if type(component) is not int:
                    raise _stage1_ingest__stage1_routed_sve('RoutedCircuitData', 'M3-ROUTED-PLACEMENT-SHAPE', f'placement {what} must be a plain int, not {type(component).__name__} (M3-D003)')
                if component < 0:
                    raise _stage1_ingest__stage1_routed_sve('RoutedCircuitData', 'M3-ROUTED-PLACEMENT-SHAPE', f'placement {what} must be >= 0')
        try:
            ops_tuple = tuple(ops)
        except TypeError:
            raise _stage1_ingest__stage1_routed_sve('RoutedCircuitData', 'M3-ROUTED-OPS-SHAPE', 'ops must be an ordered iterable of routed-operation records') from None
        for position, op in enumerate(ops_tuple):
            if type(op) not in _stage1_ingest__stage1_routed_ROUTED_OP_TYPES:
                raise _stage1_ingest__stage1_routed_sve('RoutedCircuitData', 'M3-ROUTED-OP-KIND', f'ops[{position}] must be exactly one of the closed routed-operation union (RoutedOneQubit, RoutedTwoQubit, RoutedSwap, RoutedBarrier), not {type(op).__name__}; the union is closed and extension is a recorded act')
        try:
            provenance_tuple = tuple(provenance)
        except TypeError:
            raise _stage1_ingest__stage1_routed_sve('RoutedCircuitData', 'M3-ROUTED-PROVENANCE-SHAPE', 'provenance must be an ordered iterable of (key, value) printable-ASCII string pairs') from None
        for entry in provenance_tuple:
            if type(entry) is not tuple or len(entry) != 2:
                raise _stage1_ingest__stage1_routed_sve('RoutedCircuitData', 'M3-ROUTED-PROVENANCE-SHAPE', 'each provenance entry must be an exact (key, value) 2-tuple')
            key, value = entry
            if type(key) is not str or len(key) == 0 or (not _stage1_ingest__stage1_routed_is_printable_ascii(key)):
                raise _stage1_ingest__stage1_routed_sve('RoutedCircuitData', 'M3-ROUTED-PROVENANCE-SHAPE', 'each provenance key must be a nonempty printable-ASCII plain str')
            if type(value) is not str or not _stage1_ingest__stage1_routed_is_printable_ascii(value):
                raise _stage1_ingest__stage1_routed_sve('RoutedCircuitData', 'M3-ROUTED-PROVENANCE-VALUE', 'each provenance value must be a printable-ASCII plain str (audit-only, M1-D011)')
        seen_keys = []
        for key, _ in provenance_tuple:
            if key in seen_keys:
                raise _stage1_ingest__stage1_routed_sve('RoutedCircuitData', 'M3-ROUTED-PROVENANCE-DUPKEY', f'provenance key {key} appears twice')
            seen_keys.append(key)
        object.__setattr__(self, 'n_logical_qubits', n_logical_qubits)
        object.__setattr__(self, 'placement_pairs', pairs_tuple)
        object.__setattr__(self, 'ops', ops_tuple)
        object.__setattr__(self, 'provenance', provenance_tuple)


@dataclass(frozen=True)
class Stage1CheckOutcome:
    """Outcome of one admission check: code, status, deterministic detail.

    ``status`` is exactly ``"pass"`` or ``"fail"``. ``detail`` is a
    printable-ASCII diagnostic built only from exact scalars; empty for a
    pass. In-memory diagnostic record only (M3-D001).
    """
    code: str
    status: str
    detail: str

    def __post_init__(self):
        if self.code not in STAGE1_CHECK_CODES:
            raise _stage1_ingest__stage1_routed_sve('Stage1CheckOutcome', 'M3-S1-CHECK-CODE', 'outcome code must be one of the frozen STAGE1_CHECK_CODES')
        if self.status not in _stage1_ingest__stage1_routed_STATUSES:
            raise _stage1_ingest__stage1_routed_sve('Stage1CheckOutcome', 'M3-S1-CHECK-STATUS', 'outcome status is exactly pass or fail')
        if type(self.detail) is not str or not _stage1_ingest__stage1_routed_is_printable_ascii(self.detail):
            raise _stage1_ingest__stage1_routed_sve('Stage1CheckOutcome', 'M3-S1-CHECK-DETAIL', 'outcome detail must be a printable-ASCII string')


@dataclass(frozen=True)
class Stage1ValidationReport:
    """Complete admission report: one outcome per check, frozen order.

    Report-not-raise (M2-D013 shape): every check is evaluated, nothing
    short-circuits, and ``require_admissible`` is the only raising gate.
    In-memory diagnostic record only (M3-D001).
    """
    outcomes: tuple

    def __post_init__(self):
        try:
            outcome_tuple = tuple(self.outcomes)
        except TypeError:
            raise _stage1_ingest__stage1_routed_sve('Stage1ValidationReport', 'M3-S1-REPORT-SHAPE', 'outcomes must be an ordered iterable of Stage1CheckOutcome values') from None
        for outcome in outcome_tuple:
            if type(outcome) is not Stage1CheckOutcome:
                raise _stage1_ingest__stage1_routed_sve('Stage1ValidationReport', 'M3-S1-REPORT-SHAPE', f'outcomes must be Stage1CheckOutcome values, not {type(outcome).__name__}')
        if tuple((outcome.code for outcome in outcome_tuple)) != STAGE1_CHECK_CODES:
            raise _stage1_ingest__stage1_routed_sve('Stage1ValidationReport', 'M3-S1-REPORT-ORDER', 'a report carries exactly one outcome per frozen check code in STAGE1_CHECK_CODES order')
        object.__setattr__(self, 'outcomes', outcome_tuple)

    def outcome(self, code):
        """The outcome of one admission check code."""
        for outcome in self.outcomes:
            if outcome.code == code:
                return outcome
        raise _stage1_ingest__stage1_routed_sve('Stage1ValidationReport', 'M3-S1-CHECK-CODE', 'unknown check code; codes are the frozen STAGE1_CHECK_CODES')

    def failed_codes(self):
        """Codes of all failed checks, in frozen STAGE1_CHECK_CODES order."""
        return tuple((outcome.code for outcome in self.outcomes if outcome.status == _stage1_ingest__stage1_routed_STATUS_FAIL))

    @property
    def is_admissible(self) -> bool:
        """True when no admission check failed."""
        return not self.failed_codes()


def _stage1_ingest__stage1_routed_passed(code):
    return Stage1CheckOutcome(code=code, status=_stage1_ingest__stage1_routed_STATUS_PASS, detail='')


def _stage1_ingest__stage1_routed_failed(code, detail):
    return Stage1CheckOutcome(code=code, status=_stage1_ingest__stage1_routed_STATUS_FAIL, detail=detail)


def _stage1_ingest__stage1_routed_require_inputs(caller, data, topology_view):
    if type(data) is not RoutedCircuitData:
        raise _stage1_ingest__stage1_routed_sve(caller, 'M3-ROUTED-INPUT-TYPE', f'input must be exactly RoutedCircuitData, not {type(data).__name__}; foreign representations enter only through their own recorded boundary adapter (M3-D006)')
    if not isinstance(topology_view, _stage1_ingest__stage1_routed_TopologyView):
        raise _stage1_ingest__stage1_routed_sve(caller, 'M3-ROUTED-VIEW-TYPE', f'the topology argument must be the M2 TopologyView, not {type(topology_view).__name__}; M3 never rebuilds G_B')


def _stage1_ingest__stage1_routed_two_anchor_pairs(data):
    """(position, a, b) for every RoutedTwoQubit and RoutedSwap, in order."""
    pairs = []
    for position, op in enumerate(data.ops):
        if type(op) in (RoutedTwoQubit, RoutedSwap):
            pairs.append((position, op.a, op.b))
    return pairs


def _stage1_ingest__stage1_routed_op_anchors(op):
    if type(op) is RoutedOneQubit:
        return (op.anchor,)
    if type(op) in (RoutedTwoQubit, RoutedSwap):
        return (op.a, op.b)
    return op.anchors


def validate_stage1(data, topology_view):
    """The frozen Stage-1 admission checks, report-not-raise.

    Evaluates every ``STAGE1_CHECK_CODES`` check without short-circuiting
    against one structurally valid ``RoutedCircuitData`` and one frozen
    M2 ``TopologyView``. The G_B locality check consults only
    ``TopologyView.resolver_multiplicity`` (thesis:1338); pairs whose
    anchors already failed the anchor-domain check are reported there and
    skipped here, never repaired or rerouted.
    """
    _stage1_ingest__stage1_routed_require_inputs('validate_stage1', data, topology_view)
    n_qubits = topology_view.n_qubits
    outcomes = []
    declared = data.n_logical_qubits
    logical_keys = tuple((logical for logical, _ in data.placement_pairs))
    total_problems = []
    seen = []
    for logical in logical_keys:
        if logical >= declared:
            total_problems.append(f'logical id {logical} outside the declared domain 0..{declared - 1}')
        if logical in seen:
            total_problems.append(f'logical id {logical} placed twice')
        seen.append(logical)
    if len(logical_keys) < declared:
        missing = [value for value in range(declared) if value not in logical_keys]
        total_problems.append('unplaced logical ids ' + ','.join((str(value) for value in missing)) + ' (isolated logical qubits still require placement, M1-D006)')
    if total_problems:
        outcomes.append(_stage1_ingest__stage1_routed_failed('M3-S1-PLACEMENT-TOTAL', '; '.join(total_problems)))
    else:
        outcomes.append(_stage1_ingest__stage1_routed_passed('M3-S1-PLACEMENT-TOTAL'))
    physical_targets = tuple((physical for _, physical in data.placement_pairs))
    duplicates = []
    for position, physical in enumerate(physical_targets):
        if physical in physical_targets[:position] and physical not in duplicates:
            duplicates.append(physical)
    if duplicates:
        outcomes.append(_stage1_ingest__stage1_routed_failed('M3-S1-PLACEMENT-INJECTIVE', 'physical targets ' + ','.join((str(value) for value in duplicates)) + ' are shared; the placement is injective (thesis:1338)'))
    else:
        outcomes.append(_stage1_ingest__stage1_routed_passed('M3-S1-PLACEMENT-INJECTIVE'))
    bad_targets = [physical for physical in physical_targets if physical >= n_qubits]
    if bad_targets:
        outcomes.append(_stage1_ingest__stage1_routed_failed('M3-S1-PLACEMENT-DOMAIN', 'physical targets ' + ','.join((str(value) for value in bad_targets)) + f' outside the architecture domain 0..{n_qubits - 1}'))
    else:
        outcomes.append(_stage1_ingest__stage1_routed_passed('M3-S1-PLACEMENT-DOMAIN'))
    anchor_problems = []
    bad_positions = []
    for position, op in enumerate(data.ops):
        for anchor in _stage1_ingest__stage1_routed_op_anchors(op):
            if anchor >= n_qubits:
                anchor_problems.append(f'ops[{position}] anchor {anchor} outside the architecture domain 0..{n_qubits - 1}')
                if position not in bad_positions:
                    bad_positions.append(position)
    if anchor_problems:
        outcomes.append(_stage1_ingest__stage1_routed_failed('M3-S1-ANCHOR-DOMAIN', '; '.join(anchor_problems)))
    else:
        outcomes.append(_stage1_ingest__stage1_routed_passed('M3-S1-ANCHOR-DOMAIN'))
    locality_problems = []
    for position, a, b in _stage1_ingest__stage1_routed_two_anchor_pairs(data):
        if position in bad_positions:
            continue
        multiplicity = topology_view.resolver_multiplicity(_stage1_ingest__stage1_routed_PhysicalQubitId(a), _stage1_ingest__stage1_routed_PhysicalQubitId(b))
        if multiplicity == 0:
            locality_problems.append(f'ops[{position}] pair ({a}, {b}) is not local on G_B: resolver_multiplicity == 0 (thesis:1338); admission is refused, never repaired by routing')
    if locality_problems:
        outcomes.append(_stage1_ingest__stage1_routed_failed('M3-S1-GB-LOCALITY', '; '.join(locality_problems)))
    else:
        outcomes.append(_stage1_ingest__stage1_routed_passed('M3-S1-GB-LOCALITY'))
    unknown_keys = [key for key, _ in data.provenance if key not in _stage1_ingest__stage1_routed_M3_PROVENANCE_KEYS]
    if unknown_keys:
        outcomes.append(_stage1_ingest__stage1_routed_failed('M3-S1-PROVENANCE-KEYS', 'unknown provenance keys ' + ','.join(unknown_keys) + '; the key vocabulary is frozen M3_PROVENANCE_KEYS and extension is a recorded act (M1-D012)'))
    else:
        outcomes.append(_stage1_ingest__stage1_routed_passed('M3-S1-PROVENANCE-KEYS'))
    return Stage1ValidationReport(outcomes=tuple(outcomes))


@dataclass(frozen=True)
class Stage1IngestReport:
    """Admitted routed input with canonical Placement and audit CMap provenance.
    
    ops keeps emitted order; n_swap counts inserted SWAPs and is checked against
    those operations. Decomposition and Stage-2 metrics are not computed here.
    """
    placement: Placement
    ops: tuple
    provenance: CMap
    n_swap: int

    def __post_init__(self):
        if not isinstance(self.placement, _stage1_ingest__stage1_routed_Placement):
            raise _stage1_ingest__stage1_routed_sve('Stage1IngestReport', 'M3-ROUTED-REPORT-PLACEMENT', f'placement must be the M1 Placement value, not {type(self.placement).__name__} (no shadow placement)')
        try:
            ops_tuple = tuple(self.ops)
        except TypeError:
            raise _stage1_ingest__stage1_routed_sve('Stage1IngestReport', 'M3-ROUTED-REPORT-SHAPE', 'ops must be an ordered iterable of routed-operation records') from None
        for op in ops_tuple:
            if type(op) not in _stage1_ingest__stage1_routed_ROUTED_OP_TYPES:
                raise _stage1_ingest__stage1_routed_sve('Stage1IngestReport', 'M3-ROUTED-REPORT-SHAPE', f'ops must be members of the closed routed-operation union, not {type(op).__name__}')
        if not isinstance(self.provenance, _stage1_ingest__stage1_routed_CMap):
            raise _stage1_ingest__stage1_routed_sve('Stage1IngestReport', 'M3-ROUTED-REPORT-PROVENANCE', f'provenance must be the canonical M1 CMap, not {type(self.provenance).__name__}')
        for key, value in self.provenance.pairs:
            if not (isinstance(key, _stage1_ingest__stage1_routed_CStr) and isinstance(value, _stage1_ingest__stage1_routed_CStr)):
                raise _stage1_ingest__stage1_routed_sve('Stage1IngestReport', 'M3-ROUTED-REPORT-PROVENANCE', 'provenance must map CStr keys to CStr values (M1-D011)')
        if type(self.n_swap) is not int or self.n_swap < 0:
            raise _stage1_ingest__stage1_routed_sve('Stage1IngestReport', 'M3-ROUTED-REPORT-NSWAP', 'n_swap must be a plain nonnegative int')
        inserted = sum((1 for op in ops_tuple if type(op) is RoutedSwap and op.routing_inserted))
        if self.n_swap != inserted:
            raise _stage1_ingest__stage1_routed_sve('Stage1IngestReport', 'M3-ROUTED-REPORT-NSWAP', f'n_swap={self.n_swap} disagrees with the {inserted} routing-inserted SWAP records in ops; N_SWAP counts exactly the SWAPs inserted by Stage-1 routing (thesis:600)')
        object.__setattr__(self, 'ops', ops_tuple)


def require_admissible(data, topology_view):
    """The only raising Stage-1 admission gate.

    Runs ``validate_stage1``; raises ``StructuralValidationError``
    (rule ``M3-S1-ADMISSION-FAILED``) naming every failed check code in
    frozen order; otherwise builds the admitted ``Stage1IngestReport``
    through the existing M1 constructors only: the ``Placement`` from
    the verbatim placement pairs, the provenance ``CMap`` from the
    validated pairs, and the routing-inserted SWAP count.
    """
    report = validate_stage1(data, topology_view)
    failed = report.failed_codes()
    if failed:
        raise _stage1_ingest__stage1_routed_sve('require_admissible', 'M3-S1-ADMISSION-FAILED', 'failed checks: ' + ','.join(failed))
    placement = _stage1_ingest__stage1_routed_Placement(tuple(((_stage1_ingest__stage1_routed_LogicalQubitId(logical), _stage1_ingest__stage1_routed_PhysicalQubitId(physical)) for logical, physical in data.placement_pairs)))
    provenance = _stage1_ingest__stage1_routed_CMap(tuple(((_stage1_ingest__stage1_routed_CStr(key), _stage1_ingest__stage1_routed_CStr(value)) for key, value in data.provenance)))
    n_swap = sum((1 for op in data.ops if type(op) is RoutedSwap and op.routing_inserted))
    return Stage1IngestReport(placement=placement, ops=data.ops, provenance=provenance, n_swap=n_swap)


from mrdc.errors import UnresolvedSpecificationError as _stage1_compile__stage1_preprocess_UnresolvedSpecificationError
from mrdc.errors import _sve as _stage1_compile__stage1_preprocess_sve
from mrdc.model_instance import (
    MediatedCZ as _stage1_compile__stage1_preprocess_MediatedCZ,
    Original as _stage1_compile__stage1_preprocess_Original,
    PhysicalQubitId as _stage1_compile__stage1_preprocess_PhysicalQubitId,
    RoutedGateId as _stage1_compile__stage1_preprocess_RoutedGateId,
    SingleQubit as _stage1_compile__stage1_preprocess_SingleQubit,
    Stage2Gate as _stage1_compile__stage1_preprocess_Stage2Gate,
    SwapDerived as _stage1_compile__stage1_preprocess_SwapDerived,
)
_stage1_compile__stage1_preprocess_RoutedOneQubit = RoutedOneQubit
_stage1_compile__stage1_preprocess_RoutedSwap = RoutedSwap
_stage1_compile__stage1_preprocess_RoutedTwoQubit = RoutedTwoQubit
_stage1_compile__stage1_preprocess_Stage1IngestReport = Stage1IngestReport
_stage1_compile__stage1_preprocess_M3_PHASE_CLASS_OPS = M3_PHASE_CLASS_OPS
_stage1_compile__stage1_preprocess_M3_STAGE2_1Q_OPS = M3_STAGE2_1Q_OPS
_stage1_compile__stage1_preprocess_M3_TRANSFORMS = M3_TRANSFORMS
_stage1_compile__stage1_preprocess_SWAP_DECOMPOSITION_TRANSFORM = SWAP_DECOMPOSITION_TRANSFORM
SWAP_FRAGMENT_LAYOUT = (('h', 'b'), ('cz', 'ab'), ('h', 'b'), ('h', 'a'), ('cz', 'ab'), ('h', 'a'), ('h', 'b'), ('cz', 'ab'), ('h', 'b'))


def _stage1_compile__stage1_preprocess_stage2_1q_signature(label):
    """The declared parameter count of a materialised 1Q label, else None."""
    for entry_label, n_params in _stage1_compile__stage1_preprocess_M3_STAGE2_1Q_OPS:
        if entry_label == label:
            return n_params
    return None


@dataclass(frozen=True)
class RetainedBarrier:
    """One retained routing/decomposition barrier, positioned in the
    emitted Stage-2 gate stream.

    ``position`` is the number of Stage-2 gates emitted before the
    barrier: the barrier separates gates with ``gate_id < position`` from
    gates with ``gate_id >= position``. ``anchors`` is the verbatim
    anchor tuple of the source ``RoutedBarrier``. Barriers contribute
    only to the fixed precedence construction (thesis:616) — realised at
    T4, not here. Never serialized, never hashed (M3-D001).
    """
    position: int
    anchors: tuple

    def __post_init__(self):
        if type(self.position) is not int or self.position < 0:
            raise _stage1_compile__stage1_preprocess_sve('RetainedBarrier', 'M3-PREP-BARRIER-SHAPE', 'position must be a plain nonnegative int')
        try:
            anchors_tuple = tuple(self.anchors)
        except TypeError:
            raise _stage1_compile__stage1_preprocess_sve('RetainedBarrier', 'M3-PREP-BARRIER-SHAPE', 'anchors must be an ordered iterable of plain ints') from None
        if len(anchors_tuple) == 0:
            raise _stage1_compile__stage1_preprocess_sve('RetainedBarrier', 'M3-PREP-BARRIER-SHAPE', 'a retained barrier names at least one anchor (M3-D018)')
        for anchor in anchors_tuple:
            if type(anchor) is not int or anchor < 0:
                raise _stage1_compile__stage1_preprocess_sve('RetainedBarrier', 'M3-PREP-BARRIER-SHAPE', 'each anchor must be a plain nonnegative int')
        object.__setattr__(self, 'anchors', anchors_tuple)


@dataclass(frozen=True)
class PreprocessResult:
    """Ordered emitted gates, positional barriers, inserted-SWAP count, and trace.
    
    Gate IDs are dense in emitted order; barrier positions are nondecreasing.
    n_swap is reconstructed from SwapDerived fragments. transforms is the ordered
    vocabulary subsequence actually applied, not the frozen preprocessing policy.
    """
    gates: tuple
    barriers: tuple
    n_swap: int
    transforms: tuple

    def __post_init__(self):
        try:
            gates_tuple = tuple(self.gates)
        except TypeError:
            raise _stage1_compile__stage1_preprocess_sve('PreprocessResult', 'M3-PREP-RESULT-SHAPE', 'gates must be an ordered iterable of Stage2Gate values') from None
        for gate in gates_tuple:
            if type(gate) is not _stage1_compile__stage1_preprocess_Stage2Gate:
                raise _stage1_compile__stage1_preprocess_sve('PreprocessResult', 'M3-PREP-RESULT-SHAPE', f'gates must be M1 Stage2Gate values, not {type(gate).__name__} (M3-D001: no shadow gate type)')
        for position, gate in enumerate(gates_tuple):
            if gate.gate_id.value != position:
                raise _stage1_compile__stage1_preprocess_sve('PreprocessResult', 'M3-PREP-GATE-ID-DENSE', f'gates[{position}] carries gate_id {gate.gate_id.value}; gate ids are dense 0..n-1 in emission order (M1-D005)')
        try:
            barriers_tuple = tuple(self.barriers)
        except TypeError:
            raise _stage1_compile__stage1_preprocess_sve('PreprocessResult', 'M3-PREP-RESULT-SHAPE', 'barriers must be an ordered iterable of RetainedBarrier values') from None
        previous_position = 0
        for barrier in barriers_tuple:
            if type(barrier) is not RetainedBarrier:
                raise _stage1_compile__stage1_preprocess_sve('PreprocessResult', 'M3-PREP-RESULT-SHAPE', f'barriers must be RetainedBarrier values, not {type(barrier).__name__}')
            if barrier.position < previous_position:
                raise _stage1_compile__stage1_preprocess_sve('PreprocessResult', 'M3-PREP-BARRIER-SHAPE', 'retained-barrier positions are nondecreasing in emission order')
            if barrier.position > len(gates_tuple):
                raise _stage1_compile__stage1_preprocess_sve('PreprocessResult', 'M3-PREP-BARRIER-SHAPE', f'retained-barrier position {barrier.position} exceeds the emitted gate count {len(gates_tuple)}')
            previous_position = barrier.position
        if type(self.n_swap) is not int or self.n_swap < 0:
            raise _stage1_compile__stage1_preprocess_sve('PreprocessResult', 'M3-PREP-NSWAP', 'n_swap must be a plain nonnegative int')
        derived_fragments = [gate for gate in gates_tuple if type(gate.provenance) is _stage1_compile__stage1_preprocess_SwapDerived]
        derived_indices = []
        for gate in derived_fragments:
            if gate.provenance.swap_index not in derived_indices:
                derived_indices.append(gate.provenance.swap_index)
        if len(derived_fragments) != 9 * self.n_swap or len(derived_indices) != self.n_swap:
            raise _stage1_compile__stage1_preprocess_sve('PreprocessResult', 'M3-PREP-NSWAP', f'n_swap={self.n_swap} disagrees with the emitted SwapDerived fragments ({len(derived_fragments)} fragments over {len(derived_indices)} distinct swap indices); each routing-inserted SWAP emits exactly nine SwapDerived fragments (M3-D019)')
        try:
            transforms_tuple = tuple(self.transforms)
        except TypeError:
            raise _stage1_compile__stage1_preprocess_sve('PreprocessResult', 'M3-PREP-TRANSFORMS', 'transforms must be an ordered iterable of ASCII names') from None
        cursor = 0
        for name in transforms_tuple:
            if type(name) is not str:
                raise _stage1_compile__stage1_preprocess_sve('PreprocessResult', 'M3-PREP-TRANSFORMS', 'each transform name must be a plain str')
            while cursor < len(_stage1_compile__stage1_preprocess_M3_TRANSFORMS) and _stage1_compile__stage1_preprocess_M3_TRANSFORMS[cursor] != name:
                cursor += 1
            if cursor >= len(_stage1_compile__stage1_preprocess_M3_TRANSFORMS):
                raise _stage1_compile__stage1_preprocess_sve('PreprocessResult', 'M3-PREP-TRANSFORMS', f'transform name {name} is not an in-order member of the frozen M3_TRANSFORMS vocabulary; extension is a recorded act (M1-D012)')
            cursor += 1
        object.__setattr__(self, 'gates', gates_tuple)
        object.__setattr__(self, 'barriers', barriers_tuple)
        object.__setattr__(self, 'transforms', transforms_tuple)


def _stage1_compile__stage1_preprocess_emit_swap_fragments(gates, a, b, provenance_for):
    """Append the nine M3-D019 fragments for one RoutedSwap(a, b)."""
    for fragment_position, (kind, target) in enumerate(SWAP_FRAGMENT_LAYOUT):
        if kind == 'h':
            anchor = b if target == 'b' else a
            gate_kind = _stage1_compile__stage1_preprocess_SingleQubit(_stage1_compile__stage1_preprocess_PhysicalQubitId(anchor), 'h', ())
        else:
            gate_kind = _stage1_compile__stage1_preprocess_MediatedCZ(_stage1_compile__stage1_preprocess_PhysicalQubitId(a), _stage1_compile__stage1_preprocess_PhysicalQubitId(b))
        gates.append(_stage1_compile__stage1_preprocess_Stage2Gate(gate_id=_stage1_compile__stage1_preprocess_RoutedGateId(len(gates)), kind=gate_kind, provenance=provenance_for(fragment_position)))


def preprocess_routed(report):
    """Expand one admitted Stage-1 report in emitted order.
    
    2Q operations become mediated CZ, materialized 1Q operations become pulses,
    SWAPs expand through the fixed nine-fragment table, and barriers retain their
    positions. No cancellation/reordering occurs. Frame-class labels fail closed.
    """
    if type(report) is not _stage1_compile__stage1_preprocess_Stage1IngestReport:
        raise _stage1_compile__stage1_preprocess_sve('preprocess_routed', 'M3-PREP-INPUT-TYPE', f'input must be the admitted Stage1IngestReport produced by require_admissible, not {type(report).__name__}; the T2 admission gate is never bypassed')
    gates = []
    barriers = []
    swap_counter = 0
    n_swap = 0
    for op in report.ops:
        if type(op) is _stage1_compile__stage1_preprocess_RoutedOneQubit:
            if op.label in _stage1_compile__stage1_preprocess_M3_PHASE_CLASS_OPS:
                raise _stage1_compile__stage1_preprocess_UnresolvedSpecificationError(unresolved_id='M3-U-1Q-FRAME-POLICY', owner_milestone='r19-freeze-gate', interface='stage1.preprocess.preprocess_routed', detail=f'routed operation label {op.label} is in the diagonal/frame class whose virtual-vs-materialised rule Appendix A row r19 declares pending (concrete backend/pass versions, frozen before oracle qualification or production Stage-2 inputs); M3 refuses rather than decides (M3-D012), and no partial result is produced')
            n_params = _stage1_compile__stage1_preprocess_stage2_1q_signature(op.label)
            if n_params is None:
                raise _stage1_compile__stage1_preprocess_sve('preprocess_routed', 'M3-PREP-UNKNOWN-LABEL', f'routed 1Q label {op.label} is neither a materialised Stage-2 pulse (M3_STAGE2_1Q_OPS) nor a declared diagonal/frame-class label; it is refused, never dropped or guessed — vocabulary extension is a recorded act (M1-D012)')
            if len(op.params) != n_params:
                raise _stage1_compile__stage1_preprocess_sve('preprocess_routed', 'M3-PREP-PARAM-COUNT', f'label {op.label} declares {n_params} parameters, got {len(op.params)}')
            gates.append(_stage1_compile__stage1_preprocess_Stage2Gate(gate_id=_stage1_compile__stage1_preprocess_RoutedGateId(len(gates)), kind=_stage1_compile__stage1_preprocess_SingleQubit(_stage1_compile__stage1_preprocess_PhysicalQubitId(op.anchor), op.label, op.params), provenance=_stage1_compile__stage1_preprocess_Original()))
        elif type(op) is _stage1_compile__stage1_preprocess_RoutedTwoQubit:
            gates.append(_stage1_compile__stage1_preprocess_Stage2Gate(gate_id=_stage1_compile__stage1_preprocess_RoutedGateId(len(gates)), kind=_stage1_compile__stage1_preprocess_MediatedCZ(_stage1_compile__stage1_preprocess_PhysicalQubitId(op.a), _stage1_compile__stage1_preprocess_PhysicalQubitId(op.b)), provenance=_stage1_compile__stage1_preprocess_Original()))
        elif type(op) is _stage1_compile__stage1_preprocess_RoutedSwap:
            swap_index = swap_counter
            swap_counter += 1
            if op.routing_inserted:
                n_swap += 1

                def provenance_for(fragment_position, index=swap_index):
                    return _stage1_compile__stage1_preprocess_SwapDerived(swap_index=index, fragment_position=fragment_position)
            else:

                def provenance_for(fragment_position):
                    return _stage1_compile__stage1_preprocess_Original()
            _stage1_compile__stage1_preprocess_emit_swap_fragments(gates, op.a, op.b, provenance_for)
        else:
            barriers.append(RetainedBarrier(position=len(gates), anchors=op.anchors))
    return PreprocessResult(gates=tuple(gates), barriers=tuple(barriers), n_swap=n_swap, transforms=(_stage1_compile__stage1_preprocess_SWAP_DECOMPOSITION_TRANSFORM,) if swap_counter else ())


from fractions import Fraction
from mrdc.errors import _sve as _stage1_compile__stage1_precedence_sve
from mrdc.model_instance import (
    MediatedCZ as _stage1_compile__stage1_precedence_MediatedCZ,
    PhysicalQubitId as _stage1_compile__stage1_precedence_PhysicalQubitId,
    ResonatorId as _stage1_compile__stage1_precedence_ResonatorId,
    RoutedGateId as _stage1_compile__stage1_precedence_RoutedGateId,
    Stage2DAG as _stage1_compile__stage1_precedence_Stage2DAG,
    SwapDerived as _stage1_compile__stage1_precedence_SwapDerived,
)
_stage1_compile__stage1_precedence_PreprocessResult = PreprocessResult
from mrdc.topology import TopologyView as _stage1_compile__stage1_precedence_TopologyView
_stage1_compile__stage1_precedence_FRAGMENT_EDGES = ((0, 1), (1, 2), (2, 4), (4, 6), (6, 7), (7, 8), (1, 3), (3, 4), (4, 5), (5, 7))


def _stage1_compile__stage1_precedence_gate_support_values(gate):
    """Ascending plain-int anchor support of one Stage2Gate."""
    if type(gate.kind) is _stage1_compile__stage1_precedence_MediatedCZ:
        return tuple((anchor.value for anchor in gate.kind.anchors))
    return (gate.kind.anchor.value,)


class _stage1_precedence_WireState:
    """Per-wire scan state (internal, mutable only during the scan)."""
    __slots__ = ('block', 'last_blocker', 'pending')

    def __init__(self):
        self.block = []
        self.last_blocker = None
        self.pending = []


def build_stage2_dag(result):
    """The deterministic wire scan: T3 result -> frozen M1 Stage2DAG@1.

    Consumes the emitted gate stream and the retained barriers of one
    ``PreprocessResult`` and emits the direct-dependency edge set under
    the frozen generating rule; ``Stage2DAG`` then enforces its own
    canonical invariants (dense ids, sorted deduplicated edges,
    acyclicity). Every edge points from a lower to a higher gate id by
    construction, so the frozen emission order is a linear extension of
    the reachability relation P by construction as well.
    """
    if type(result) is not _stage1_compile__stage1_precedence_PreprocessResult:
        raise _stage1_compile__stage1_precedence_sve('build_stage2_dag', 'M3-PREC-INPUT-TYPE', f'input must be the T3 PreprocessResult, not {type(result).__name__}; the T3 preprocessing pass is never bypassed')
    gates = result.gates
    supports = tuple((_stage1_compile__stage1_precedence_gate_support_values(gate) for gate in gates))
    states = {}

    def state_of(wire):
        if wire not in states:
            states[wire] = _stage1_precedence_WireState()
        return states[wire]
    edges = []
    edge_seen = set()

    def emit(u, v):
        if (u, v) not in edge_seen:
            edge_seen.add((u, v))
            edges.append((u, v))

    def close_with_barrier(wire):
        st = state_of(wire)
        if st.block:
            st.pending = st.block
            st.block = []
            st.last_blocker = None
        elif st.last_blocker is not None:
            st.pending = [st.last_blocker]
            st.last_blocker = None
    barrier_cursor = 0
    barriers = result.barriers
    for index in range(len(gates) + 1):
        while barrier_cursor < len(barriers) and barriers[barrier_cursor].position == index:
            for wire in barriers[barrier_cursor].anchors:
                close_with_barrier(wire)
            barrier_cursor += 1
        if index == len(gates):
            break
        gate = gates[index]
        mediated = type(gate.kind) is _stage1_compile__stage1_precedence_MediatedCZ
        for wire in supports[index]:
            st = state_of(wire)
            if mediated:
                if st.pending:
                    for pred in st.pending:
                        emit(pred, index)
                elif st.last_blocker is not None:
                    emit(st.last_blocker, index)
                st.block.append(index)
            else:
                if st.block:
                    for member in st.block:
                        emit(member, index)
                elif st.pending:
                    for pred in st.pending:
                        emit(pred, index)
                elif st.last_blocker is not None:
                    emit(st.last_blocker, index)
                st.block = []
                st.pending = []
                st.last_blocker = index
    for index, gate in enumerate(gates):
        provenance = gate.provenance
        if type(provenance) is _stage1_compile__stage1_precedence_SwapDerived and provenance.fragment_position == 0:
            base = index
            for offset_from, offset_to in _stage1_compile__stage1_precedence_FRAGMENT_EDGES:
                if (base + offset_from, base + offset_to) not in edge_seen:
                    raise _stage1_compile__stage1_precedence_sve('build_stage2_dag', 'M3-PREC-FRAGMENT-CONSISTENCY', f'the wire scan failed to imply the frozen M3-D019 intra-fragment dependency ({offset_from} -> {offset_to}) of the SWAP at gate {base}; the fragment semantics are never weakened')
    return _stage1_compile__stage1_precedence_Stage2DAG(gates=gates, deps=tuple(((_stage1_compile__stage1_precedence_RoutedGateId(u), _stage1_compile__stage1_precedence_RoutedGateId(v)) for u, v in edges)), n_swap=result.n_swap, preprocessing=result.transforms)


class PrecedenceView:
    """Deterministic M4-M8 precedence/diagnostic query surface (T4).

    Computed once at construction from one frozen ``Stage2DAG@1`` and one
    frozen M2 ``TopologyView``; holds no mutable state afterwards. Every
    returned sequence is an explicitly ordered tuple; every value is an
    exact ``int`` or ``Fraction``. ``precedes`` is reachability of the
    direct-dependency DAG (the strict partial order P); the frozen
    emission order is one specific, externally supplied linear extension
    of P — asserted here, never derived — and no method computes a
    canonical topological sort (M3-D010). Never serialized, never hashed
    (M3-D001).
    """
    __slots__ = ('_dag', '_view', '_n', '_supports', '_mediated', '_descendants', '_succs', '_preds', '_resolver_sets', '_g1', '_g2', '_e_int', '_v_int', '_q_route', '_r_route', '_f_multi', '_f_comm')

    def __init__(self, dag, topology_view):
        if not isinstance(dag, _stage1_compile__stage1_precedence_Stage2DAG):
            raise _stage1_compile__stage1_precedence_sve('PrecedenceView', 'M3-PREC-VIEW-INPUT', f'dag must be the M1 Stage2DAG value, not {type(dag).__name__}')
        if not isinstance(topology_view, _stage1_compile__stage1_precedence_TopologyView):
            raise _stage1_compile__stage1_precedence_sve('PrecedenceView', 'M3-PREC-VIEW-TOPOLOGY', f'the topology argument must be the M2 TopologyView, not {type(topology_view).__name__}; M3 never rebuilds topology')
        n = len(dag.gates)
        supports = tuple((_stage1_compile__stage1_precedence_gate_support_values(gate) for gate in dag.gates))
        n_qubits = topology_view.n_qubits
        for index, support in enumerate(supports):
            for wire in support:
                if wire >= n_qubits:
                    raise _stage1_compile__stage1_precedence_sve('PrecedenceView', 'M3-PREC-ANCHOR-DOMAIN', f'gate {index} anchor {wire} outside the architecture domain 0..{n_qubits - 1}; the view binds one DAG to one architecture')
        succs = [[] for _ in range(n)]
        preds = [[] for _ in range(n)]
        for pred, succ in dag.deps:
            succs[pred.value].append(succ.value)
            preds[succ.value].append(pred.value)
        for index in range(n):
            succs[index].sort()
            preds[index].sort()
        for pred, succ in dag.deps:
            if not pred.value < succ.value:
                raise _stage1_compile__stage1_precedence_sve('PrecedenceView', 'M3-PREC-LINEAR-EXTENSION', f'direct edge ({pred.value} -> {succ.value}) contradicts the frozen emission order; the routed order must be a linear extension of P (thesis:1330)')
        descendants = [0] * n
        for index in range(n - 1, -1, -1):
            mask = 0
            for succ in succs[index]:
                mask |= 1 << succ | descendants[succ]
            descendants[index] = mask
        mediated = tuple((index for index in range(n) if type(dag.gates[index].kind) is _stage1_compile__stage1_precedence_MediatedCZ))
        g2 = len(mediated)
        g1 = n - g2
        resolver_sets = {}
        for index in mediated:
            u, v = supports[index]
            resolver_sets[index] = topology_view.resolver_set(_stage1_compile__stage1_precedence_PhysicalQubitId(u), _stage1_compile__stage1_precedence_PhysicalQubitId(v))
        e_int_values = sorted({supports[index] for index in mediated})
        v_int_values = sorted({wire for pair in e_int_values for wire in pair})
        q_route_values = sorted({wire for support in supports for wire in support})
        r_route_values = sorted({resonator.value for index in mediated for resonator in resolver_sets[index]})
        if g2 == 0:
            f_multi = None
        else:
            multi = sum((1 for index in mediated if len(resolver_sets[index]) >= 2))
            f_multi = Fraction(multi, g2)
        share_pairs = 0
        free_pairs = 0
        for left_position in range(g2):
            left = mediated[left_position]
            for right_position in range(left_position + 1, g2):
                right = mediated[right_position]
                if any((wire in supports[right] for wire in supports[left])):
                    share_pairs += 1
                    ordered = bool(descendants[left] >> right & 1) or bool(descendants[right] >> left & 1)
                    if not ordered:
                        free_pairs += 1
        f_comm = None if share_pairs == 0 else Fraction(free_pairs, share_pairs)
        object.__setattr__(self, '_dag', dag)
        object.__setattr__(self, '_view', topology_view)
        object.__setattr__(self, '_n', n)
        object.__setattr__(self, '_supports', supports)
        object.__setattr__(self, '_mediated', mediated)
        object.__setattr__(self, '_descendants', tuple(descendants))
        object.__setattr__(self, '_succs', tuple((tuple(s) for s in succs)))
        object.__setattr__(self, '_preds', tuple((tuple(p) for p in preds)))
        object.__setattr__(self, '_resolver_sets', resolver_sets)
        object.__setattr__(self, '_g1', g1)
        object.__setattr__(self, '_g2', g2)
        object.__setattr__(self, '_e_int', tuple(e_int_values))
        object.__setattr__(self, '_v_int', tuple(v_int_values))
        object.__setattr__(self, '_q_route', tuple(q_route_values))
        object.__setattr__(self, '_r_route', tuple(r_route_values))
        object.__setattr__(self, '_f_multi', f_multi)
        object.__setattr__(self, '_f_comm', f_comm)

    def __setattr__(self, name, value):
        raise _stage1_compile__stage1_precedence_sve('PrecedenceView', 'M3-PREC-IMMUTABLE', 'the precedence view is immutable after construction')

    def _require_gate(self, value, what):
        if not isinstance(value, _stage1_compile__stage1_precedence_RoutedGateId):
            raise _stage1_compile__stage1_precedence_sve('PrecedenceView', 'M3-PREC-GATE-ID', f'{what} must be RoutedGateId, not {type(value).__name__}')
        if value.value >= self._n:
            raise _stage1_compile__stage1_precedence_sve('PrecedenceView', 'M3-PREC-GATE-ID', f'{what} {value.value} outside the declared gate domain 0..{self._n - 1}')
        return value.value

    def precedes(self, g, h) -> bool:
        """(g, h) in P: reachability of the direct-dependency DAG."""
        left = self._require_gate(g, 'gate g')
        right = self._require_gate(h, 'gate h')
        return bool(self._descendants[left] >> right & 1)

    def incomparable(self, g, h) -> bool:
        """Neither (g, h) nor (h, g) in P — the case-(ix) oracle."""
        left = self._require_gate(g, 'gate g')
        right = self._require_gate(h, 'gate h')
        if left == right:
            raise _stage1_compile__stage1_precedence_sve('PrecedenceView', 'M3-PREC-GATE-DISTINCT', 'incomparability is a relation between two distinct gates')
        return not (bool(self._descendants[left] >> right & 1) or bool(self._descendants[right] >> left & 1))

    def direct_successors(self, g):
        index = self._require_gate(g, 'gate')
        return tuple((_stage1_compile__stage1_precedence_RoutedGateId(value) for value in self._succs[index]))

    def direct_predecessors(self, g):
        index = self._require_gate(g, 'gate')
        return tuple((_stage1_compile__stage1_precedence_RoutedGateId(value) for value in self._preds[index]))

    def emission_order(self):
        """The FROZEN routed/emission order: dense gate-id order.

        An externally supplied linear extension of P — never a sort
        computed from the DAG (M3-D010).
        """
        return tuple((_stage1_compile__stage1_precedence_RoutedGateId(index) for index in range(self._n)))

    def is_linear_extension(self, order) -> bool:
        """Whether a supplied total order is a linear extension of P.

        An assertion about the supplied order, never a derivation of one.
        The input must be a permutation of the declared gate ids.
        """
        try:
            order_tuple = tuple(order)
        except TypeError:
            raise _stage1_compile__stage1_precedence_sve('PrecedenceView', 'M3-PREC-ORDER-SHAPE', 'order must be an ordered iterable of RoutedGateId values') from None
        if len(order_tuple) != self._n:
            raise _stage1_compile__stage1_precedence_sve('PrecedenceView', 'M3-PREC-ORDER-SHAPE', f'order has {len(order_tuple)} entries for {self._n} gates')
        position = [-1] * self._n
        for slot, gate in enumerate(order_tuple):
            index = self._require_gate(gate, 'order entry')
            if position[index] != -1:
                raise _stage1_compile__stage1_precedence_sve('PrecedenceView', 'M3-PREC-ORDER-SHAPE', f'gate {index} appears twice; order must be a permutation of the gate ids')
            position[index] = slot
        for pred, succ in self._dag.deps:
            if position[pred.value] >= position[succ.value]:
                return False
        return True

    @property
    def g1(self) -> int:
        """|G_1|: materialised routed single-qubit gates."""
        return self._g1

    @property
    def g2(self) -> int:
        """|G_2|: resonator-mediated routed two-qubit gates."""
        return self._g2

    @property
    def n_swap(self) -> int:
        """N_SWAP: routing-inserted SWAPs (thesis:600)."""
        return self._dag.n_swap

    @property
    def g_swap(self) -> int:
        """g_swap = 3 * N_SWAP (eq:gswap)."""
        return 3 * self._dag.n_swap

    @property
    def t_safe(self) -> int:
        """T_safe = max(1, g1 + 3*g2) (eq:Tsafe)."""
        return max(1, self._g1 + 3 * self._g2)

    def mediated_gates(self):
        return tuple((_stage1_compile__stage1_precedence_RoutedGateId(index) for index in self._mediated))

    def support(self, g):
        index = self._require_gate(g, 'gate')
        return tuple((_stage1_compile__stage1_precedence_PhysicalQubitId(value) for value in self._supports[index]))

    def resolver_set(self, g):
        """R_g for a mediated gate, delegated to the M2 TopologyView."""
        index = self._require_gate(g, 'gate')
        if index not in self._resolver_sets:
            raise _stage1_compile__stage1_precedence_sve('PrecedenceView', 'M3-PREC-MEDIATED-ONLY', f'gate {index} is a single-qubit gate; compatible resolver sets are defined for mediated gates only')
        return self._resolver_sets[index]

    def e_int(self):
        """E_int: routed interaction edges, ascending (thesis:1106)."""
        return tuple(((_stage1_compile__stage1_precedence_PhysicalQubitId(u), _stage1_compile__stage1_precedence_PhysicalQubitId(v)) for u, v in self._e_int))

    def v_int(self):
        """V_int: anchors incident to a routed interaction, ascending."""
        return tuple((_stage1_compile__stage1_precedence_PhysicalQubitId(value) for value in self._v_int))

    def q_route(self):
        """Q_route: anchors in at least one routed operation, ascending."""
        return tuple((_stage1_compile__stage1_precedence_PhysicalQubitId(value) for value in self._q_route))

    def r_route(self):
        """R_route: resonators resolving at least one mediated gate."""
        return tuple((_stage1_compile__stage1_precedence_ResonatorId(value) for value in self._r_route))

    @property
    def f_multi(self):
        """F_multi (thesis:1674); None when g2 == 0 (not applicable)."""
        return self._f_multi

    @property
    def f_comm(self):
        """F_comm (eq:fcomm); None when S_share is empty."""
        return self._f_comm


def precedence_view(dag, topology_view) -> PrecedenceView:
    """The derived precedence view of one Stage2DAG on one architecture."""
    return PrecedenceView(dag, topology_view)


from mrdc.errors import _sve as _stage1_compile__stage1_instance_sve
from mrdc.model_instance import Stage2Instance as _stage1_compile__stage1_instance_Stage2Instance
_stage1_compile__stage1_instance_Stage1IngestReport = Stage1IngestReport


def build_instance(architecture, ingest, dag):
    """Assemble the frozen M1 ``Stage2Instance@1``.

    ``architecture`` is the M1 ``Architecture`` (for retained patches:
    ``retained_patch(pid).architecture``); ``ingest`` is the admitted T2
    ``Stage1IngestReport`` — the only placement source, so no placement
    can reach an instance without passing the Stage-1 admission gate;
    ``dag`` is the T4 ``Stage2DAG``. All cross-object validation
    (placement domain, anchor domain, nonempty resolver sets) and the
    ``architecture_hash`` computation happen inside the frozen M1
    constructor — the single H_B path.
    """
    if type(ingest) is not _stage1_compile__stage1_instance_Stage1IngestReport:
        raise _stage1_compile__stage1_instance_sve('build_instance', 'M3-INSTANCE-INGEST-TYPE', f'ingest must be the admitted Stage1IngestReport produced by require_admissible, not {type(ingest).__name__}; the T2 admission gate is never bypassed')
    return _stage1_compile__stage1_instance_Stage2Instance(architecture, ingest.placement, dag)


QASM_VERSION = '3.0'
QASM_STDGATES_INCLUDE = 'stdgates.inc'
QASM_SUPPORTED_GATES = (('cz', 2), ('h', 1), ('swap', 2), ('cx', 2))
QASM_CX_ALIASES = ('cx', 'CX')
ORIGINAL_SWAP_LABEL = 'MRDC-M9-ORIGINAL-SWAP'
from mrdc.errors import StructuralValidationError as _ingress_router_StructuralValidationError
_ingress_router_ORIGINAL_SWAP_LABEL = ORIGINAL_SWAP_LABEL
_ingress_router_LogicalCircuitData = LogicalCircuitData
_ingress_router_RoutedCircuitData = RoutedCircuitData
_ingress_router_RoutedOneQubit = RoutedOneQubit
_ingress_router_RoutedSwap = RoutedSwap
_ingress_router_RoutedTwoQubit = RoutedTwoQubit
_ingress_router_require_admissible = require_admissible
_ingress_routing_RoutedCircuitData = _ingress_router_RoutedCircuitData
RoutedCircuitData = _ingress_routing_RoutedCircuitData
from mrdc.topology import TopologyView as _ingress_router_TopologyView
from mrdc.topology import to_coupling_map as _ingress_router_to_coupling_map
QISKIT_VERSION = '2.5.2'


def _ingress_router_sve(rule_id, detail, type_name='RoutedCircuitData'):
    return _ingress_router_StructuralValidationError(type_name=type_name, rule_id=rule_id, detail=detail)


@dataclass(frozen=True)
class RoutedIngestResult:
    """What the adapter returns once, and only once, everything held.

    ``routed`` is the plain-data artefact; ``report`` is the admitted
    ``Stage1IngestReport`` that ``require_admissible`` produced from it,
    which is exactly what ``preprocess_routed`` consumes next, so the
    caller never has to re-run admission. ``n_swap`` is echoed from the
    report for auditability and carries the frozen meaning: the count of
    SWAPs INSERTED BY STAGE-1 ROUTING (thesis:600), never the count of
    SWAP records in the stream.

    A value of this type exists only if admission passed, so there is no
    such thing as a partial or unvalidated result. Never serialized, never
    hashed, not in ``TYPE_REGISTRY``.
    """
    routed: RoutedCircuitData
    report: object
    n_swap: int


def _ingress_router_validate_placement(placement_pairs, n_logical, n_physical):
    """Validate the SUPPLIED placement. Never repair it, never choose one."""
    try:
        pairs = tuple(placement_pairs)
    except TypeError:
        raise _ingress_router_sve('M9-ROUTE-PLACEMENT-SHAPE', 'placement_pairs must be an ordered iterable of (logical, physical) plain int pairs') from None
    seen_logical = []
    seen_physical = []
    for entry in pairs:
        if type(entry) is not tuple or len(entry) != 2:
            raise _ingress_router_sve('M9-ROUTE-PLACEMENT-SHAPE', f'placement entry {entry!r} must be a 2-tuple (logical, physical)')
        logical, physical = entry
        if type(logical) is not int or type(physical) is not int:
            raise _ingress_router_sve('M9-ROUTE-PLACEMENT-SHAPE', f'placement entry {entry!r} must carry plain ints')
        if logical < 0 or logical >= n_logical:
            raise _ingress_router_sve('M9-ROUTE-PLACEMENT-DOMAIN', f'logical qubit {logical} lies outside the declared domain 0..{n_logical - 1}')
        if physical < 0 or physical >= n_physical:
            raise _ingress_router_sve('M9-ROUTE-PLACEMENT-RANGE', f'physical qubit {physical} lies outside the architecture range 0..{n_physical - 1}')
        seen_logical.append(logical)
        seen_physical.append(physical)
    if len(set(seen_logical)) != len(seen_logical):
        raise _ingress_router_sve('M9-ROUTE-PLACEMENT-TOTAL', 'a logical qubit is placed more than once')
    if len(set(seen_physical)) != len(seen_physical):
        raise _ingress_router_sve('M9-ROUTE-PLACEMENT-INJECTIVE', 'two logical qubits are placed on the same physical qubit; the placement must be injective and is never repaired automatically')
    if len(seen_logical) != n_logical:
        raise _ingress_router_sve('M9-ROUTE-PLACEMENT-TOTAL', f'the placement covers {len(seen_logical)} of {n_logical} declared logical qubits; it must be total')
    if n_logical > n_physical:
        raise _ingress_router_sve('M9-ROUTE-WIDTH', f'the circuit declares {n_logical} logical qubits but the architecture has only {n_physical} physical qubits')
    return pairs


def require_pinned_router():
    """Return qiskit.__version__ only when it exactly equals QISKIT_VERSION.
    
    Absence raises M9-ROUTE-QISKIT-MISSING; every different spelling, including
    local/post releases, raises M9-ROUTE-QISKIT-VERSION. Read the actual imported
    code's version, not filesystem distribution metadata: routed identity and
    shortest-path ties depend on this pinned release.
    """
    try:
        import qiskit
    except ImportError as exc:
        raise _ingress_router_sve('M9-ROUTE-QISKIT-MISSING', f'the frozen production Stage-1 router dependency is not installed (requirements-router.txt: qiskit=={QISKIT_VERSION}). There is no fallback router: a silent fallback could let a routed artefact be produced by something other than the frozen router. ({exc})') from None
    installed = getattr(qiskit, '__version__', None)
    if installed != QISKIT_VERSION:
        raise _ingress_router_sve('M9-ROUTE-QISKIT-VERSION', f"requirements-router.txt pins qiskit=={QISKIT_VERSION} but the installed qiskit.__version__ is {installed!r}. M8o-D011 froze an EXACT revision because the routed artefact depends on it: BasicSwap's shortest-path tie-break is decided by the release and its rustworkx, and the resulting Stage-2 content hashes are scientific identities. A different release must fail here rather than silently produce a differently routed artefact while r18 records the frozen revision. The pin is never loosened and no range, fallback or degraded mode exists")
    return installed


def _ingress_router_import_qiskit():
    """The single lazy Qiskit import. No fallback, no stub, no degraded mode.

    ``require_pinned_router`` runs FIRST and unconditionally, so obtaining the
    pipeline classes is impossible at any other release. Placing the guard at
    this boundary rather than at each caller is deliberate: every routing
    object this module can build comes from the table returned here, so the
    check is structurally unavoidable rather than a convention a future entry
    point could forget.
    """
    require_pinned_router()
    try:
        from qiskit import QuantumCircuit, QuantumRegister
        from qiskit.circuit.library import CZGate, HGate, SwapGate
        from qiskit.transpiler import Layout, PassManager
        from qiskit.transpiler.passes import ApplyLayout, BasicSwap, EnlargeWithAncilla, FullAncillaAllocation, SetLayout
    except ImportError as exc:
        raise _ingress_router_sve('M9-ROUTE-QISKIT-MISSING', f'the frozen production Stage-1 router dependency is not installed (requirements-router.txt: qiskit==2.5.2). There is no fallback router: a silent fallback could let a routed artefact be produced by something other than the frozen router. ({exc})') from None
    return {'QuantumCircuit': QuantumCircuit, 'QuantumRegister': QuantumRegister, 'CZGate': CZGate, 'HGate': HGate, 'SwapGate': SwapGate, 'Layout': Layout, 'PassManager': PassManager, 'SetLayout': SetLayout, 'FullAncillaAllocation': FullAncillaAllocation, 'EnlargeWithAncilla': EnlargeWithAncilla, 'ApplyLayout': ApplyLayout, 'BasicSwap': BasicSwap}


def _ingress_router_build_qiskit_circuit(q, logical):
    """Render ``LogicalCircuitData`` as a Qiskit circuit, marking originals."""
    register = q['QuantumRegister'](logical.n_logical_qubits, 'lq')
    circuit = q['QuantumCircuit'](register)
    for op in logical.ops:
        if op.label == 'cz':
            circuit.append(q['CZGate'](), [register[op.operands[0]], register[op.operands[1]]])
        elif op.label == 'h':
            circuit.append(q['HGate'](), [register[op.operands[0]]])
        elif op.label == 'swap':
            circuit.append(q['SwapGate'](label=_ingress_router_ORIGINAL_SWAP_LABEL), [register[op.operands[0]], register[op.operands[1]]])
        else:
            raise _ingress_router_sve('M9-ROUTE-OUTPUT-LABEL', f'logical label {op.label!r} has no rendering rule; the frozen logical vocabulary is {{cz,h,swap}}')
    return (register, circuit)


def route_logical(logical, topology_view, placement_pairs):
    """Route supplied plain placement pairs through the fixed pinned pipeline.
    
    Placement is validated, never chosen or repaired. The lazy import enforces the
    exact release before constructing routing objects. Return RoutedIngestResult
    only after require_admissible accepts the routed artifact; failures raise.
    """
    if type(logical) is not _ingress_router_LogicalCircuitData:
        raise _ingress_router_sve('M9-ROUTE-PLACEMENT-SHAPE', f'logical must be exactly LogicalCircuitData, not {type(logical).__name__}')
    if type(topology_view) is not _ingress_router_TopologyView:
        raise _ingress_router_sve('M9-ROUTE-PLACEMENT-SHAPE', f'topology_view must be exactly TopologyView, not {type(topology_view).__name__}')
    n_physical = topology_view.architecture.n_qubits
    pairs = _ingress_router_validate_placement(placement_pairs, logical.n_logical_qubits, n_physical)
    q = _ingress_router_import_qiskit()
    coupling_map = _ingress_router_to_coupling_map(topology_view)
    register, circuit = _ingress_router_build_qiskit_circuit(q, logical)
    layout = q['Layout']({register[logical_id]: physical for logical_id, physical in pairs})
    pass_manager = q['PassManager']([q['SetLayout'](layout), q['FullAncillaAllocation'](coupling_map), q['EnlargeWithAncilla'](), q['ApplyLayout'](), q['BasicSwap'](coupling_map, fake_run=False)])
    try:
        routed = pass_manager.run(circuit)
    except Exception as exc:
        raise _ingress_router_sve('M9-ROUTE-FAILED', f'the frozen routing pipeline failed: {type(exc).__name__}: {str(exc)[:200]}') from None
    ops = []
    index_of = {qubit: position for position, qubit in enumerate(routed.qubits)}
    for item in routed.data:
        name = item.operation.name
        anchors = tuple((index_of[bit] for bit in item.qubits))
        if name == 'cz':
            ops.append(_ingress_router_RoutedTwoQubit(anchors[0], anchors[1]))
        elif name == 'h':
            ops.append(_ingress_router_RoutedOneQubit('h', anchors[0], ()))
        elif name == 'swap':
            marker = getattr(item.operation, 'label', None)
            inserted = marker != _ingress_router_ORIGINAL_SWAP_LABEL
            ops.append(_ingress_router_RoutedSwap(anchors[0], anchors[1], inserted))
        else:
            raise _ingress_router_sve('M9-ROUTE-OUTPUT-LABEL', f'the routed circuit carries label {name!r}, which is outside the frozen routed vocabulary {{cz,h,swap}}. No unknown label may survive into a Stage-1 artefact')
    original_in = sum((1 for op in logical.ops if op.label == 'swap'))
    original_out = sum((1 for op in ops if type(op) is _ingress_router_RoutedSwap and (not op.routing_inserted)))
    if original_in != original_out:
        raise _ingress_router_sve('M9-ROUTE-PROVENANCE', f'SWAP provenance bookkeeping is inconsistent: {original_in} original SWAP(s) entered routing but {original_out} carried the provenance marker out. The marker must survive routing exactly; a mismatch would corrupt N_SWAP, so the artefact is refused')
    data = _ingress_router_RoutedCircuitData(n_logical_qubits=logical.n_logical_qubits, placement_pairs=pairs, ops=tuple(ops), provenance=())
    report = _ingress_router_require_admissible(data, topology_view)
    return RoutedIngestResult(routed=data, report=report, n_swap=report.n_swap)
