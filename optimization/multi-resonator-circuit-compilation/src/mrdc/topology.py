from __future__ import annotations
from mrdc.errors import StructuralValidationError as _topology_indexing_StructuralValidationError
StructuralValidationError = _topology_indexing_StructuralValidationError


def _topology_indexing_sve(rule_id: str, detail: str) -> StructuralValidationError:
    return _topology_indexing_StructuralValidationError(type_name='rank_keys', schema_version=None, field_path=None, rule_id=rule_id, detail=detail)


def rank_keys(keys):
    """Rank element keys ascending lexicographically (M2-D002).

    ``keys``: a sequence of equal-length tuples of nonnegative integers.
    Returns the same keys as a tuple in ascending lexicographic order; the
    dense id of a key is its position in the returned tuple.

    Structural errors (``StructuralValidationError``, ``TOPO-KEY-*``):
    malformed keys (``TOPO-KEY-SHAPE``), heterogeneous tuple lengths
    (``TOPO-KEY-ARITY``), and duplicate keys (``TOPO-KEY-DUPLICATE``).
    """
    try:
        raw_keys = tuple(keys)
    except TypeError:
        raise _topology_indexing_sve('TOPO-KEY-SHAPE', 'keys must be a sequence of key tuples') from None
    for key in raw_keys:
        if not isinstance(key, tuple):
            raise _topology_indexing_sve('TOPO-KEY-SHAPE', f'each key must be a tuple of nonnegative integers, not {type(key).__name__} (M2-D002 fixed-length integer key tuples)')
        for element in key:
            if isinstance(element, bool) or not isinstance(element, int):
                raise _topology_indexing_sve('TOPO-KEY-SHAPE', f'key elements must be int, not {type(element).__name__}')
            if element < 0:
                raise _topology_indexing_sve('TOPO-KEY-SHAPE', 'key elements must be >= 0')
    if raw_keys:
        arity = len(raw_keys[0])
        for key in raw_keys:
            if len(key) != arity:
                raise _topology_indexing_sve('TOPO-KEY-ARITY', f"mixed-arity keys: found lengths {arity} and {len(key)}; one ranking's keys are fixed-length (M2-D002)")
    ranked = sorted(raw_keys)
    for position in range(1, len(ranked)):
        if ranked[position] == ranked[position - 1]:
            raise _topology_indexing_sve('TOPO-KEY-DUPLICATE', 'duplicate key; keys identify elements uniquely (M2-D002)')
    return tuple(ranked)


from dataclasses import dataclass
from mrdc.model_instance import (
    Architecture as _topology_constructions_Architecture,
    PhysicalQubitId as _topology_constructions_PhysicalQubitId,
    ResonatorId as _topology_constructions_ResonatorId,
)
Architecture = _topology_constructions_Architecture
_topology_constructions_rank_keys = rank_keys


@dataclass(frozen=True)
class ConstructionResult:
    """One built construction: the canonical architecture plus label maps.

    Plain, frozen, non-serialized record (M2-D007). ``qubit_labels[j]``
    and ``resonator_labels[i]`` are the diagnostic, non-canonical labels
    of dense ids ``j``/``i``; they carry no scientific identity and never
    enter any canonical byte, hash, or ordering.
    """
    architecture: Architecture
    qubit_labels: tuple
    resonator_labels: tuple


def _topology_constructions_finalise(ranked_resonator_keys, resonator_label_pairs, qubit_key_label_pairs, incident_arity):
    """Rank qubit keys, induce incidence, and assemble the result.

    ``ranked_resonator_keys`` is the T1 ``rank_keys`` output for Phase R;
    ``qubit_key_label_pairs`` supplies each Phase-Q key (whose first
    ``incident_arity`` components are assigned resonator ids) with its
    diagnostic label. Label lookups are by exact key; no dict iteration
    order reaches any output.
    """
    resonator_label_of = dict(resonator_label_pairs)
    qubit_label_of = dict(qubit_key_label_pairs)
    ranked_qubit_keys = _topology_constructions_rank_keys(tuple((key for key, _ in qubit_key_label_pairs)))
    incidence = []
    for position, key in enumerate(ranked_qubit_keys):
        for resonator_value in key[:incident_arity]:
            incidence.append((_topology_constructions_PhysicalQubitId(position), _topology_constructions_ResonatorId(resonator_value)))
    architecture = _topology_constructions_Architecture(n_qubits=len(ranked_qubit_keys), n_resonators=len(ranked_resonator_keys), incidence=incidence)
    return ConstructionResult(architecture=architecture, qubit_labels=tuple((qubit_label_of[key] for key in ranked_qubit_keys)), resonator_labels=tuple((resonator_label_of[key] for key in ranked_resonator_keys)))


def build_320_existence() -> ConstructionResult:
    """P1: the (3,2,0) existence seed — edge-incidence patch of K_4."""
    ranked_resonator_keys = _topology_constructions_rank_keys(tuple(((i,) for i in range(4))))
    resonator_rank = {key: position for position, key in enumerate(ranked_resonator_keys)}
    resonator_label_pairs = [(key, f'r{key[0]}') for key in ranked_resonator_keys]
    qubit_key_label_pairs = []
    for i in range(4):
        for j in range(i + 1, 4):
            first = resonator_rank[i,]
            second = resonator_rank[j,]
            low, high = (first, second) if first < second else (second, first)
            qubit_key_label_pairs.append(((low, high), f'q{i}{j}'))
    return _topology_constructions_finalise(ranked_resonator_keys, resonator_label_pairs, qubit_key_label_pairs, 2)


def build_320_study36() -> ConstructionResult:
    """P4: the (3,2,0) study seed — 4x3 periodic honeycomb torus
    (resonators are honeycomb vertices, qubits are the graph edges)."""
    ranked_resonator_keys = _topology_constructions_rank_keys(tuple(((x, y, b) for x in range(4) for y in range(3) for b in range(2))))
    resonator_rank = {key: position for position, key in enumerate(ranked_resonator_keys)}
    resonator_label_pairs = [(key, f'v{key[0]}{key[1]}{key[2]}') for key in ranked_resonator_keys]
    qubit_key_label_pairs = []
    for x in range(4):
        for y in range(3):
            centre = resonator_rank[x, y, 1]
            endpoints = ((resonator_rank[x, y, 0], f'e0_{x}{y}'), (resonator_rank[(x + 1) % 4, y, 0], f'e1_{x}{y}'), (resonator_rank[x, (y + 1) % 3, 0], f'e2_{x}{y}'))
            for partner, label in endpoints:
                low, high = (centre, partner) if centre < partner else (partner, centre)
                qubit_key_label_pairs.append(((low, high), label))
    return _topology_constructions_finalise(ranked_resonator_keys, resonator_label_pairs, qubit_key_label_pairs, 2)


