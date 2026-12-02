from __future__ import annotations
from dataclasses import dataclass
from fractions import Fraction
from typing import ClassVar
from mrdc.canonical import (
    CNULL as _model_instance_CNULL,
    TYPE_REGISTRY as _model_instance_TYPE_REGISTRY,
    CFrac as _model_instance_CFrac,
    CHashRef as _model_instance_CHashRef,
    CId as _model_instance_CId,
    CInt as _model_instance_CInt,
    CObj as _model_instance_CObj,
    CSeq as _model_instance_CSeq,
    CStr as _model_instance_CStr,
    CUnion as _model_instance_CUnion,
    CUnordered as _model_instance_CUnordered,
)
_model_instance_alias_CId = _model_instance_CId
CId = _model_instance_alias_CId
_model_instance_alias_CObj = _model_instance_CObj
CObj = _model_instance_alias_CObj
_model_instance_alias_CUnion = _model_instance_CUnion
CUnion = _model_instance_alias_CUnion
_model_instance_alias_CUnordered = _model_instance_CUnordered
CUnordered = _model_instance_alias_CUnordered
from mrdc.canonical import content_hash as _model_instance__cser_content_hash
from mrdc.errors import StructuralValidationError as _model_instance_StructuralValidationError
_model_instance_alias_StructuralValidationError = _model_instance_StructuralValidationError
StructuralValidationError = _model_instance_alias_StructuralValidationError
from mrdc.errors import _is_printable_ascii as _model_instance__is_printable_ascii


def _model_instance__sve(type_name: str, rule_id: str, detail: str, *, schema_version=None, field_path=None) -> StructuralValidationError:
    return _model_instance_StructuralValidationError(type_name=type_name, schema_version=schema_version, field_path=field_path, rule_id=rule_id, detail=detail)