def build_421_study36() -> ConstructionResult:
    """P5: the (4,2,1) study seed — 18-cell periodic cycle, two qubits
    per adjacent cell pair (multiplicity index per M2-D005)."""
    ranked_resonator_keys = _topology_constructions_rank_keys(tuple(((c,) for c in range(18))))
    resonator_rank = {key: position for position, key in enumerate(ranked_resonator_keys)}
    resonator_label_pairs = [(key, f'r{key[0]}') for key in ranked_resonator_keys]
    qubit_key_label_pairs = []
    for c in range(18):
        first = resonator_rank[c,]
        second = resonator_rank[(c + 1) % 18,]
        low, high = (first, second) if first < second else (second, first)
        for k in range(2):
            qubit_key_label_pairs.append(((low, high, k), f'q{c}_{k}'))
    return _topology_constructions_finalise(ranked_resonator_keys, resonator_label_pairs, qubit_key_label_pairs, 2)


def build_631_study36() -> ConstructionResult:
    """P6: the (6,3,1) study seed — 3x6 periodic toroidal triangulation
    (resonators are lattice vertices, qubits are the triangular faces)."""
    ranked_resonator_keys = _topology_constructions_rank_keys(tuple(((x, y) for x in range(3) for y in range(6))))
    resonator_rank = {key: position for position, key in enumerate(ranked_resonator_keys)}
    resonator_label_pairs = [(key, f'v{key[0]}{key[1]}') for key in ranked_resonator_keys]
    qubit_key_label_pairs = []
    for x in range(3):
        for y in range(6):
            x_next = (x + 1) % 3
            y_next = (y + 1) % 6
            up = tuple(sorted((resonator_rank[x, y], resonator_rank[x_next, y], resonator_rank[x, y_next])))
            down = tuple(sorted((resonator_rank[x_next, y], resonator_rank[x, y_next], resonator_rank[x_next, y_next])))
            qubit_key_label_pairs.append((up, f'u{x}{y}'))
            qubit_key_label_pairs.append((down, f'd{x}{y}'))
    return _topology_constructions_finalise(ranked_resonator_keys, resonator_label_pairs, qubit_key_label_pairs, 3)


def build_420_control36() -> ConstructionResult:
    """P7: the (4,2,0) t-control — edge-incidence patch of the periodic
    simple circulant C_18(1,2)."""
    ranked_resonator_keys = _topology_constructions_rank_keys(tuple(((v,) for v in range(18))))
    resonator_rank = {key: position for position, key in enumerate(ranked_resonator_keys)}
    resonator_label_pairs = [(key, f'r{key[0]}') for key in ranked_resonator_keys]
    qubit_key_label_pairs = []
    for v in range(18):
        for delta in (1, 2):
            first = resonator_rank[v,]
            second = resonator_rank[(v + delta) % 18,]
            low, high = (first, second) if first < second else (second, first)
            qubit_key_label_pairs.append(((low, high), f'q{low}_{high}'))
    return _topology_constructions_finalise(ranked_resonator_keys, resonator_label_pairs, qubit_key_label_pairs, 2)


from fractions import Fraction
from mrdc.errors import StructuralValidationError as _topology_derive_StructuralValidationError
StructuralValidationError = _topology_derive_StructuralValidationError
from mrdc.model_instance import (
    Architecture as _topology_derive_Architecture,
    PhysicalQubitId as _topology_derive_PhysicalQubitId,
    ResonatorId as _topology_derive_ResonatorId,
)
Architecture = _topology_derive_Architecture


def _topology_derive_sve(type_name: str, rule_id: str, detail: str) -> StructuralValidationError:
    return _topology_derive_StructuralValidationError(type_name=type_name, schema_version=None, field_path=None, rule_id=rule_id, detail=detail)


def _topology_derive_sorted_intersection(left: tuple, right: tuple) -> tuple:
    """Intersection of two strictly ascending int tuples, ascending."""
    result = []
    i = 0
    j = 0
    while i < len(left) and j < len(right):
        if left[i] == right[j]:
            result.append(left[i])
            i += 1
            j += 1
        elif left[i] < right[j]:
            i += 1
        else:
            j += 1
    return tuple(result)


class TopologyView:
    """Deterministic derived-topology query surface over one Architecture.

    All derived structure is computed once at construction from the
    architecture's canonical incidence tuple (already sorted by ``(q, r)``)
    using dense integer iteration only. Every returned sequence is a tuple
    in an explicitly documented ascending order. The view holds no mutable
    state and never mutates or re-encodes the architecture.
    """
    __slots__ = ('_architecture', '_compat', '_cell', '_gb_edges', '_gb_multiplicities', '_gr_edges', '_components', '_coupling_edges', '_typed_gb_edges', '_typed_gr_edges', '_typed_components')

    def __init__(self, architecture) -> None:
        if not isinstance(architecture, _topology_derive_Architecture):
            raise _topology_derive_sve('TopologyView', 'TOPO-VIEW-ARCH-TYPE', f'a TopologyView derives from an Architecture value, not {type(architecture).__name__}; Architecture@1 is the sole canonical incidence representation (M2-D007)')
        n_qubits = architecture.n_qubits
        n_resonators = architecture.n_resonators
        compat = [[] for _ in range(n_qubits)]
        cell = [[] for _ in range(n_resonators)]
        for qubit, resonator in architecture.incidence:
            compat[qubit.value].append(resonator.value)
            cell[resonator.value].append(qubit.value)
        compat_frozen = tuple((tuple(row) for row in compat))
        cell_frozen = tuple((tuple(row) for row in cell))
        pair_occurrences = []
        for u in range(n_qubits):
            for resonator_value in compat_frozen[u]:
                for v in cell_frozen[resonator_value]:
                    if v > u:
                        pair_occurrences.append((u, v))
        pair_occurrences.sort()
        gb_edges = []
        gb_multiplicities = []
        for pair in pair_occurrences:
            if gb_edges and gb_edges[-1] == pair:
                gb_multiplicities[-1] += 1
            else:
                gb_edges.append(pair)
                gb_multiplicities.append(1)
        resonator_pair_occurrences = []
        for q in range(n_qubits):
            row = compat_frozen[q]
            for i in range(len(row)):
                for j in range(i + 1, len(row)):
                    resonator_pair_occurrences.append((row[i], row[j]))
        resonator_pair_occurrences.sort()
        gr_edges = []
        for pair in resonator_pair_occurrences:
            if not gr_edges or gr_edges[-1] != pair:
                gr_edges.append(pair)
        adjacency = [[] for _ in range(n_qubits)]
        for u, v in gb_edges:
            adjacency[u].append(v)
            adjacency[v].append(u)
        visited = [False] * n_qubits
        components = []
        for start in range(n_qubits):
            if visited[start]:
                continue
            visited[start] = True
            queue = [start]
            head = 0
            members = []
            while head < len(queue):
                current = queue[head]
                head += 1
                members.append(current)
                for neighbour in adjacency[current]:
                    if not visited[neighbour]:
                        visited[neighbour] = True
                        queue.append(neighbour)
            members.sort()
            components.append(tuple(members))
        coupling = []
        for u, v in gb_edges:
            coupling.append((u, v))
            coupling.append((v, u))
        coupling.sort()
        self._architecture = architecture
        self._compat = compat_frozen
        self._cell = cell_frozen
        self._gb_edges = tuple(gb_edges)
        self._gb_multiplicities = tuple(gb_multiplicities)
        self._gr_edges = tuple(gr_edges)
        self._components = tuple(components)
        self._coupling_edges = tuple(coupling)
        self._typed_gb_edges = tuple(((_topology_derive_PhysicalQubitId(u), _topology_derive_PhysicalQubitId(v)) for u, v in self._gb_edges))
        self._typed_gr_edges = tuple(((_topology_derive_ResonatorId(a), _topology_derive_ResonatorId(b)) for a, b in self._gr_edges))
        self._typed_components = tuple((tuple((_topology_derive_PhysicalQubitId(member) for member in component)) for component in self._components))

    def _require_qubit(self, value: object, what: str) -> int:
        if not isinstance(value, _topology_derive_PhysicalQubitId):
            raise _topology_derive_sve('TopologyView', 'TOPO-QUERY-TYPE', f'{what} must be PhysicalQubitId, not {type(value).__name__}')
        if value.value >= self._architecture.n_qubits:
            raise _topology_derive_sve('TopologyView', 'TOPO-QUERY-DOMAIN', f'{what} {value.value} outside the declared domain 0..{self._architecture.n_qubits - 1}')
        return value.value

    def _require_resonator(self, value: object, what: str) -> int:
        if not isinstance(value, _topology_derive_ResonatorId):
            raise _topology_derive_sve('TopologyView', 'TOPO-QUERY-TYPE', f'{what} must be ResonatorId, not {type(value).__name__}')
        if value.value >= self._architecture.n_resonators:
            raise _topology_derive_sve('TopologyView', 'TOPO-QUERY-DOMAIN', f'{what} {value.value} outside the declared domain 0..{self._architecture.n_resonators - 1}')
        return value.value

    @property
    def architecture(self) -> Architecture:
        return self._architecture

    @property
    def n_qubits(self) -> int:
        return self._architecture.n_qubits

    @property
    def n_resonators(self) -> int:
        return self._architecture.n_resonators

    def cell(self, resonator) -> tuple:
        """``cellset(r)``: qubits of the cell, ascending by id."""
        index = self._require_resonator(resonator, 'cell resonator')
        return tuple((_topology_derive_PhysicalQubitId(value) for value in self._cell[index]))

    def compat(self, qubit) -> tuple:
        """``compat(q)``: resonators incident to ``q``, ascending by id."""
        index = self._require_qubit(qubit, 'compat qubit')
        return tuple((_topology_derive_ResonatorId(value) for value in self._compat[index]))

    def deg(self, qubit) -> int:
        """``deg(q) = |compat(q)|``."""
        index = self._require_qubit(qubit, 'deg qubit')
        return len(self._compat[index])

    def resolver_set(self, u, v) -> tuple:
        """Pairwise resolver set ``R_uv``, ascending by resonator id.

        Empty when no resonator is incident to both anchors; the two
        anchors must be distinct (a mediated gate has two distinct
        physical anchors, M1-D005).
        """
        first = self._require_qubit(u, 'resolver anchor')
        second = self._require_qubit(v, 'resolver anchor')
        if first == second:
            raise _topology_derive_sve('TopologyView', 'TOPO-RESOLVER-DISTINCT', 'a pairwise resolver set requires two distinct anchors')
        shared = _topology_derive_sorted_intersection(self._compat[first], self._compat[second])
        return tuple((_topology_derive_ResonatorId(value) for value in shared))

    def resolver_multiplicity(self, u, v) -> int:
        """``|R_uv|`` for two distinct anchors (0 when not a G_B edge)."""
        return len(self.resolver_set(u, v))

    def gb_edges(self) -> tuple:
        """Edges of ``G_B`` as ``(u, v)`` pairs, ``u < v``, ascending."""
        return self._typed_gb_edges

    def gb_edge_multiplicities(self) -> tuple:
        """``((u, v), |R_uv|)`` per G_B edge, in ``gb_edges()`` order."""
        return tuple(((edge, multiplicity) for edge, multiplicity in zip(self._typed_gb_edges, self._gb_multiplicities)))

    def gr_edges(self) -> tuple:
        """Edges of ``G_R`` as ``(r, r')`` pairs, ``r < r'``, ascending."""
        return self._typed_gr_edges

    def connected_components(self) -> tuple:
        """Components of ``G_B``: members ascending, ordered by minimum."""
        return self._typed_components

    def coupling_edges(self) -> tuple:
        """Both directions of every G_B edge as bare int pairs, ascending.

        Export of an already-owned quantity (M2-D017): plain ints, no
        foreign object, no routing semantics.
        """
        return self._coupling_edges


def view(architecture) -> TopologyView:
    """The derived-topology view of one ``Architecture@1`` value."""
    return TopologyView(architecture)


def _topology_derive_uniform(values: tuple):
    """The single common value of a nonempty tuple, else ``None``.

    A uniform parameter of an empty family is not uniquely determined
    (every value satisfies the defining universal statement vacuously), so
    it is ``None`` rather than defaulted; a non-uniform family likewise
    determines no single value.
    """
    if not values:
        return None
    first = values[0]
    for value in values:
        if value != first:
            return None
    return first


@dataclass(frozen=True)
class TopologyInvariants:
    """Exact in-memory topology invariants, indexed by dense IDs.
    
    Uniform scalar fields are None for empty/nonuniform families. Additional overlap
    is zero at degree one, otherwise measured over incident cell pairs; undefined
    or nonuniform overlap is None. rho_arch uses the realised edge count and is
    None below two qubits. f_topo=C(d,2)*t/N(q) requires defined inputs and N(q)>0.
    Balance fields are |Q|*degree and |R|*cell_size. Resolver histogram pairs sort
    by multiplicity. Strict-family formula comparisons belong to the validator.
    """
    n_qubits: int
    n_resonators: int
    n_incidences: int
    cell_sizes: tuple
    degrees: tuple
    cell_size: int | None
    degree: int | None
    overlap: int | None
    neighbour_counts: tuple
    n_q: int | None
    gr_degrees: tuple
    delta_r: int | None
    incidence_balance_lhs: int | None
    incidence_balance_rhs: int | None
    n_gb_edges: int
    n_gr_edges: int
    n_components: int
    rho_arch: Fraction | None
    f_topo: Fraction | None
    resolver_multiplicity_histogram: tuple