def _model_instance__require_index(type_name: str, rule_id: str, value: object, what: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise _model_instance__sve(type_name, rule_id, f'{what} must be int, not {type(value).__name__}')
    if value < 0:
        raise _model_instance__sve(type_name, rule_id, f'{what} must be >= 0')


class TypedId:
    """Base of the typed identifier wrappers; one subclass per domain."""
    __slots__ = ()
    type_code: ClassVar[int]

    def __post_init__(self) -> None:
        _model_instance__require_index(type(self).__name__, 'ID-VALUE', self.value, 'identifier value')

    def to_cid(self) -> CId:
        return _model_instance_CId(type(self).type_code, self.value)


@dataclass(frozen=True, order=True)
class LogicalQubitId(TypedId):
    value: int
    type_code: ClassVar[int] = 0


@dataclass(frozen=True, order=True)
class PhysicalQubitId(TypedId):
    value: int
    type_code: ClassVar[int] = 1


@dataclass(frozen=True, order=True)
class ResonatorId(TypedId):
    value: int
    type_code: ClassVar[int] = 2


@dataclass(frozen=True, order=True)
class RoutedGateId(TypedId):
    value: int
    type_code: ClassVar[int] = 3


class Param:
    """Base of the two frozen v1 parameter form classes."""
    __slots__ = ()


@dataclass(frozen=True)
class ParamRational(Param):
    """Exact rational value of a decimal/integer literal (form class fixed
    by the frozen M3 normaliser output; never reinterpreted as pi form)."""
    value: Fraction

    def __post_init__(self) -> None:
        if not isinstance(self.value, Fraction):
            raise _model_instance__sve('ParamRational', 'PARAM-FRACTION', f'value must be Fraction, not {type(self.value).__name__}; parameters are parsed digit-exactly, never through binary float')

    def to_cser(self) -> CUnion:
        return _model_instance_CUnion(tag='rational', payload=_model_instance_CFrac(self.value))


@dataclass(frozen=True)
class ParamPiRational(Param):
    """Exact rational coefficient of a symbolic pi-expression; zero
    coefficient forbidden (zero is always rational 0/1)."""
    coefficient: Fraction

    def __post_init__(self) -> None:
        if not isinstance(self.coefficient, Fraction):
            raise _model_instance__sve('ParamPiRational', 'PARAM-FRACTION', f'coefficient must be Fraction, not {type(self.coefficient).__name__}')
        if self.coefficient == 0:
            raise _model_instance__sve('ParamPiRational', 'PARAM-PI-ZERO', 'zero pi-coefficient is forbidden; zero is always rational 0/1 (M1-D004)')

    def to_cser(self) -> CUnion:
        return _model_instance_CUnion(tag='pi_rational', payload=_model_instance_CFrac(self.coefficient))


class GateKind:
    """Base of the exactly-two frozen Stage-2 gate kinds."""
    __slots__ = ()


@dataclass(frozen=True)
class MediatedCZ(GateKind):
    """Mediated CZ: unordered pair of two distinct physical anchors."""
    anchors: tuple

    def __init__(self, first, second) -> None:
        for operand in (first, second):
            if not isinstance(operand, PhysicalQubitId):
                raise _model_instance__sve('MediatedCZ', 'GATE-ANCHOR-TYPE', f'mediated_cz operands must be PhysicalQubitId, not {type(operand).__name__}')
        if first == second:
            raise _model_instance__sve('MediatedCZ', 'GATE-ANCHOR-DISTINCT', 'mediated_cz requires two distinct physical anchors (M1-D005)')
        low, high = (first, second) if first.value < second.value else (second, first)
        object.__setattr__(self, 'anchors', (low, high))

    def to_cser(self) -> CUnion:
        return _model_instance_CUnion(tag='mediated_cz', payload=_model_instance_CUnordered((((anchor.value,), anchor.to_cid()) for anchor in self.anchors)))


@dataclass(frozen=True)
class SingleQubit(GateKind):
    """Single-qubit gate: anchor, M3-owned op_label, ordered Param list."""
    anchor: PhysicalQubitId
    op_label: str
    params: tuple

    def __init__(self, anchor, op_label, params=()) -> None:
        if not isinstance(anchor, PhysicalQubitId):
            raise _model_instance__sve('SingleQubit', 'GATE-ANCHOR-TYPE', f'operand anchor must be PhysicalQubitId, not {type(anchor).__name__}')
        if not isinstance(op_label, str) or len(op_label) == 0 or (not _model_instance__is_printable_ascii(op_label)):
            raise _model_instance__sve('SingleQubit', 'GATE-LABEL', 'op_label must be a nonempty printable-ASCII string (vocabulary contents are M3-owned)')
        try:
            params_tuple = tuple(params)
        except TypeError:
            raise _model_instance__sve('SingleQubit', 'GATE-PARAMS', 'params must be an ordered iterable') from None
        for param in params_tuple:
            if not isinstance(param, Param):
                raise _model_instance__sve('SingleQubit', 'GATE-PARAM-TYPE', f'parameters must be Param values, not {type(param).__name__}')
        object.__setattr__(self, 'anchor', anchor)
        object.__setattr__(self, 'op_label', op_label)
        object.__setattr__(self, 'params', params_tuple)

    def to_cser(self) -> CUnion:
        return _model_instance_CUnion(tag='single_qubit', payload=_model_instance_CSeq([self.anchor.to_cid(), _model_instance_CStr(self.op_label), _model_instance_CSeq([param.to_cser() for param in self.params])]))


class GateProvenance:
    """Base of the two frozen Stage-2 provenance variants."""
    __slots__ = ()


@dataclass(frozen=True)
class Original(GateProvenance):

    def to_cser(self) -> CUnion:
        return _model_instance_CUnion(tag='original', payload=_model_instance_CNULL)


@dataclass(frozen=True)
class SwapDerived(GateProvenance):
    """Provenance of a gate emitted by a routed SWAP's frozen decomposition."""
    swap_index: int
    fragment_position: int

    def __post_init__(self) -> None:
        _model_instance__require_index('SwapDerived', 'GATE-SWAP-INDEX', self.swap_index, 'swap_index')
        _model_instance__require_index('SwapDerived', 'GATE-FRAGMENT-POSITION', self.fragment_position, 'fragment_position')

    def to_cser(self) -> CUnion:
        return _model_instance_CUnion(tag='swap_derived', payload=_model_instance_CSeq([_model_instance_CInt(self.swap_index), _model_instance_CInt(self.fragment_position)]))


@dataclass(frozen=True)
class Stage2Gate:
    """Stage-2 gate identity schema v1: (gate_id, kind, provenance)."""
    gate_id: RoutedGateId
    kind: GateKind
    provenance: GateProvenance

    def __post_init__(self) -> None:
        if not isinstance(self.gate_id, RoutedGateId):
            raise _model_instance__sve('Stage2Gate', 'GATE-ID-TYPE', f'gate_id must be RoutedGateId, not {type(self.gate_id).__name__}', schema_version=1, field_path='gate_id')
        if not isinstance(self.kind, (MediatedCZ, SingleQubit)):
            raise _model_instance__sve('Stage2Gate', 'GATE-KIND', 'gate kinds are exactly mediated_cz and single_qubit; other operations are structural well-formedness rejections (M1-D005)', schema_version=1, field_path='kind')
        if not isinstance(self.provenance, (Original, SwapDerived)):
            raise _model_instance__sve('Stage2Gate', 'GATE-PROVENANCE', 'provenance is exactly original or swap_derived (M1-D005)', schema_version=1, field_path='provenance')

    def to_cser(self) -> CObj:
        return _model_instance_CObj('Stage2Gate', 1, [self.gate_id.to_cid(), self.kind.to_cser(), self.provenance.to_cser()])


@dataclass(frozen=True)
class Stage2DAG:
    """Stage-2 DAG scientific-identity object (Appendix-A row-44 preimage)."""
    gates: tuple
    deps: tuple
    n_swap: int
    preprocessing: tuple

    def __init__(self, gates, deps, n_swap, preprocessing) -> None:
        try:
            gates_tuple = tuple(gates)
        except TypeError:
            raise _model_instance__sve('Stage2DAG', 'DAG-GATES', 'gates must be an ordered iterable', schema_version=1, field_path='gates') from None
        for position, gate in enumerate(gates_tuple):
            if not isinstance(gate, Stage2Gate):
                raise _model_instance__sve('Stage2DAG', 'DAG-GATE-TYPE', f'gates[{position}] must be Stage2Gate, not {type(gate).__name__}', schema_version=1, field_path='gates')
            if gate.gate_id.value != position:
                raise _model_instance__sve('Stage2DAG', 'DAG-GATE-ID-DENSE', f'gate_id at routed position {position} is {gate.gate_id.value}; routed-gate IDs are dense in the frozen routed order (M1-D002/M1-D005)', schema_version=1, field_path='gates')
        try:
            deps_raw = tuple(deps)
        except TypeError:
            raise _model_instance__sve('Stage2DAG', 'DAG-DEPS', 'deps must be an iterable of edges', schema_version=1, field_path='deps') from None
        n_gates = len(gates_tuple)
        edges = []
        for edge in deps_raw:
            if not (isinstance(edge, tuple) and len(edge) == 2):
                raise _model_instance__sve('Stage2DAG', 'DAG-EDGE-SHAPE', 'each dependency edge is a (pred, succ) pair', schema_version=1, field_path='deps')
            pred, succ = edge
            for endpoint in (pred, succ):
                if not isinstance(endpoint, RoutedGateId):
                    raise _model_instance__sve('Stage2DAG', 'DAG-EDGE-TYPE', f'edge endpoints must be RoutedGateId, not {type(endpoint).__name__}', schema_version=1, field_path='deps')
                if endpoint.value >= n_gates:
                    raise _model_instance__sve('Stage2DAG', 'DAG-EDGE-RANGE', f'edge endpoint {endpoint.value} does not reference a declared gate (declared domain 0..{n_gates - 1})', schema_version=1, field_path='deps')
            edges.append((pred, succ))
        canonical_edges = tuple(sorted(edges, key=lambda e: (e[0].value, e[1].value)))
        for i in range(1, len(canonical_edges)):
            if canonical_edges[i] == canonical_edges[i - 1]:
                raise _model_instance__sve('Stage2DAG', 'DAG-EDGE-DUPLICATE', 'duplicate dependency edge', schema_version=1, field_path='deps')
        _model_instance__require_acyclic(n_gates, canonical_edges)
        _model_instance__require_index('Stage2DAG', 'DAG-NSWAP', n_swap, 'n_swap')
        try:
            preprocessing_tuple = tuple(preprocessing)
        except TypeError:
            raise _model_instance__sve('Stage2DAG', 'DAG-PREPROCESSING', 'preprocessing must be an ordered iterable of names', schema_version=1, field_path='preprocessing') from None
        for name in preprocessing_tuple:
            if not isinstance(name, str) or not _model_instance__is_printable_ascii(name):
                raise _model_instance__sve('Stage2DAG', 'DAG-PREPROCESSING-NAME', 'transformation names must be printable-ASCII strings', schema_version=1, field_path='preprocessing')
        object.__setattr__(self, 'gates', gates_tuple)
        object.__setattr__(self, 'deps', canonical_edges)
        object.__setattr__(self, 'n_swap', n_swap)
        object.__setattr__(self, 'preprocessing', preprocessing_tuple)

    def to_cser(self) -> CObj:
        return _model_instance_CObj('Stage2DAG', 1, [_model_instance_CSeq([gate.to_cser() for gate in self.gates]), _model_instance_CUnordered((((pred.value, succ.value), _model_instance_CSeq([pred.to_cid(), succ.to_cid()])) for pred, succ in self.deps)), _model_instance_CInt(self.n_swap), _model_instance_CSeq([_model_instance_CStr(name) for name in self.preprocessing])])

    def content_hash(self) -> str:
        """The Appendix-A row-44 Stage-2 DAG content hash."""
        return _model_instance__cser_content_hash(self.to_cser())


def _model_instance__require_acyclic(n_gates: int, edges: tuple) -> None:
    """Kahn's algorithm over dense integer gate indices (deterministic).

    A self-dependency is a length-1 cycle and is rejected here as well.
    """
    indegree = [0] * n_gates
    successors = [[] for _ in range(n_gates)]
    for pred, succ in edges:
        if pred.value == succ.value:
            raise _model_instance__sve('Stage2DAG', 'DAG-ACYCLIC', f'self-dependency on gate {pred.value} violates acyclicity', schema_version=1, field_path='deps')
        successors[pred.value].append(succ.value)
        indegree[succ.value] += 1
    ready = [index for index in range(n_gates) if indegree[index] == 0]
    seen = 0
    while ready:
        current = ready.pop()
        seen += 1
        for nxt in successors[current]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                ready.append(nxt)
    if seen != n_gates:
        raise _model_instance__sve('Stage2DAG', 'DAG-ACYCLIC', 'the direct-dependency relation contains a cycle (M1-D006 construction-time acyclicity)', schema_version=1, field_path='deps')


@dataclass(frozen=True)
class Architecture:
    """Frozen architecture data model; its content hash is H_B (row 2).

    Domains are declared by count (M1-D002/M1-D018): physical qubits are
    exactly 0..n_qubits-1 and resonators exactly 0..n_resonators-1, so
    isolated qubits and unused resonators are representable and hash-
    relevant. Structural validity here is deliberately weaker than M2's
    retention properties (regularity, uniformity, cell distinctness,
    resolver bound), which are not M1 well-formedness.
    """
    n_qubits: int
    n_resonators: int
    incidence: tuple

    def __init__(self, n_qubits, n_resonators, incidence) -> None:
        _model_instance__require_index('Architecture', 'ARCH-COUNT', n_qubits, 'n_qubits')
        _model_instance__require_index('Architecture', 'ARCH-COUNT', n_resonators, 'n_resonators')
        try:
            pairs_raw = tuple(incidence)
        except TypeError:
            raise _model_instance__sve('Architecture', 'ARCH-INCIDENCE', 'incidence must be an iterable of (qubit, resonator) pairs', schema_version=1, field_path='incidence') from None
        pairs = []
        for entry in pairs_raw:
            if not (isinstance(entry, tuple) and len(entry) == 2):
                raise _model_instance__sve('Architecture', 'ARCH-PAIR-SHAPE', 'each incidence entry is an ordered (qubit, resonator) pair', schema_version=1, field_path='incidence')
            qubit, resonator = entry
            if not isinstance(qubit, PhysicalQubitId):
                raise _model_instance__sve('Architecture', 'ARCH-PAIR-TYPE', f'the first pair component must be PhysicalQubitId, not {type(qubit).__name__}; Q and R stay disjoint via typed identifiers, never numeric-range partitioning (M1-D002)', schema_version=1, field_path='incidence')
            if not isinstance(resonator, ResonatorId):
                raise _model_instance__sve('Architecture', 'ARCH-PAIR-TYPE', f'the second pair component must be ResonatorId, not {type(resonator).__name__}', schema_version=1, field_path='incidence')
            if qubit.value >= n_qubits:
                raise _model_instance__sve('Architecture', 'ARCH-DOMAIN', f'qubit index {qubit.value} outside the declared domain 0..{n_qubits - 1}', schema_version=1, field_path='incidence')
            if resonator.value >= n_resonators:
                raise _model_instance__sve('Architecture', 'ARCH-DOMAIN', f'resonator index {resonator.value} outside the declared domain 0..{n_resonators - 1}', schema_version=1, field_path='incidence')
            pairs.append((qubit, resonator))
        canonical = tuple(sorted(pairs, key=lambda pair: (pair[0].value, pair[1].value)))
        for i in range(1, len(canonical)):
            if canonical[i] == canonical[i - 1]:
                raise _model_instance__sve('Architecture', 'ARCH-PAIR-DUPLICATE', 'duplicate incidence pair (M1-D018)', schema_version=1, field_path='incidence')
        object.__setattr__(self, 'n_qubits', n_qubits)
        object.__setattr__(self, 'n_resonators', n_resonators)
        object.__setattr__(self, 'incidence', canonical)

    def to_cser(self) -> CObj:
        return _model_instance_CObj('Architecture', 1, [_model_instance_CInt(self.n_qubits), _model_instance_CInt(self.n_resonators), _model_instance_CUnordered((((qubit.value, resonator.value), _model_instance_CSeq([qubit.to_cid(), resonator.to_cid()])) for qubit, resonator in self.incidence))])

    def content_hash(self) -> str:
        """H_B, the Appendix-A row-2 canonical incidence-content hash."""
        return _model_instance__cser_content_hash(self.to_cser())


@dataclass(frozen=True)
class LogicalGate:
    """Logical-circuit gate envelope (M1-D019).

    M1 owns representation only; M3 owns all normalisation semantics.
    Operand order is preserved exactly as the frozen M3 normaliser emits it:
    M1 never infers symmetry, never canonicalises operand order, and never
    reorders or rewrites gates. Explicitly NOT checked here (M3-owned):
    op_label vocabulary membership, supported arities per label, and operand
    distinctness within a gate. Operand domain membership is checked by
    Circuit@1, which declares the logical domain.
    """
    op_label: str
    operands: tuple
    params: tuple

    def __init__(self, op_label, operands, params=()) -> None:
        if not isinstance(op_label, str) or len(op_label) == 0 or (not _model_instance__is_printable_ascii(op_label)):
            raise _model_instance__sve('LogicalGate', 'GATE-LABEL', 'op_label must be a nonempty printable-ASCII string (M1-D019 structural check; vocabulary is M3-owned)', schema_version=1, field_path='op_label')
        try:
            operands_tuple = tuple(operands)
        except TypeError:
            raise _model_instance__sve('LogicalGate', 'GATE-OPERANDS', 'operands must be an ordered iterable', schema_version=1, field_path='operands') from None
        for operand in operands_tuple:
            if not isinstance(operand, LogicalQubitId):
                raise _model_instance__sve('LogicalGate', 'GATE-OPERAND-TYPE', f'operands must be LogicalQubitId values, not {type(operand).__name__}', schema_version=1, field_path='operands')
        try:
            params_tuple = tuple(params)
        except TypeError:
            raise _model_instance__sve('LogicalGate', 'GATE-PARAMS', 'params must be an ordered iterable', schema_version=1, field_path='params') from None
        for param in params_tuple:
            if not isinstance(param, Param):
                raise _model_instance__sve('LogicalGate', 'GATE-PARAM-TYPE', f'parameters must be Param values, not {type(param).__name__}', schema_version=1, field_path='params')
        object.__setattr__(self, 'op_label', op_label)
        object.__setattr__(self, 'operands', operands_tuple)
        object.__setattr__(self, 'params', params_tuple)

    def to_cser(self) -> CObj:
        return _model_instance_CObj('LogicalGate', 1, [_model_instance_CStr(self.op_label), _model_instance_CSeq([operand.to_cid() for operand in self.operands]), _model_instance_CSeq([param.to_cser() for param in self.params])])


@dataclass(frozen=True)
class Circuit:
    """Normalised logical circuit envelope (M1-D019).

    Fields in frozen order: n_logical_qubits (domain declared by count,
    M1-D002) and gates (ordered sequence, order semantic). No logical
    dependency DAG is stored (precedence is a Stage-2 object) and no
    per-gate logical identifier exists (sequence position suffices). Its
    CSER-1 content hash is the Appendix-A row-44 normalised logical-circuit
    content hash and the referent of InstanceMetadata@1 logical_circuit_hash.
    """
    n_logical_qubits: int
    gates: tuple

    def __init__(self, n_logical_qubits, gates) -> None:
        _model_instance__require_index('Circuit', 'CIRCUIT-COUNT', n_logical_qubits, 'n_logical_qubits')
        try:
            gates_tuple = tuple(gates)
        except TypeError:
            raise _model_instance__sve('Circuit', 'CIRCUIT-GATES', 'gates must be an ordered iterable', schema_version=1, field_path='gates') from None
        for position, gate in enumerate(gates_tuple):
            if not isinstance(gate, LogicalGate):
                raise _model_instance__sve('Circuit', 'CIRCUIT-GATE-TYPE', f'gates[{position}] must be LogicalGate, not {type(gate).__name__}', schema_version=1, field_path='gates')
            for operand in gate.operands:
                if operand.value >= n_logical_qubits:
                    raise _model_instance__sve('Circuit', 'CIRCUIT-OPERAND-DOMAIN', f'gates[{position}] operand {operand.value} outside the declared logical domain 0..{n_logical_qubits - 1} (M1-D019)', schema_version=1, field_path='gates')
        object.__setattr__(self, 'n_logical_qubits', n_logical_qubits)
        object.__setattr__(self, 'gates', gates_tuple)

    def to_cser(self) -> CObj:
        return _model_instance_CObj('Circuit', 1, [_model_instance_CInt(self.n_logical_qubits), _model_instance_CSeq([gate.to_cser() for gate in self.gates])])

    def content_hash(self) -> str:
        """The Appendix-A row-44 normalised logical-circuit content hash."""
        return _model_instance__cser_content_hash(self.to_cser())


@dataclass(frozen=True)
class Placement:
    """The injective total logical-to-physical placement mu0 (M1-D006).

    A declared pair set (never a CSER-1 mapping, M1-D020), stored sorted by
    logical ID. Local structural validity: typed pair components, one
    physical target per logical qubit, injectivity (distinct physical
    targets), and totality realised as logical-key density — the logical
    domain is dense 0..k-1 by M1-D002, so a total placement's key set is
    exactly that range. Membership of the physical targets in a concrete
    architecture's domain is cross-object validation owned by
    Stage2Instance construction.
    """
    pairs: tuple

    def __init__(self, pairs) -> None:
        try:
            raw = tuple(pairs)
        except TypeError:
            raise _model_instance__sve('Placement', 'PLACEMENT-PAIRS', 'pairs must be an iterable of (logical, physical) pairs') from None
        checked = []
        for entry in raw:
            if not (isinstance(entry, tuple) and len(entry) == 2):
                raise _model_instance__sve('Placement', 'PLACEMENT-PAIR-SHAPE', 'each entry is an ordered (logical, physical) pair')
            logical, physical = entry
            if not isinstance(logical, LogicalQubitId):
                raise _model_instance__sve('Placement', 'PLACEMENT-PAIR-TYPE', f'the first pair component must be LogicalQubitId, not {type(logical).__name__}')
            if not isinstance(physical, PhysicalQubitId):
                raise _model_instance__sve('Placement', 'PLACEMENT-PAIR-TYPE', f'the second pair component must be PhysicalQubitId, not {type(physical).__name__}')
            checked.append((logical, physical))
        canonical = tuple(sorted(checked, key=lambda pair: pair[0].value))
        for i in range(1, len(canonical)):
            if canonical[i][0] == canonical[i - 1][0]:
                raise _model_instance__sve('Placement', 'PLACEMENT-LOGICAL-DUPLICATE', f'logical qubit {canonical[i][0].value} is placed twice; a placement maps each logical qubit to one physical qubit')
        for position, (logical, _) in enumerate(canonical):
            if logical.value != position:
                raise _model_instance__sve('Placement', 'PLACEMENT-TOTALITY', f'logical keys are not dense 0..{len(canonical) - 1}: expected {position}, found {logical.value}; the logical domain is dense (M1-D002) and the placement is total (M1-D006)')
        physical_values = [physical.value for _, physical in canonical]
        if len(set(physical_values)) != len(physical_values):
            raise _model_instance__sve('Placement', 'PLACEMENT-INJECTIVE', 'two logical qubits share one physical target; the placement is injective (M1-D006)')
        object.__setattr__(self, 'pairs', canonical)

    def to_cser(self) -> CUnordered:
        """Bare pair-set encoding keyed by logical ID (M1-D020)."""
        return _model_instance_CUnordered((((logical.value,), _model_instance_CSeq([logical.to_cid(), physical.to_cid()])) for logical, physical in self.pairs))


@dataclass(frozen=True)
class Stage2Instance:
    """Stage-2 problem instance envelope (M1-D006).

    Serialised fields in frozen order: architecture as a hash-reference to
    H_B, mu0 as the embedded pair set, and the embedded Stage2DAG@1 value.
    The runtime constructor takes the full Architecture object because the
    frozen cross-object well-formedness validation (M1-D006: nonempty
    resolver sets, injective total placement, and referential domain
    membership) is construction-time; only the H_B reference is stored and
    serialised. The instance carries no separate hash role: instance-level
    identity in result records is the recorded pair (H_B, DAG hash).
    """
    architecture_hash: str
    mu0: Placement
    dag: Stage2DAG

    def __init__(self, architecture, mu0, dag) -> None:
        if not isinstance(architecture, Architecture):
            raise _model_instance__sve('Stage2Instance', 'INSTANCE-ARCH-TYPE', f'architecture must be an Architecture value, not {type(architecture).__name__}; cross-object validation is construction-time (M1-D006)', schema_version=1, field_path='architecture')
        if not isinstance(mu0, Placement):
            raise _model_instance__sve('Stage2Instance', 'INSTANCE-MU0-TYPE', f'mu0 must be a Placement value, not {type(mu0).__name__}', schema_version=1, field_path='mu0')
        if not isinstance(dag, Stage2DAG):
            raise _model_instance__sve('Stage2Instance', 'INSTANCE-DAG-TYPE', f'dag must be a Stage2DAG value, not {type(dag).__name__}', schema_version=1, field_path='dag')
        n_qubits = architecture.n_qubits
        for logical, physical in mu0.pairs:
            if physical.value >= n_qubits:
                raise _model_instance__sve('Stage2Instance', 'INSTANCE-PLACEMENT-DOMAIN', f'logical qubit {logical.value} is placed on physical qubit {physical.value}, outside the declared domain 0..{n_qubits - 1}', schema_version=1, field_path='mu0')
        compat = {}
        for qubit, resonator in architecture.incidence:
            compat.setdefault(qubit.value, []).append(resonator.value)
        for gate in dag.gates:
            kind = gate.kind
            if isinstance(kind, MediatedCZ):
                first, second = kind.anchors
                for anchor in kind.anchors:
                    if anchor.value >= n_qubits:
                        raise _model_instance__sve('Stage2Instance', 'INSTANCE-ANCHOR-DOMAIN', f'gate {gate.gate_id.value} anchor {anchor.value} outside the declared domain 0..{n_qubits - 1}', schema_version=1, field_path='dag')
                shared = set(compat.get(first.value, ())) & set(compat.get(second.value, ()))
                if not shared:
                    raise _model_instance__sve('Stage2Instance', 'INSTANCE-RESOLVER-EMPTY', f'mediated gate {gate.gate_id.value} on anchors ({first.value}, {second.value}) has an empty resolver set: no resonator is incident to both anchors (M1-D006 nonempty resolver sets)', schema_version=1, field_path='dag')
            elif kind.anchor.value >= n_qubits:
                raise _model_instance__sve('Stage2Instance', 'INSTANCE-ANCHOR-DOMAIN', f'gate {gate.gate_id.value} anchor {kind.anchor.value} outside the declared domain 0..{n_qubits - 1}', schema_version=1, field_path='dag')
        object.__setattr__(self, 'architecture_hash', architecture.content_hash())
        object.__setattr__(self, 'mu0', mu0)
        object.__setattr__(self, 'dag', dag)

    def to_cser(self) -> CObj:
        return _model_instance_CObj('Stage2Instance', 1, [_model_instance_CHashRef(self.architecture_hash), self.mu0.to_cser(), self.dag.to_cser()])


_model_instance_TYPE_REGISTRY.register('Stage2Gate', 1, 3)
_model_instance_TYPE_REGISTRY.register('Stage2DAG', 1, 4)
_model_instance_TYPE_REGISTRY.register('Architecture', 1, 3)
_model_instance_TYPE_REGISTRY.register('LogicalGate', 1, 3)
_model_instance_TYPE_REGISTRY.register('Circuit', 1, 2)
_model_instance_TYPE_REGISTRY.register('Stage2Instance', 1, 3)
from mrdc.canonical import (
    TYPE_REGISTRY as _model_schedule_TYPE_REGISTRY,
    CInt as _model_schedule_CInt,
    CObj as _model_schedule_CObj,
    CSeq as _model_schedule_CSeq,
    CUnion as _model_schedule_CUnion,
    CUnordered as _model_schedule_CUnordered,
)
_model_instance_alias_CObj = _model_schedule_CObj
CObj = _model_instance_alias_CObj
_model_instance_alias_CSeq = _model_schedule_CSeq
CSeq = _model_instance_alias_CSeq
from mrdc.errors import StructuralValidationError as _model_schedule_StructuralValidationError
_model_instance_alias_StructuralValidationError = _model_schedule_StructuralValidationError
StructuralValidationError = _model_instance_alias_StructuralValidationError
_model_schedule_PhysicalQubitId = PhysicalQubitId
_model_schedule_ResonatorId = ResonatorId
_model_schedule_RoutedGateId = RoutedGateId
PhysicalQubitId = _model_schedule_PhysicalQubitId
ResonatorId = _model_schedule_ResonatorId
RoutedGateId = _model_schedule_RoutedGateId


def _model_schedule__sve(type_name: str, rule_id: str, detail: str, *, schema_version=None, field_path=None) -> StructuralValidationError:
    return _model_schedule_StructuralValidationError(type_name=type_name, schema_version=schema_version, field_path=field_path, rule_id=rule_id, detail=detail)


def _model_schedule__require_index(type_name: str, rule_id: str, value: object, what: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise _model_schedule__sve(type_name, rule_id, f'{what} must be int, not {type(value).__name__}')
    if value < 0:
        raise _model_schedule__sve(type_name, rule_id, f'{what} must be >= 0')


class Operation:
    """Base of the exactly-three frozen Operation@1 variants."""
    __slots__ = ()


class MoveEvent(Operation):
    """The M1 MoveEvent object: the unload/load variants of Operation@1.

    Direction is the variant tag (M1-D007); no direction field exists.
    """
    __slots__ = ()


def _model_schedule__check_move_fields(type_name: str, qubit, resonator) -> None:
    if not isinstance(qubit, _model_schedule_PhysicalQubitId):
        raise _model_schedule__sve(type_name, 'OP-MOVE-QUBIT', f'q must be PhysicalQubitId, not {type(qubit).__name__}')
    if not isinstance(resonator, _model_schedule_ResonatorId):
        raise _model_schedule__sve(type_name, 'OP-MOVE-RESONATOR', f'r must be ResonatorId, not {type(resonator).__name__}')


@dataclass(frozen=True)
class Unload(MoveEvent):
    """unload(q, r): variant rank 0 in the frozen layer order (M1-D008)."""
    qubit: PhysicalQubitId
    resonator: ResonatorId

    def __post_init__(self) -> None:
        _model_schedule__check_move_fields('Unload', self.qubit, self.resonator)

    def to_cser(self) -> CObj:
        return _model_schedule_CObj('Operation', 1, [_model_schedule_CUnion(tag='unload', payload=_model_schedule_CSeq([self.qubit.to_cid(), self.resonator.to_cid()]))])


@dataclass(frozen=True)
class Load(MoveEvent):
    """load(q, r): variant rank 1 in the frozen layer order (M1-D008)."""
    qubit: PhysicalQubitId
    resonator: ResonatorId

    def __post_init__(self) -> None:
        _model_schedule__check_move_fields('Load', self.qubit, self.resonator)

    def to_cser(self) -> CObj:
        return _model_schedule_CObj('Operation', 1, [_model_schedule_CUnion(tag='load', payload=_model_schedule_CSeq([self.qubit.to_cid(), self.resonator.to_cid()]))])


@dataclass(frozen=True)
class GateOp(Operation):
    """gate(gate_id): variant rank 2 in the frozen layer order (M1-D008)."""
    gate_id: RoutedGateId

    def __post_init__(self) -> None:
        if not isinstance(self.gate_id, _model_schedule_RoutedGateId):
            raise _model_schedule__sve('GateOp', 'OP-GATE-ID', f'gate_id must be RoutedGateId, not {type(self.gate_id).__name__}')

    def to_cser(self) -> CObj:
        return _model_schedule_CObj('Operation', 1, [_model_schedule_CUnion(tag='gate', payload=self.gate_id.to_cid())])


def _model_schedule__layer_sort_key(operation: Operation) -> tuple:
    """The frozen M1-D008 layer key (variant-rank, payload), realised as an
    equal-length integer tuple; the third component of a gate key is inert
    padding required by the homogeneous-key rule and never changes the
    frozen order (rank separates classes; gate_id is unique per gate)."""
    if isinstance(operation, Unload):
        return (0, operation.qubit.value, operation.resonator.value)
    if isinstance(operation, Load):
        return (1, operation.qubit.value, operation.resonator.value)
    return (2, operation.gate_id.value, 0)


def _model_schedule__require_operation(type_name: str, value: object) -> Operation:
    if not isinstance(value, (Unload, Load, GateOp)):
        raise _model_schedule__sve(type_name, 'OP-VARIANT', f'operations are exactly unload, load, and gate (M1-D007), not {type(value).__name__}')
    return value


@dataclass(frozen=True)
class StreamEvent:
    """(position, op): the immutable source/emission position lives only here."""
    position: int
    op: Operation

    def __post_init__(self) -> None:
        _model_schedule__require_index('StreamEvent', 'STREAM-POSITION', self.position, 'position')
        _model_schedule__require_operation('StreamEvent', self.op)

    def to_cser(self) -> CObj:
        return _model_schedule_CObj('StreamEvent', 1, [_model_schedule_CInt(self.position), self.op.to_cser()])


@dataclass(frozen=True)
class EventStream:
    """Ordered sequence of stream events; order is semantic (M1-D007).

    The derived 0-based stream index of each event realises the row-25
    event-identifier tie-break component; no identifier is stored.
    """
    events: tuple

    def __init__(self, events) -> None:
        try:
            events_tuple = tuple(events)
        except TypeError:
            raise _model_schedule__sve('EventStream', 'STREAM-EVENTS', 'events must be an ordered iterable', schema_version=1, field_path='events') from None
        for event in events_tuple:
            if not isinstance(event, StreamEvent):
                raise _model_schedule__sve('EventStream', 'STREAM-EVENT-TYPE', f'elements must be StreamEvent values, not {type(event).__name__}', schema_version=1, field_path='events')
        object.__setattr__(self, 'events', events_tuple)

    def to_cser(self) -> CObj:
        return _model_schedule_CObj('EventStream', 1, [_model_schedule_CSeq([event.to_cser() for event in self.events])])


@dataclass(frozen=True)
class Layer:
    """One semantically unordered collection of operations.

    Stored canonically under the frozen M1-D008 key; a duplicate operation
    within one layer is a structural error (CSER-1 unordered-collection
    rule). Layer-legality, exclusivity, and resource feasibility are
    replay-owned (M4) and deliberately absent here.
    """
    operations: tuple

    def __init__(self, operations) -> None:
        try:
            raw = tuple(operations)
        except TypeError:
            raise _model_schedule__sve('Layer', 'LAYER-OPERATIONS', 'operations must be an iterable', schema_version=1, field_path='operations') from None
        for operation in raw:
            _model_schedule__require_operation('Layer', operation)
        ordered = tuple(sorted(raw, key=_model_schedule__layer_sort_key))
        for i in range(1, len(ordered)):
            if ordered[i] == ordered[i - 1]:
                raise _model_schedule__sve('Layer', 'LAYER-DUPLICATE', 'duplicate operation in one layer', schema_version=1, field_path='operations')
        object.__setattr__(self, 'operations', ordered)

    def to_cser(self) -> CObj:
        return _model_schedule_CObj('Layer', 1, [_model_schedule_CUnordered(((_model_schedule__layer_sort_key(operation), operation.to_cser()) for operation in self.operations))])


@dataclass(frozen=True)
class Schedule:
    """Ordered sequence of layers — the layered-event representation only.

    The boundary count is derived as the layer count; empty layers are
    representable and this type performs no normalisation or deletion
    (M1-D007). Schedule has no hash role (M1-D011).
    """
    layers: tuple

    def __init__(self, layers) -> None:
        try:
            layers_tuple = tuple(layers)
        except TypeError:
            raise _model_schedule__sve('Schedule', 'SCHEDULE-LAYERS', 'layers must be an ordered iterable', schema_version=1, field_path='layers') from None
        for layer in layers_tuple:
            if not isinstance(layer, Layer):
                raise _model_schedule__sve('Schedule', 'SCHEDULE-LAYER-TYPE', f'elements must be Layer values, not {type(layer).__name__}', schema_version=1, field_path='layers')
        object.__setattr__(self, 'layers', layers_tuple)

    def to_cser(self) -> CObj:
        return _model_schedule_CObj('Schedule', 1, [_model_schedule_CSeq([layer.to_cser() for layer in self.layers])])


@dataclass(frozen=True)
class ResidencyInterval:
    """Replay-derived residency interval (q, r, load_layer, unload_layer).

    Bare tuple representation in the frozen component order; the collection
    sort key (q, load_layer, r, unload_layer) is applied by the collection
    owner (M1-D008). Interval reconstruction and endpoint-relation
    semantics are replay-owned (M4); M1 validates types and index domains
    only.
    """
    qubit: PhysicalQubitId
    resonator: ResonatorId
    load_layer: int
    unload_layer: int

    def __post_init__(self) -> None:
        if not isinstance(self.qubit, _model_schedule_PhysicalQubitId):
            raise _model_schedule__sve('ResidencyInterval', 'INTERVAL-QUBIT', f'q must be PhysicalQubitId, not {type(self.qubit).__name__}')
        if not isinstance(self.resonator, _model_schedule_ResonatorId):
            raise _model_schedule__sve('ResidencyInterval', 'INTERVAL-RESONATOR', f'r must be ResonatorId, not {type(self.resonator).__name__}')
        _model_schedule__require_index('ResidencyInterval', 'INTERVAL-LAYER', self.load_layer, 'load_layer')
        _model_schedule__require_index('ResidencyInterval', 'INTERVAL-LAYER', self.unload_layer, 'unload_layer')

    def to_cser(self) -> CSeq:
        return _model_schedule_CSeq([self.qubit.to_cid(), self.resonator.to_cid(), _model_schedule_CInt(self.load_layer), _model_schedule_CInt(self.unload_layer)])


_model_schedule_TYPE_REGISTRY.register('Operation', 1, 1)
_model_schedule_TYPE_REGISTRY.register('StreamEvent', 1, 2)
_model_schedule_TYPE_REGISTRY.register('EventStream', 1, 1)
_model_schedule_TYPE_REGISTRY.register('Layer', 1, 1)
_model_schedule_TYPE_REGISTRY.register('Schedule', 1, 1)
from mrdc.canonical import (
    CNULL as _model_reports_CNULL,
    IDENTIFIER_TYPE_CODES as _model_reports_IDENTIFIER_TYPE_CODES,
    TYPE_REGISTRY as _model_reports_TYPE_REGISTRY,
    VSTATE_INCUMBENT_DIAG as _model_reports_VSTATE_INCUMBENT_DIAG,
    VSTATE_VAL as _model_reports_VSTATE_VAL,
    VSTATE_VARIANTS as _model_reports_VSTATE_VARIANTS,
    CBool as _model_reports_CBool,
    CId as _model_reports_CId,
    CInt as _model_reports_CInt,
    CMap as _model_reports_CMap,
    CNull as _model_reports_CNull,
    CObj as _model_reports_CObj,
    CSeq as _model_reports_CSeq,
    CStr as _model_reports_CStr,
    CUnion as _model_reports_CUnion,
    CUnordered as _model_reports_CUnordered,
)
CMap = _model_reports_CMap
CObj = _model_reports_CObj
CSeq = _model_reports_CSeq
CUnion = _model_reports_CUnion
CUnordered = _model_reports_CUnordered
from mrdc.errors import StructuralValidationError as _model_reports_StructuralValidationError
from mrdc.errors import _is_printable_ascii as _model_reports__is_printable_ascii
_model_reports_Placement = Placement
_model_reports_PhysicalQubitId = PhysicalQubitId
_model_reports_ResonatorId = ResonatorId
_model_reports_RoutedGateId = RoutedGateId
Placement = _model_reports_Placement
ResonatorId = _model_reports_ResonatorId
_model_reports_ResidencyInterval = ResidencyInterval
ResidencyInterval = _model_reports_ResidencyInterval
_model_reports__Q_CODE = _model_reports_IDENTIFIER_TYPE_CODES['physical_qubit']
_model_reports__R_CODE = _model_reports_IDENTIFIER_TYPE_CODES['resonator']
_model_reports__G_CODE = _model_reports_IDENTIFIER_TYPE_CODES['routed_gate']


def _model_reports__sve(type_name: str, rule_id: str, detail: str, *, field_path=None):
    return _model_reports_StructuralValidationError(type_name=type_name, schema_version=1, field_path=field_path, rule_id=rule_id, detail=detail)


def _model_reports__require_code(type_name: str, rule_id: str, value: object, what: str) -> None:
    """Open-vocabulary ASCII code fields (M1-D012): nonempty printable ASCII;
    membership is owned by the vocabulary's owner milestone."""
    if not isinstance(value, str) or len(value) == 0 or (not _model_reports__is_printable_ascii(value)):
        raise _model_reports__sve(type_name, rule_id, f'{what} must be a nonempty printable-ASCII code')


def _model_reports__require_index(type_name: str, rule_id: str, value: object, what: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise _model_reports__sve(type_name, rule_id, f'{what} must be int, not {type(value).__name__}')
    if value < 0:
        raise _model_reports__sve(type_name, rule_id, f'{what} must be >= 0')


def verdict_valid() -> CUnion:
    """Replay verdict: valid (payloadless)."""
    return _model_reports_CUnion(tag='valid', payload=_model_reports_CNULL)


def verdict_invalid(failure_codes) -> CUnion:
    """Replay verdict: invalid, with the M4-owned ordered failure-code list."""
    codes = tuple(failure_codes)
    if len(codes) == 0:
        raise _model_reports__sve('ReplayReport', 'REPORT-VERDICT-CODES', 'an invalid verdict carries a nonempty ordered failure-code list (M1-D009)', field_path='verdict')
    for code in codes:
        _model_reports__require_code('ReplayReport', 'REPORT-VERDICT-CODES', code, 'failure code')
    return _model_reports_CUnion(tag='invalid', payload=_model_reports_CSeq([_model_reports_CStr(code) for code in codes]))


def state_local() -> CUnion:
    """Boundary state location: local anchor (payloadless)."""
    return _model_reports_CUnion(tag='local', payload=_model_reports_CNULL)


def state_resident(resonator: ResonatorId) -> CUnion:
    """Boundary state location: resident in a resonator."""
    if not isinstance(resonator, _model_reports_ResonatorId):
        raise _model_reports__sve('ReplayReport', 'REPORT-STATE-RESONATOR', f'resident payload must be ResonatorId, not {type(resonator).__name__}', field_path='boundary_states')
    return _model_reports_CUnion(tag='resident', payload=resonator.to_cid())


def check_pass() -> CUnion:
    return _model_reports_CUnion(tag='pass', payload=_model_reports_CNULL)


def check_fail() -> CUnion:
    return _model_reports_CUnion(tag='fail', payload=_model_reports_CNULL)


def check_not_applicable() -> CUnion:
    return _model_reports_CUnion(tag='not_applicable', payload=_model_reports_CNULL)


_model_reports__CHECK_OUTCOME_TAGS = ('pass', 'fail', 'not_applicable')


def _model_reports__interval_l4(interval: ResidencyInterval) -> CSeq:
    if not isinstance(interval, _model_reports_ResidencyInterval):
        raise _model_reports__sve('ReplayReport', 'REPORT-INTERVAL-TYPE', f'expected ResidencyInterval, not {type(interval).__name__}')
    return interval.to_cser()


def intervals_value(intervals) -> CUnordered:
    """Unordered interval collection under the frozen key
    (q, load_layer, r, unload_layer)."""
    pairs = []
    for interval in intervals:
        value = _model_reports__interval_l4(interval)
        pairs.append(((interval.qubit.value, interval.load_layer, interval.resonator.value, interval.unload_layer), value))
    return _model_reports_CUnordered(pairs)


def serving_value(entries) -> CMap:
    """Mediated-gate-ID to embedded-interval-tuple map (M1-D009)."""
    pairs = []
    for entry in entries:
        if not (isinstance(entry, tuple) and len(entry) == 2):
            raise _model_reports__sve('ReplayReport', 'REPORT-SERVING-ENTRY', 'each serving entry is a (RoutedGateId, ResidencyInterval) pair', field_path='serving')
        gate_id, interval = entry
        if not isinstance(gate_id, _model_reports_RoutedGateId):
            raise _model_reports__sve('ReplayReport', 'REPORT-SERVING-KEY', f'serving keys must be RoutedGateId, not {type(gate_id).__name__}', field_path='serving')
        pairs.append((gate_id.to_cid(), _model_reports__interval_l4(interval)))
    return _model_reports_CMap(pairs)


def _model_reports__id_sets_value(layers, id_class, field_path) -> CSeq:
    layer_values = []
    for layer in layers:
        pairs = []
        for identifier in layer:
            if not isinstance(identifier, id_class):
                raise _model_reports__sve('ReplayReport', 'REPORT-SET-ID', f'{field_path} entries must be {id_class.__name__} values, not {type(identifier).__name__}', field_path=field_path)
            pairs.append(((identifier.value,), identifier.to_cid()))
        layer_values.append(_model_reports_CUnordered(pairs))
    return _model_reports_CSeq(layer_values)


def qubit_utilisation_value(layers) -> CSeq:
    """Per-layer unordered sets of active anchor IDs, IDs sorted numerically."""
    return _model_reports__id_sets_value(layers, _model_reports_PhysicalQubitId, 'qubit_utilisation')


def occupancy_value(layers) -> CSeq:
    """Per-layer unordered sets of occupied resonator IDs, sorted numerically."""
    return _model_reports__id_sets_value(layers, _model_reports_ResonatorId, 'occupancy')


def _model_reports__check_vstate(type_name, field_path, value, payload_check, payload_desc):
    if not isinstance(value, _model_reports_CUnion) or value.tag not in _model_reports_VSTATE_VARIANTS:
        raise _model_reports__sve(type_name, 'REPORT-VSTATE', f"{field_path} must be a VState union (variants {', '.join(_model_reports_VSTATE_VARIANTS)})", field_path=field_path)
    if value.tag in (_model_reports_VSTATE_VAL, _model_reports_VSTATE_INCUMBENT_DIAG):
        if not payload_check(value.payload):
            raise _model_reports__sve(type_name, 'REPORT-VSTATE-PAYLOAD', f'{field_path} carrying variant {value.tag} must carry {payload_desc}', field_path=field_path)
    elif not isinstance(value.payload, _model_reports_CNull):
        raise _model_reports__sve(type_name, 'REPORT-VSTATE-PAYLOAD', f'{field_path} variant {value.tag} is payloadless', field_path=field_path)


def _model_reports__is_cint(payload) -> bool:
    return isinstance(payload, _model_reports_CInt)


def _model_reports__is_state_location(value) -> bool:
    if not isinstance(value, _model_reports_CUnion):
        return False
    if value.tag == 'local':
        return isinstance(value.payload, _model_reports_CNull)
    if value.tag == 'resident':
        return isinstance(value.payload, _model_reports_CId) and value.payload.type_code == _model_reports__R_CODE
    return False


def _model_reports__is_boundary_state_array(payload) -> bool:
    return isinstance(payload, _model_reports_CSeq) and all((_model_reports__is_state_location(item) for item in payload.items))


def _model_reports__is_interval_l4_value(value) -> bool:
    if not (isinstance(value, _model_reports_CSeq) and len(value.items) == 4):
        return False
    q, r, load_layer, unload_layer = value.items
    return isinstance(q, _model_reports_CId) and q.type_code == _model_reports__Q_CODE and isinstance(r, _model_reports_CId) and (r.type_code == _model_reports__R_CODE) and isinstance(load_layer, _model_reports_CInt) and (load_layer.value >= 0) and isinstance(unload_layer, _model_reports_CInt) and (unload_layer.value >= 0)


def _model_reports__is_interval_collection(payload) -> bool:
    if not isinstance(payload, _model_reports_CUnordered):
        return False
    for key, value in payload.pairs:
        if not _model_reports__is_interval_l4_value(value):
            return False
        q, r, load_layer, unload_layer = value.items
        if key != (q.value, load_layer.value, r.value, unload_layer.value):
            return False
    return True


def _model_reports__is_serving_map(payload) -> bool:
    if not isinstance(payload, _model_reports_CMap):
        return False
    for key, value in payload.pairs:
        if not (isinstance(key, _model_reports_CId) and key.type_code == _model_reports__G_CODE):
            return False
        if not _model_reports__is_interval_l4_value(value):
            return False
    return True


def _model_reports__is_id_set_layers(payload, code) -> bool:
    if not isinstance(payload, _model_reports_CSeq):
        return False
    for layer in payload.items:
        if not isinstance(layer, _model_reports_CUnordered):
            return False
        for key, value in layer.pairs:
            if not (isinstance(value, _model_reports_CId) and value.type_code == code):
                return False
            if key != (value.value,):
                return False
    return True


def _model_reports__is_counts_l4(payload) -> bool:
    return isinstance(payload, _model_reports_CSeq) and len(payload.items) == 4 and all((isinstance(item, _model_reports_CInt) for item in payload.items))


def _model_reports__is_check_outcome(value) -> bool:
    return isinstance(value, _model_reports_CUnion) and value.tag in _model_reports__CHECK_OUTCOME_TAGS and isinstance(value.payload, _model_reports_CNull)


@dataclass(frozen=True)
class ReplayReport:
    """Replay-report envelope; all replay semantics are M4-owned."""
    verdict: CUnion
    metrics: tuple
    boundary_states: CUnion
    intervals: CUnion
    serving: CUnion
    qubit_utilisation: CUnion
    occupancy: CUnion
    provenance_counts: CUnion
    checks: CMap

    def __init__(self, verdict, metrics, boundary_states, intervals, serving, qubit_utilisation, occupancy, provenance_counts, checks) -> None:
        if not isinstance(verdict, _model_reports_CUnion) or verdict.tag not in ('valid', 'invalid'):
            raise _model_reports__sve('ReplayReport', 'REPORT-VERDICT', 'verdict is the closed union valid/invalid (M1-D009)', field_path='verdict')
        if verdict.tag == 'valid':
            if not isinstance(verdict.payload, _model_reports_CNull):
                raise _model_reports__sve('ReplayReport', 'REPORT-VERDICT', 'a valid verdict is payloadless', field_path='verdict')
        else:
            payload = verdict.payload
            if not isinstance(payload, _model_reports_CSeq) or len(payload.items) == 0 or (not all((isinstance(item, _model_reports_CStr) and len(item.value) > 0 for item in payload.items))):
                raise _model_reports__sve('ReplayReport', 'REPORT-VERDICT-CODES', 'an invalid verdict carries a nonempty ordered list of ASCII failure codes (M1-D009)', field_path='verdict')
        try:
            metrics_tuple = tuple(metrics)
        except TypeError:
            raise _model_reports__sve('ReplayReport', 'REPORT-METRICS', 'metrics must be an ordered iterable', field_path='metrics') from None
        if len(metrics_tuple) != 7:
            raise _model_reports__sve('ReplayReport', 'REPORT-METRICS', 'metrics is exactly the seven scalars m, D_all, D_med, p, E_hold, E_idle, R_used_count (M1-D009)', field_path='metrics')
        for element in metrics_tuple:
            _model_reports__check_vstate('ReplayReport', 'metrics', element, _model_reports__is_cint, 'an integer value')
        _model_reports__check_vstate('ReplayReport', 'boundary_states', boundary_states, _model_reports__is_boundary_state_array, 'one flat list of local/resident state unions')
        _model_reports__check_vstate('ReplayReport', 'intervals', intervals, _model_reports__is_interval_collection, 'an unordered ResidencyInterval collection under the frozen (q, load_layer, r, unload_layer) key')
        _model_reports__check_vstate('ReplayReport', 'serving', serving, _model_reports__is_serving_map, 'a routed-gate-ID to embedded-interval map')
        _model_reports__check_vstate('ReplayReport', 'qubit_utilisation', qubit_utilisation, lambda p: _model_reports__is_id_set_layers(p, _model_reports__Q_CODE), 'per-layer unordered sets of anchor IDs')
        _model_reports__check_vstate('ReplayReport', 'occupancy', occupancy, lambda p: _model_reports__is_id_set_layers(p, _model_reports__R_CODE), 'per-layer unordered sets of resonator IDs')
        _model_reports__check_vstate('ReplayReport', 'provenance_counts', provenance_counts, _model_reports__is_counts_l4, 'the four counts (n_orig, n_sw, n_mix, n_empty)')
        if not isinstance(checks, _model_reports_CMap) or not all((isinstance(key, _model_reports_CStr) and len(key.value) > 0 and _model_reports__is_check_outcome(value) for key, value in checks.pairs)):
            raise _model_reports__sve('ReplayReport', 'REPORT-CHECKS', 'checks is a map from ASCII check codes to the closed union pass/fail/not_applicable (M1-D009)', field_path='checks')
        object.__setattr__(self, 'verdict', verdict)
        object.__setattr__(self, 'metrics', metrics_tuple)
        object.__setattr__(self, 'boundary_states', boundary_states)
        object.__setattr__(self, 'intervals', intervals)
        object.__setattr__(self, 'serving', serving)
        object.__setattr__(self, 'qubit_utilisation', qubit_utilisation)
        object.__setattr__(self, 'occupancy', occupancy)
        object.__setattr__(self, 'provenance_counts', provenance_counts)
        object.__setattr__(self, 'checks', checks)

    def to_cser(self) -> CObj:
        return _model_reports_CObj('ReplayReport', 1, [self.verdict, _model_reports_CSeq(list(self.metrics)), self.boundary_states, self.intervals, self.serving, self.qubit_utilisation, self.occupancy, self.provenance_counts, self.checks])


@dataclass(frozen=True)
class SolverObjectiveComponent:
    """One scaled objective component; label vocabulary is M8-owned."""
    label: str
    scale: int
    certified_lb: CUnion
    incumbent_value: CUnion

    def __post_init__(self) -> None:
        _model_reports__require_code('SolverObjectiveComponent', 'SOLVER-LABEL', self.label, 'component label')
        if isinstance(self.scale, bool) or not isinstance(self.scale, int) or self.scale < 1:
            raise _model_reports__sve('SolverObjectiveComponent', 'SOLVER-SCALE', 'scale is a positive integer scaled-objective denominator (M1-D010)', field_path='scale')
        _model_reports__check_vstate('SolverObjectiveComponent', 'certified_lb', self.certified_lb, _model_reports__is_cint, 'an integer in scaled units')
        _model_reports__check_vstate('SolverObjectiveComponent', 'incumbent_value', self.incumbent_value, _model_reports__is_cint, 'an integer in scaled units')

    def to_cser(self) -> CObj:
        return _model_reports_CObj('SolverObjectiveComponent', 1, [_model_reports_CStr(self.label), _model_reports_CInt(self.scale), self.certified_lb, self.incumbent_value])


@dataclass(frozen=True)
class SolverReport:
    """Strictly solver-native report (M1-D010); no hash role exists."""
    status: str
    objective: tuple
    timeout: bool
    runtime_ms: int
    workers: int
    vars_generated: CUnion
    constraints_generated: CUnion
    vars_post_presolve: CUnion
    constraints_post_presolve: CUnion

    def __init__(self, status, objective, timeout, runtime_ms, workers, vars_generated, constraints_generated, vars_post_presolve, constraints_post_presolve) -> None:
        _model_reports__require_code('SolverReport', 'SOLVER-STATUS', status, 'status')
        try:
            objective_tuple = tuple(objective)
        except TypeError:
            raise _model_reports__sve('SolverReport', 'SOLVER-OBJECTIVE', 'objective must be an ordered component list', field_path='objective') from None
        for component in objective_tuple:
            if not isinstance(component, SolverObjectiveComponent):
                raise _model_reports__sve('SolverReport', 'SOLVER-OBJECTIVE', f'objective components must be SolverObjectiveComponent values, not {type(component).__name__}', field_path='objective')
        if not isinstance(timeout, bool):
            raise _model_reports__sve('SolverReport', 'SOLVER-TIMEOUT', 'timeout must be bool', field_path='timeout')
        _model_reports__require_index('SolverReport', 'SOLVER-RUNTIME', runtime_ms, 'runtime_ms')
        _model_reports__require_index('SolverReport', 'SOLVER-WORKERS', workers, 'workers')
        for field_path, value in (('vars_generated', vars_generated), ('constraints_generated', constraints_generated), ('vars_post_presolve', vars_post_presolve), ('constraints_post_presolve', constraints_post_presolve)):
            _model_reports__check_vstate('SolverReport', field_path, value, _model_reports__is_cint, 'an integer')
        object.__setattr__(self, 'status', status)
        object.__setattr__(self, 'objective', objective_tuple)
        object.__setattr__(self, 'timeout', timeout)
        object.__setattr__(self, 'runtime_ms', runtime_ms)
        object.__setattr__(self, 'workers', workers)
        object.__setattr__(self, 'vars_generated', vars_generated)
        object.__setattr__(self, 'constraints_generated', constraints_generated)
        object.__setattr__(self, 'vars_post_presolve', vars_post_presolve)
        object.__setattr__(self, 'constraints_post_presolve', constraints_post_presolve)

    def to_cser(self) -> CObj:
        return _model_reports_CObj('SolverReport', 1, [_model_reports_CStr(self.status), _model_reports_CSeq([component.to_cser() for component in self.objective]), _model_reports_CBool(self.timeout), _model_reports_CInt(self.runtime_ms), _model_reports_CInt(self.workers), self.vars_generated, self.constraints_generated, self.vars_post_presolve, self.constraints_post_presolve])


_model_reports_TYPE_REGISTRY.register('ReplayReport', 1, 9)
_model_reports_TYPE_REGISTRY.register('SolverObjectiveComponent', 1, 4)
_model_reports_TYPE_REGISTRY.register('SolverReport', 1, 9)
_model_reports_TYPE_REGISTRY.register('InstanceMetadata', 1, 9)
_model_reports_TYPE_REGISTRY.register('ResultRecord', 1, 9)