def invariants(view) -> TopologyInvariants:
    """Derive the exact observed invariants of one architecture.

    Pure integer/Fraction arithmetic over the view's derived structure; no
    floating point, no external library, no iteration-order dependence.
    """
    if not isinstance(view, TopologyView):
        raise _topology_derive_sve('TopologyInvariants', 'TOPO-INVARIANTS-VIEW-TYPE', f'invariants derive from a TopologyView, not {type(view).__name__}')
    n_qubits = view.n_qubits
    n_resonators = view.n_resonators
    compat = view._compat
    cell = view._cell
    cell_sizes = tuple((len(row) for row in cell))
    degrees = tuple((len(row) for row in compat))
    n_incidences = sum(degrees)
    cell_size = _topology_derive_uniform(cell_sizes)
    degree = _topology_derive_uniform(degrees)
    if degree is None or degree == 0:
        overlap = None
    elif degree == 1:
        overlap = 0
    else:
        observed = []
        for q in range(n_qubits):
            row = compat[q]
            for i in range(len(row)):
                for j in range(i + 1, len(row)):
                    shared = _topology_derive_sorted_intersection(cell[row[i]], cell[row[j]])
                    observed.append(len(shared) - 1)
        overlap = _topology_derive_uniform(tuple(observed))
    neighbour_totals = [0] * n_qubits
    for u, v in view._gb_edges:
        neighbour_totals[u] += 1
        neighbour_totals[v] += 1
    neighbour_counts = tuple(neighbour_totals)
    n_q = _topology_derive_uniform(neighbour_counts)
    gr_totals = [0] * n_resonators
    for a, b in view._gr_edges:
        gr_totals[a] += 1
        gr_totals[b] += 1
    gr_degrees = tuple(gr_totals)
    delta_r = _topology_derive_uniform(gr_degrees)
    balance_lhs = None if degree is None else n_qubits * degree
    balance_rhs = None if cell_size is None else n_resonators * cell_size
    n_gb_edges = len(view._gb_edges)
    n_gr_edges = len(view._gr_edges)
    n_components = len(view._components)
    if n_qubits < 2:
        rho_arch = None
    else:
        rho_arch = Fraction(2 * n_gb_edges, n_qubits * (n_qubits - 1))
    if degree is None or overlap is None or n_q is None or (n_q == 0):
        f_topo = None
    else:
        pairs_of_cells = degree * (degree - 1) // 2
        f_topo = Fraction(pairs_of_cells * overlap, n_q)
    multiplicities = sorted(view._gb_multiplicities)
    histogram = []
    for multiplicity in multiplicities:
        if histogram and histogram[-1][0] == multiplicity:
            histogram[-1] = (multiplicity, histogram[-1][1] + 1)
        else:
            histogram.append((multiplicity, 1))
    return TopologyInvariants(n_qubits=n_qubits, n_resonators=n_resonators, n_incidences=n_incidences, cell_sizes=cell_sizes, degrees=degrees, cell_size=cell_size, degree=degree, overlap=overlap, neighbour_counts=neighbour_counts, n_q=n_q, gr_degrees=gr_degrees, delta_r=delta_r, incidence_balance_lhs=balance_lhs, incidence_balance_rhs=balance_rhs, n_gb_edges=n_gb_edges, n_gr_edges=n_gr_edges, n_components=n_components, rho_arch=rho_arch, f_topo=f_topo, resolver_multiplicity_histogram=tuple(histogram))


from mrdc.errors import StructuralValidationError as _topology_validate_StructuralValidationError
StructuralValidationError = _topology_validate_StructuralValidationError
from mrdc.errors import _is_printable_ascii as _topology_validate_is_printable_ascii
from mrdc.model_instance import (
    PhysicalQubitId as _topology_validate_PhysicalQubitId,
    ResonatorId as _topology_validate_ResonatorId,
)
_topology_validate_TopologyInvariants = TopologyInvariants
_topology_validate_TopologyView = TopologyView
_topology_validate_invariants = invariants
_topology_validate_view = view
TopologyInvariants = _topology_validate_TopologyInvariants
TopologyView = _topology_validate_TopologyView
CHECK_CODES = ('V01-CELL-SIZE', 'V02-DEGREE', 'V03-OVERLAP', 'V04-NO-TRIPLE', 'V05-DISTINCT-CELLS', 'V06-BALANCE', 'V07-GR-REGULAR', 'V08-GB-REGULAR', 'V09-CONNECTED', 'V10-NECESSARY', 'V11-RESOLVER-BOUND', 'V12-DENSITY-SCREEN', 'V13-FROZEN-VALUES')
_topology_validate_STATUS_PASS = 'pass'
_topology_validate_STATUS_FAIL = 'fail'
_topology_validate_STATUS_NOT_APPLICABLE = 'not_applicable'
_topology_validate_STATUSES = (_topology_validate_STATUS_PASS, _topology_validate_STATUS_FAIL, _topology_validate_STATUS_NOT_APPLICABLE)
_topology_validate_DENSITY_BOUND = Fraction(2, 5)
_topology_validate_EXPECTED_FIELDS = ('n_qubits', 'n_resonators', 'cell_size', 'degree', 'overlap', 'n_q', 'delta_r', 'rho_arch', 'f_topo')
_topology_validate_UNDETERMINED = 'family parameters (s, d, t) are neither claimed nor uniquely determined by the architecture'


def _topology_validate_sve(type_name: str, rule_id: str, detail: str) -> StructuralValidationError:
    return _topology_validate_StructuralValidationError(type_name=type_name, schema_version=None, field_path=None, rule_id=rule_id, detail=detail)


def _topology_validate_fmt(value) -> str:
    """Deterministic rendering of an exact scalar (int or Fraction)."""
    if isinstance(value, Fraction):
        return f'{value.numerator}/{value.denominator}'
    return str(value)


@dataclass(frozen=True)
class CheckOutcome:
    """Outcome of one validator check: code, status, deterministic detail.

    ``status`` is exactly ``"pass"``, ``"fail"``, or ``"not_applicable"``
    (M2-D013). ``detail`` is a printable-ASCII diagnostic built only from
    exact scalars; it is empty for a plain pass.
    """
    code: str
    status: str
    detail: str

    def __post_init__(self) -> None:
        if self.code not in CHECK_CODES:
            raise _topology_validate_sve('CheckOutcome', 'TOPO-CHECK-CODE', 'outcome code must be one of the frozen CHECK_CODES')
        if self.status not in _topology_validate_STATUSES:
            raise _topology_validate_sve('CheckOutcome', 'TOPO-CHECK-STATUS', 'outcome status is exactly pass, fail, or not_applicable (M2-D013)')
        if not isinstance(self.detail, str) or not _topology_validate_is_printable_ascii(self.detail):
            raise _topology_validate_sve('CheckOutcome', 'TOPO-CHECK-DETAIL', 'outcome detail must be a printable-ASCII string')


@dataclass(frozen=True)
class ExpectedTopologyValues:
    """Caller-supplied frozen expected topology values for V13.

    Deterministic, non-serialized record (M2-D007). Every field is
    optional; ``None`` means "not supplied, do not compare". Supplied
    values must be exact ``int`` or ``Fraction`` (M2-D014); comparisons
    run in the declared field order.
    """
    n_qubits: int | None = None
    n_resonators: int | None = None
    cell_size: int | None = None
    degree: int | None = None
    overlap: int | None = None
    n_q: int | None = None
    delta_r: int | None = None
    rho_arch: Fraction | None = None
    f_topo: Fraction | None = None

    def __post_init__(self) -> None:
        for name in _topology_validate_EXPECTED_FIELDS:
            value = getattr(self, name)
            if value is None:
                continue
            if isinstance(value, bool) or not isinstance(value, (int, Fraction)):
                raise _topology_validate_sve('ExpectedTopologyValues', 'TOPO-EXPECTED-VALUE-TYPE', f'{name} must be exact int or Fraction, not {type(value).__name__}; no float enters any topology quantity (M2-D014)')


@dataclass(frozen=True)
class IncidenceValidationReport:
    """Complete validator report: one outcome per check, frozen order.

    In-memory diagnostic record only (M2-D007): never serialised, never
    hashed. Construction enforces that ``outcomes`` carries exactly one
    outcome per frozen check code, in ``CHECK_CODES`` order, so a report
    can never reorder, omit, or duplicate a check.
    """
    outcomes: tuple

    def __post_init__(self) -> None:
        try:
            outcome_tuple = tuple(self.outcomes)
        except TypeError:
            raise _topology_validate_sve('IncidenceValidationReport', 'TOPO-REPORT-SHAPE', 'outcomes must be an ordered iterable of CheckOutcome values') from None
        for outcome in outcome_tuple:
            if not isinstance(outcome, CheckOutcome):
                raise _topology_validate_sve('IncidenceValidationReport', 'TOPO-REPORT-SHAPE', f'outcomes must be CheckOutcome values, not {type(outcome).__name__}')
        if tuple((outcome.code for outcome in outcome_tuple)) != CHECK_CODES:
            raise _topology_validate_sve('IncidenceValidationReport', 'TOPO-REPORT-ORDER', 'a report carries exactly one outcome per frozen check code in CHECK_CODES order (M2-D013)')
        object.__setattr__(self, 'outcomes', outcome_tuple)

    def outcome(self, code: str) -> CheckOutcome:
        """The outcome of one check code."""
        for outcome in self.outcomes:
            if outcome.code == code:
                return outcome
        raise _topology_validate_sve('IncidenceValidationReport', 'TOPO-REPORT-CODE', 'unknown check code; codes are the frozen CHECK_CODES')

    def failed_codes(self) -> tuple:
        """Codes of all failed checks, in frozen CHECK_CODES order."""
        return tuple((outcome.code for outcome in self.outcomes if outcome.status == _topology_validate_STATUS_FAIL))

    @property
    def is_valid(self) -> bool:
        """True when no check failed (not_applicable does not fail)."""
        return not self.failed_codes()


def _topology_validate_passed(code: str) -> CheckOutcome:
    return CheckOutcome(code=code, status=_topology_validate_STATUS_PASS, detail='')


def _topology_validate_failed(code: str, detail: str) -> CheckOutcome:
    return CheckOutcome(code=code, status=_topology_validate_STATUS_FAIL, detail=detail)


def _topology_validate_na(code: str, detail: str) -> CheckOutcome:
    return CheckOutcome(code=code, status=_topology_validate_STATUS_NOT_APPLICABLE, detail=detail)


def _topology_validate_check_v01(inv: TopologyInvariants, s_eff) -> CheckOutcome:
    """(i) every resonator cell has the common size s, s >= 1."""
    code = 'V01-CELL-SIZE'
    if inv.n_resonators == 0:
        return _topology_validate_failed(code, 'no resonator cell exists to exhibit s')
    if s_eff is None:
        return _topology_validate_failed(code, f'cell sizes are not uniform: range {_topology_validate_fmt(min(inv.cell_sizes))}..{_topology_validate_fmt(max(inv.cell_sizes))}')
    if s_eff < 1:
        return _topology_validate_failed(code, 'uniform cell size is 0; strict patches need s >= 1')
    if inv.cell_size is None:
        return _topology_validate_failed(code, f'cell sizes are not uniformly s = {_topology_validate_fmt(s_eff)}: range {_topology_validate_fmt(min(inv.cell_sizes))}..{_topology_validate_fmt(max(inv.cell_sizes))}')
    if inv.cell_size != s_eff:
        return _topology_validate_failed(code, f'uniform cell size {_topology_validate_fmt(inv.cell_size)} differs from claimed s = {_topology_validate_fmt(s_eff)}')
    return _topology_validate_passed(code)


def _topology_validate_check_v02(inv: TopologyInvariants, d_eff) -> CheckOutcome:
    """(ii) every qubit has the common incidence degree d, d >= 1."""
    code = 'V02-DEGREE'
    if inv.n_qubits == 0:
        return _topology_validate_failed(code, 'no qubit exists to exhibit d')
    if d_eff is None:
        return _topology_validate_failed(code, f'qubit degrees are not uniform: range {_topology_validate_fmt(min(inv.degrees))}..{_topology_validate_fmt(max(inv.degrees))}')
    if d_eff < 1:
        return _topology_validate_failed(code, 'uniform degree is 0; strict patches need d >= 1')
    if inv.degree is None:
        return _topology_validate_failed(code, f'qubit degrees are not uniformly d = {_topology_validate_fmt(d_eff)}: range {_topology_validate_fmt(min(inv.degrees))}..{_topology_validate_fmt(max(inv.degrees))}')
    if inv.degree != d_eff:
        return _topology_validate_failed(code, f'uniform degree {_topology_validate_fmt(inv.degree)} differs from claimed d = {_topology_validate_fmt(d_eff)}')
    return _topology_validate_passed(code)


def _topology_validate_check_v03(inv: TopologyInvariants, d_eff, t_eff) -> CheckOutcome:
    """(iii) every pair of cells incident to a fixed qubit shares exactly
    t additional qubits; vacuous with canonical t = 0 when d <= 1."""
    code = 'V03-OVERLAP'
    if d_eff is not None and d_eff <= 1:
        return _topology_validate_na(code, 'pairwise-overlap clause is vacuous at d <= 1; canonical t = 0')
    if d_eff is None:
        return _topology_validate_failed(code, _topology_validate_UNDETERMINED)
    if inv.overlap is None:
        return _topology_validate_failed(code, 'pairwise additional overlaps are not uniformly a single t')
    if inv.overlap != t_eff:
        return _topology_validate_failed(code, f'uniform overlap {_topology_validate_fmt(inv.overlap)} differs from claimed t = {_topology_validate_fmt(t_eff)}')
    return _topology_validate_passed(code)


def _topology_validate_check_v04(view_obj: TopologyView, d_eff) -> CheckOutcome:
    """(iv) no second qubit lies in three cells incident to one focal
    qubit; vacuous when the effective d <= 2. When d is undetermined the
    parameter-free condition is still evaluated."""
    code = 'V04-NO-TRIPLE'
    if d_eff is not None and d_eff <= 2:
        return _topology_validate_na(code, 'no-triple-overlap clause is vacuous at d <= 2: fewer than three cells are incident to any focal qubit')
    n_qubits = view_obj.n_qubits
    violations = []
    for focal in range(n_qubits):
        counts = [0] * n_qubits
        for resonator in view_obj.compat(_topology_validate_PhysicalQubitId(focal)):
            for member in view_obj.cell(resonator):
                counts[member.value] += 1
        for other in range(n_qubits):
            if other != focal and counts[other] >= 3:
                violations.append((focal, other))
    if violations:
        focal, other = violations[0]
        return _topology_validate_failed(code, f'qubit {other} lies in 3 or more cells incident to qubit {focal} ({len(violations)} ordered violation pair(s))')
    return _topology_validate_passed(code)


def _topology_validate_check_v05(view_obj: TopologyView) -> CheckOutcome:
    """(v) distinct resonators induce distinct cells."""
    code = 'V05-DISTINCT-CELLS'
    labelled = []
    for index in range(view_obj.n_resonators):
        members = tuple((member.value for member in view_obj.cell(_topology_validate_ResonatorId(index))))
        labelled.append((members, index))
    labelled.sort()
    for position in range(1, len(labelled)):
        if labelled[position][0] == labelled[position - 1][0]:
            first = labelled[position - 1][1]
            second = labelled[position][1]
            return _topology_validate_failed(code, f'resonators {first} and {second} induce identical cells')
    return _topology_validate_passed(code)


def _topology_validate_check_v06(inv: TopologyInvariants, s_eff, d_eff) -> CheckOutcome:
    """(vi) the balance identity |Q|d = |R|s (eq:incidence-balance)."""
    code = 'V06-BALANCE'
    if s_eff is None or d_eff is None:
        return _topology_validate_failed(code, _topology_validate_UNDETERMINED)
    lhs = inv.n_qubits * d_eff
    rhs = inv.n_resonators * s_eff
    if lhs != rhs:
        return _topology_validate_failed(code, f'|Q|d = {_topology_validate_fmt(lhs)} but |R|s = {_topology_validate_fmt(rhs)}')
    return _topology_validate_passed(code)


def _topology_validate_check_v07(inv: TopologyInvariants, s_eff, d_eff, t_eff) -> CheckOutcome:
    """(vii) G_R is delta_R-regular with eq:cell-adjacency-degree."""
    code = 'V07-GR-REGULAR'
    if s_eff is None or d_eff is None or t_eff is None:
        return _topology_validate_failed(code, _topology_validate_UNDETERMINED)
    expected = Fraction(s_eff * (d_eff - 1), t_eff + 1)
    for index in range(inv.n_resonators):
        if inv.gr_degrees[index] != expected:
            return _topology_validate_failed(code, f'resonator {index} has cell-adjacency degree {_topology_validate_fmt(inv.gr_degrees[index])}, expected s(d-1)/(t+1) = {_topology_validate_fmt(expected)}')
    return _topology_validate_passed(code)


def _topology_validate_check_v08(inv: TopologyInvariants, s_eff, d_eff, t_eff) -> CheckOutcome:
    """(viii) G_B is N(q)-regular with eq:Nq."""
    code = 'V08-GB-REGULAR'
    if s_eff is None or d_eff is None or t_eff is None:
        return _topology_validate_failed(code, _topology_validate_UNDETERMINED)
    pairs_of_cells = d_eff * (d_eff - 1) // 2
    expected = d_eff * (s_eff - 1) - pairs_of_cells * t_eff
    for index in range(inv.n_qubits):
        if inv.neighbour_counts[index] != expected:
            return _topology_validate_failed(code, f'qubit {index} has {_topology_validate_fmt(inv.neighbour_counts[index])} G_B neighbours, expected d(s-1)-C(d,2)t = {_topology_validate_fmt(expected)}')
    return _topology_validate_passed(code)


def _topology_validate_check_v09(inv: TopologyInvariants, study_seed: bool) -> CheckOutcome:
    """Study-seed connectivity: connected G_B where declared applicable."""
    code = 'V09-CONNECTED'
    if not study_seed:
        return _topology_validate_na(code, 'patch is not declared a study seed; connectivity condition exempt (thesis.tex:475, M2-D009)')
    if inv.n_components == 1:
        return _topology_validate_passed(code)
    return _topology_validate_failed(code, f'G_B has {_topology_validate_fmt(inv.n_components)} connected components; a study seed requires exactly 1')


def _topology_validate_check_v10(inv: TopologyInvariants, s_eff, d_eff, t_eff) -> CheckOutcome:
    """Necessary arithmetic conditions (eq:strict-necessary-conditions)."""
    code = 'V10-NECESSARY'
    if s_eff is None or d_eff is None or t_eff is None:
        return _topology_validate_failed(code, _topology_validate_UNDETERMINED)
    failed_clauses = []
    if s_eff < 1:
        failed_clauses.append('s >= 1')
    if d_eff < 1:
        failed_clauses.append('d >= 1')
    if s_eff >= 1 and inv.n_qubits * d_eff % s_eff != 0:
        failed_clauses.append('s | |Q|d')
    if s_eff * (d_eff - 1) % (t_eff + 1) != 0:
        failed_clauses.append('(t+1) | s(d-1)')
    if (d_eff - 1) * t_eff > s_eff - 1:
        failed_clauses.append('(d-1)t <= s-1')
    if d_eff >= 2 and t_eff > s_eff - 2:
        failed_clauses.append('t <= s-2')
    pairs_of_cells = d_eff * (d_eff - 1) // 2
    formula_n = d_eff * (s_eff - 1) - pairs_of_cells * t_eff
    if formula_n > inv.n_qubits - 1:
        failed_clauses.append('N(q) <= |Q|-1')
    if Fraction(s_eff * (d_eff - 1), t_eff + 1) > inv.n_resonators - 1:
        failed_clauses.append('delta_R <= |R|-1')
    if failed_clauses:
        return _topology_validate_failed(code, 'failed clauses: ' + '; '.join(failed_clauses))
    return _topology_validate_passed(code)


def _topology_validate_check_v11(inv: TopologyInvariants) -> CheckOutcome:
    """Resolver-multiplicity bound |R_e| <= 2 (eq:strict-resolver-bound)."""
    code = 'V11-RESOLVER-BOUND'
    for multiplicity, count in inv.resolver_multiplicity_histogram:
        if multiplicity > 2:
            return _topology_validate_failed(code, f'{_topology_validate_fmt(count)} G_B edge(s) have resolver multiplicity {_topology_validate_fmt(multiplicity)} > 2')
    return _topology_validate_passed(code)


def _topology_validate_check_v12(inv: TopologyInvariants, study_seed: bool) -> CheckOutcome:
    """Sparsity screen rho_arch <= 2/5 for the study seeds P4-P7."""
    code = 'V12-DENSITY-SCREEN'
    if not study_seed:
        return _topology_validate_na(code, 'patch is not declared a study seed; density screen exempt for existence seeds (tab:patches caption, M2-D009)')
    if inv.rho_arch is None:
        return _topology_validate_failed(code, 'rho_arch is undetermined (|Q| < 2); the density screen cannot be certified')
    if inv.rho_arch > _topology_validate_DENSITY_BOUND:
        return _topology_validate_failed(code, f'rho_arch = {_topology_validate_fmt(inv.rho_arch)} exceeds the bound {_topology_validate_fmt(_topology_validate_DENSITY_BOUND)}')
    return _topology_validate_passed(code)


def _topology_validate_check_v13(inv: TopologyInvariants, expected) -> CheckOutcome:
    """Equality with caller-supplied frozen expected values, where supplied."""
    code = 'V13-FROZEN-VALUES'
    if expected is None:
        return _topology_validate_na(code, 'no expected topology values supplied')
    mismatched = []
    any_supplied = False
    for name in _topology_validate_EXPECTED_FIELDS:
        wanted = getattr(expected, name)
        if wanted is None:
            continue
        any_supplied = True
        actual = getattr(inv, name)
        if actual is None or actual != wanted:
            mismatched.append(f'{name}: expected {_topology_validate_fmt(wanted)}, derived ' + ('none' if actual is None else _topology_validate_fmt(actual)))
    if not any_supplied:
        return _topology_validate_na(code, 'no expected topology values supplied')
    if mismatched:
        return _topology_validate_failed(code, '; '.join(mismatched))
    return _topology_validate_passed(code)


def _topology_validate_require_study_seed(value: object) -> None:
    if not isinstance(value, bool):
        raise _topology_validate_sve('validate_patch', 'TOPO-VALIDATE-FLAG', f'study_seed must be bool, not {type(value).__name__}')


def _topology_validate_require_claimed_family(claimed_family: object) -> None:
    if claimed_family is None:
        return
    if not (isinstance(claimed_family, tuple) and len(claimed_family) == 3):
        raise _topology_validate_sve('validate_patch', 'TOPO-CLAIMED-FAMILY', f'claimed_family must be None or an (s, d, t) tuple of three ints, not {type(claimed_family).__name__}')
    for name, value in zip(('s', 'd', 't'), claimed_family):
        if isinstance(value, bool) or not isinstance(value, int):
            raise _topology_validate_sve('validate_patch', 'TOPO-CLAIMED-FAMILY', f'claimed {name} must be int, not {type(value).__name__}')
    s_claim, d_claim, t_claim = claimed_family
    if s_claim < 1 or d_claim < 1 or t_claim < 0:
        raise _topology_validate_sve('validate_patch', 'TOPO-CLAIMED-FAMILY', f'claimed family ({_topology_validate_fmt(s_claim)}, {_topology_validate_fmt(d_claim)}, {_topology_validate_fmt(t_claim)}) is malformed: requires s >= 1, d >= 1, t >= 0')


def validate_patch(architecture, *, claimed_family: tuple | None=None, study_seed: bool, expected: ExpectedTopologyValues | None=None) -> IncidenceValidationReport:
    """Return every incidence-check outcome in CHECK_CODES order.
    
    claimed_family supplies (s,d,t), otherwise observed uniform values are used.
    study_seed controls connectivity/density applicability; expected supplies
    optional exact oracle values. Scientific check failure is reported, not raised.
    """
    _topology_validate_require_study_seed(study_seed)
    _topology_validate_require_claimed_family(claimed_family)
    if expected is not None and (not isinstance(expected, ExpectedTopologyValues)):
        raise _topology_validate_sve('validate_patch', 'TOPO-EXPECTED-SHAPE', f'expected must be None or an ExpectedTopologyValues record, not {type(expected).__name__}')
    view_obj = _topology_validate_view(architecture)
    inv = _topology_validate_invariants(view_obj)
    if claimed_family is None:
        s_eff, d_eff, t_eff = (inv.cell_size, inv.degree, inv.overlap)
    else:
        s_eff, d_eff, t_eff = claimed_family
    outcomes = (_topology_validate_check_v01(inv, s_eff), _topology_validate_check_v02(inv, d_eff), _topology_validate_check_v03(inv, d_eff, t_eff), _topology_validate_check_v04(view_obj, d_eff), _topology_validate_check_v05(view_obj), _topology_validate_check_v06(inv, s_eff, d_eff), _topology_validate_check_v07(inv, s_eff, d_eff, t_eff), _topology_validate_check_v08(inv, s_eff, d_eff, t_eff), _topology_validate_check_v09(inv, study_seed), _topology_validate_check_v10(inv, s_eff, d_eff, t_eff), _topology_validate_check_v11(inv), _topology_validate_check_v12(inv, study_seed), _topology_validate_check_v13(inv, expected))
    return IncidenceValidationReport(outcomes=outcomes)


def require_valid(report) -> IncidenceValidationReport:
    """Retention gate: raise on any failed check, else return the report.

    Raises ``StructuralValidationError`` (rule ``TOPO-RETENTION-FAILED``,
    M2-D008) naming every failed check code in frozen order. A report with
    only ``pass`` and ``not_applicable`` outcomes passes the gate.
    """
    if not isinstance(report, IncidenceValidationReport):
        raise _topology_validate_sve('require_valid', 'TOPO-RETENTION-INPUT', f'the retention gate takes an IncidenceValidationReport, not {type(report).__name__}')
    failed = report.failed_codes()
    if failed:
        raise _topology_validate_sve('require_valid', 'TOPO-RETENTION-FAILED', 'failed checks: ' + ','.join(failed))
    return report


from mrdc.errors import StructuralValidationError as _topology_interop_StructuralValidationError
StructuralValidationError = _topology_interop_StructuralValidationError
from mrdc.model_instance import Architecture as _topology_interop_Architecture
Architecture = _topology_interop_Architecture
_topology_interop_TopologyView = TopologyView


def _topology_interop_sve(type_name: str, rule_id: str, detail: str) -> StructuralValidationError:
    return _topology_interop_StructuralValidationError(type_name=type_name, schema_version=None, field_path=None, rule_id=rule_id, detail=detail)


def to_coupling_map(view_obj):
    """Render ``view.coupling_edges()`` as a Qiskit ``CouplingMap``.

    Export only (M2-D017): both directions of every G_B edge, already
    deterministic bare int pairs, are handed to the foreign constructor.
    No import direction exists and the returned foreign object is never
    stored in any M2 record. Qiskit is the sole optional runtime extra;
    when it is absent this raises a structured ``TOPO-INTEROP-EXTRA``
    error instead of leaking an ImportError.
    """
    if not isinstance(view_obj, _topology_interop_TopologyView):
        raise _topology_interop_sve('to_coupling_map', 'TOPO-INTEROP-VIEW', f'expected a TopologyView, not {type(view_obj).__name__}')
    try:
        from qiskit.transpiler import CouplingMap
    except ImportError:
        raise _topology_interop_sve('to_coupling_map', 'TOPO-INTEROP-EXTRA', 'Qiskit is not installed; the CouplingMap export is an optional interop extra — install the exact qiskit pin recorded in requirements-interop.txt into a separate extras environment; it is never required by the M2 core (M2-D015/M2-D017)') from None
    return CouplingMap(couplinglist=[list(edge) for edge in view_obj.coupling_edges()])


from mrdc.canonical import (
    CInt as _topology_registry_CInt,
    CSeq as _topology_registry_CSeq,
    CStr as _topology_registry_CStr,
    vstate_na as _topology_registry_vstate_na,
    vstate_val as _topology_registry_vstate_val,
)
from mrdc.errors import StructuralValidationError as _topology_registry_StructuralValidationError
StructuralValidationError = _topology_registry_StructuralValidationError
from mrdc.model_instance import Architecture as _topology_registry_Architecture
Architecture = _topology_registry_Architecture
_topology_registry_build_320_existence = build_320_existence
_topology_registry_build_320_study36 = build_320_study36
_topology_registry_build_420_control36 = build_420_control36
_topology_registry_build_421_study36 = build_421_study36
_topology_registry_build_631_study36 = build_631_study36
_topology_registry_ExpectedTopologyValues = ExpectedTopologyValues
_topology_registry_require_valid = require_valid
_topology_registry_validate_patch = validate_patch
PATCH_IDS = ('p01_320_existence', 'p04_320_study36', 'p05_421_study36', 'p06_631_study36', 'p07_420_control36')
_topology_registry_STUDY_SEED_ROLES = ('study_seed', 't_control')


def _topology_registry_sve(type_name: str, rule_id: str, detail: str) -> StructuralValidationError:
    return _topology_registry_StructuralValidationError(type_name=type_name, schema_version=None, field_path=None, rule_id=rule_id, detail=detail)


@dataclass(frozen=True)
class PatchDeclaration:
    """Frozen, non-serialized per-patch metadata declaration (M2-D006).

    ``family`` is the ``(s, d, t)`` triple; ``boundary_type`` is a
    printable-ASCII code, or ``None`` meaning mathematically not
    applicable (rendered as the M1 VState ``na`` variant by
    ``metadata_values``, per M2-D006 for the existence seeds).
    ``construction_label`` is diagnostic metadata, never architecture
    identity.
    """
    patch_id: str
    family: tuple
    role: str
    boundary_type: str | None
    construction_label: str

    def metadata_values(self) -> tuple:
        """The four M1 ``InstanceMetadata`` metadata field values.

        Accepted M2 plan (section 10.5) contract: returns the tuple
        ``(family, role, boundary_type, construction_label)`` of four
        VState ``CUnion`` values, in exactly that order, built through
        the existing M1 VState constructors: ``family`` is ``val`` of
        the (s, d, t) integer l3; ``role`` and ``construction_label``
        are ``val`` of their ASCII codes; ``boundary_type`` is ``val``
        of its code, or the ``na`` variant where the distinction is
        mathematically not applicable.
        """
        s, d, t = self.family
        if self.boundary_type is None:
            boundary = _topology_registry_vstate_na()
        else:
            boundary = _topology_registry_vstate_val(_topology_registry_CStr(self.boundary_type))
        return (_topology_registry_vstate_val(_topology_registry_CSeq([_topology_registry_CInt(s), _topology_registry_CInt(d), _topology_registry_CInt(t)])), _topology_registry_vstate_val(_topology_registry_CStr(self.role)), boundary, _topology_registry_vstate_val(_topology_registry_CStr(self.construction_label)))


_topology_registry_DECLARATIONS = {
    'p01_320_existence': PatchDeclaration(patch_id='p01_320_existence', family=(3, 2, 0), role='existence', boundary_type=None, construction_label='k4_edge_incidence'),
    'p04_320_study36': PatchDeclaration(patch_id='p04_320_study36', family=(3, 2, 0), role='study_seed', boundary_type='periodic_toroidal', construction_label='honeycomb_torus_4x3'),
    'p05_421_study36': PatchDeclaration(patch_id='p05_421_study36', family=(4, 2, 1), role='study_seed', boundary_type='periodic_cyclic', construction_label='cycle18_pair'),
    'p06_631_study36': PatchDeclaration(patch_id='p06_631_study36', family=(6, 3, 1), role='study_seed', boundary_type='periodic_toroidal', construction_label='tri_torus_3x6'),
    'p07_420_control36': PatchDeclaration(patch_id='p07_420_control36', family=(4, 2, 0), role='t_control', boundary_type='periodic_cyclic', construction_label='circulant18_1_2_edge_incidence'),
}
EXPECTED = {
    'p01_320_existence': _topology_registry_ExpectedTopologyValues(n_qubits=6, n_resonators=4, n_q=4, rho_arch=Fraction(4, 5), delta_r=3, f_topo=Fraction(0)),
    'p04_320_study36': _topology_registry_ExpectedTopologyValues(n_qubits=36, n_resonators=24, n_q=4, rho_arch=Fraction(4, 35), delta_r=3, f_topo=Fraction(0)),
    'p05_421_study36': _topology_registry_ExpectedTopologyValues(n_qubits=36, n_resonators=18, n_q=5, rho_arch=Fraction(1, 7), delta_r=2, f_topo=Fraction(1, 5)),
    'p06_631_study36': _topology_registry_ExpectedTopologyValues(n_qubits=36, n_resonators=18, n_q=12, rho_arch=Fraction(12, 35), delta_r=6, f_topo=Fraction(1, 4)),
    'p07_420_control36': _topology_registry_ExpectedTopologyValues(n_qubits=36, n_resonators=18, n_q=6, rho_arch=Fraction(6, 35), delta_r=4, f_topo=Fraction(0)),
}
_topology_registry_BUILDERS = {
    'p01_320_existence': _topology_registry_build_320_existence,
    'p04_320_study36': _topology_registry_build_320_study36,
    'p05_421_study36': _topology_registry_build_421_study36,
    'p06_631_study36': _topology_registry_build_631_study36,
    'p07_420_control36': _topology_registry_build_420_control36,
}


@dataclass(frozen=True)
class RetainedPatch:
    """One admitted retained patch (frozen, non-serialized; M2-D007).

    ``content_hash`` delegates to the architecture's ``content_hash`` —
    the sole H_B path. Labels are diagnostic only and never enter it.
    """
    declaration: PatchDeclaration
    architecture: Architecture
    qubit_labels: tuple
    resonator_labels: tuple

    def content_hash(self) -> str:
        """H_B of the retained architecture (Appendix-A row 2)."""
        return self.architecture.content_hash()


def retained_patch(patch_id) -> RetainedPatch:
    """Build, validate, and admit one frozen retained patch.

    The built architecture is admitted only after the unmodified T2
    validator passes with the declared claimed family, the frozen
    study-seed applicability, and the exact Table 3.1 expected values;
    the T2 retention gate raises on any failure, so no invalid patch can
    escape. Unknown patch ids are structural errors.
    """
    if not isinstance(patch_id, str) or patch_id not in PATCH_IDS:
        raise _topology_registry_sve('RetainedPatch', 'TOPO-PATCH-ID', 'patch_id must be one of the frozen PATCH_IDS')
    declaration = _topology_registry_DECLARATIONS[patch_id]
    built = _topology_registry_BUILDERS[patch_id]()
    report = _topology_registry_validate_patch(built.architecture, claimed_family=declaration.family, study_seed=declaration.role in _topology_registry_STUDY_SEED_ROLES, expected=EXPECTED[patch_id])
    _topology_registry_require_valid(report)
    return RetainedPatch(declaration=declaration, architecture=built.architecture, qubit_labels=built.qubit_labels, resonator_labels=built.resonator_labels)
