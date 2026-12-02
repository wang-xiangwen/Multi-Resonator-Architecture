from dataclasses import dataclass
from hashlib import sha256
import json
from copy import deepcopy
from mrdc.canonical import _canonical_canonical_bytes as _production_layouts__production_placement_canonical_bytes
from mrdc.model_instance import (
    Circuit as _production_layouts__production_placement_Circuit,
    Placement as _production_layouts__production_placement_Placement,
    LogicalQubitId as _production_layouts__production_placement_LogicalQubitId,
    PhysicalQubitId as _production_layouts__production_placement_PhysicalQubitId,
)
from mrdc.compile import (
    LogicalCircuitData as _production_layouts__production_placement_LogicalCircuitData,
    LogicalOpData as _production_layouts__production_placement_LogicalOpData,
    normalise_logical as _production_layouts__production_placement_normalise_logical,
)
from mrdc.bounds import (
    logical_interactions as _production_layouts__production_placement_logical_interactions,
    INCLUDED_LOGICAL_INTERACTION_LABELS as _production_layouts__production_placement_INCLUDED_LOGICAL_INTERACTION_LABELS,
)
from mrdc.topology import TopologyView as _production_layouts__production_placement_TopologyView
from mrdc.production_contracts import AuthorityRefusal as _production_layouts__production_placement_AuthorityRefusal
from mrdc.production_contracts import (
    projection_bytes as _production_layouts__production_placement_projection_bytes,
    require_projection_match as _production_layouts__production_placement_require_projection_match,
)
METHODS = ('STANDARD',)


def require_placement(ok, code, detail):
    if not ok:
        raise _production_layouts__production_placement_AuthorityRefusal('R3-' + code, detail)


def standard_configuration():
    return {'type': 'R3StandardConfiguration', 'schema_version': 1, 'qiskit': '2.5.2', 'layout': 'SabreLayout', 'seed': 0, 'max_iterations': 3, 'routing_pass': 'SabreSwap', 'heuristic': 'decay', 'swap_seed': 0, 'fake_run': True, 'trials': 5, 'coupling_order': 'TopologyView.coupling_edges'}


def logical_data(circuit):
    require_placement(type(circuit) is _production_layouts__production_placement_Circuit, 'INPUT', 'normalized Circuit required')
    data = _production_layouts__production_placement_LogicalCircuitData(circuit.n_logical_qubits, tuple((_production_layouts__production_placement_LogicalOpData(g.op_label, tuple((q.value for q in g.operands)), g.params) for g in circuit.gates)))
    require_placement(_production_layouts__production_placement_normalise_logical(data).circuit == circuit, 'INPUT', 'normalization mismatch')
    return data


def inputs(circuit, topology):
    data = logical_data(circuit)
    require_placement(type(topology) is _production_layouts__production_placement_TopologyView, 'TOPOLOGY', 'validated topology view required')
    require_placement(data.n_logical_qubits <= topology.n_qubits, 'WIDTH', 'insufficient physical domain')
    return _production_layouts__production_placement_logical_interactions(circuit, policy=_production_layouts__production_placement_INCLUDED_LOGICAL_INTERACTION_LABELS)


def placement(values, circuit, topology):
    values = tuple(values)
    require_placement(len(values) == circuit.n_logical_qubits, 'DOMAIN', 'incomplete logical domain')
    require_placement(all((type(q) is int and 0 <= q < topology.n_qubits for q in values)), 'RANGE', 'physical IDs must be in the architecture')
    return _production_layouts__production_placement_Placement(tuple(((_production_layouts__production_placement_LogicalQubitId(i), _production_layouts__production_placement_PhysicalQubitId(q)) for i, q in enumerate(values))))


def binding(circuit, topology):
    inputs(circuit, topology)
    return {'circuit_hash': circuit.content_hash(), 'architecture_hash': topology.architecture.content_hash()}


def project_initial_layout(layout, register, circuit, topology):
    require_placement(layout is not None, 'LAYOUT', 'missing initial layout')
    try:
        values = tuple((layout[register[i]] for i in range(circuit.n_logical_qubits)))
    except (KeyError, TypeError, IndexError) as exc:
        raise _production_layouts__production_placement_AuthorityRefusal('R3-LAYOUT', 'missing original logical bit') from exc
    placement(values, circuit, topology)
    return values


@dataclass(frozen=True)
class ProducerResult:
    """Local immutable JSON transport, with CSER evidence identity (no registry entry).

    The bytes contain copied primitive values only. Decoding always returns a
    fresh object. Scientific Layout equality remains Placement.to_cser equality.
    """
    encoded: bytes

    def __post_init__(self):
        require_placement(type(self.encoded) is bytes, 'EVIDENCE', 'immutable bytes required')
        d = json.loads(self.encoded)
        require_placement(set(d) == {'type', 'schema_version', 'method', 'binding', 'values', 'disposition', 'reason', 'provenance', 'auxiliary'}, 'EVIDENCE', 'unexpected producer fields')
        require_placement(d['type'] == 'R3ProducerResult' and type(d['schema_version']) is int and (d['schema_version'] == 1) and (d['method'] in METHODS), 'EVIDENCE', 'unsupported producer schema')
        require_placement(d['disposition'] in ('AVAILABLE', 'REFUSED', 'NOT_APPLICABLE', 'INCOMPLETE_AUXILIARY'), 'EVIDENCE', 'invalid disposition')
        require_placement((d['values'] is not None) == (d['disposition'] == 'AVAILABLE'), 'EVIDENCE', 'unavailable result cannot contain a canonical placement')
        _production_layouts__production_placement_projection_bytes(d)
        require_placement(self.encoded == json.dumps(d, sort_keys=True, separators=(',', ':')).encode(), 'EVIDENCE', 'noncanonical transport bytes')

    @property
    def data(self):
        return json.loads(self.encoded)

    @property
    def checksum(self):
        return sha256(_production_layouts__production_placement_projection_bytes(self.data)).hexdigest()

    def reload(self, circuit, topology, *, checksum):
        require_placement(self.checksum == checksum, 'CHECKSUM', 'producer checksum mismatch')
        d = self.data
        require_placement(d['binding'] == binding(circuit, topology), 'BINDING', 'wrong producing inputs')
        return None if d['values'] is None else placement(d['values'], circuit, topology)


def result(method, circuit, topology, values, *, provenance, disposition='AVAILABLE', reason=None, auxiliary=None):
    if values is not None:
        p = placement(values, circuit, topology)
        values = [q.value for _, q in p.pairs]
    d = {'type': 'R3ProducerResult', 'schema_version': 1, 'method': method, 'binding': binding(circuit, topology), 'values': values, 'disposition': disposition, 'reason': reason, 'provenance': provenance, 'auxiliary': auxiliary}
    return ProducerResult(json.dumps(d, sort_keys=True, separators=(',', ':')).encode())


def standard(circuit, topology, *, declared, measured, observe):
    """Explicit declaration/measurement gate; observe accounts the one pass dispatch.

    Caller supplies independently frozen implementation/package evidence; no
    measurement is promoted into authority. Validation snapshots are explicitly
    labeled; production requires a separately accepted committed-source binding.
    """
    inputs(circuit, topology)
    _production_layouts__production_placement_require_projection_match(declared, measured)
    require_placement(declared.get('configuration') == standard_configuration(), 'CONFIG', 'wrong D06 config')
    require_placement(declared.get('packages') == {'python': '3.11.9', 'qiskit': '2.5.2', 'rustworkx': '0.18.1', 'ortools': '9.15.6755', 'numpy': '2.4.6', 'scipy': '1.17.1'}, 'ENVIRONMENT', 'wrong pinned packages')
    require_placement(bool(declared.get('source_hashes')) and bool(declared.get('base_commit')), 'AUTHORITY', 'source declaration required')
    if declared.get('scope') == 'PRODUCTION':
        require_placement(declared.get('committed_source') is True and bool(declared.get('decision_ref')), 'AUTHORITY', 'separately approved committed producer required')
    else:
        require_placement(declared.get('scope') == 'VALIDATION', 'AUTHORITY', 'explicit scope required')
    if len(topology.connected_components()) != 1:
        return result('STANDARD', circuit, topology, None, provenance=measured, disposition='REFUSED', reason='REFUSED_DISCONNECTED_STANDARD_BACKEND')
    from mrdc.compile import _ingress_router_import_qiskit as _import_qiskit, _ingress_router_build_qiskit_circuit as _build_qiskit_circuit
    from mrdc.topology import to_coupling_map
    from qiskit.transpiler.passes import SabreLayout, SabreSwap
    q = _import_qiskit()
    register, qc = _build_qiskit_circuit(q, logical_data(circuit))
    original = qc.copy()
    before = _production_layouts__production_placement_canonical_bytes(circuit.to_cser())
    coupling = to_coupling_map(topology)
    for physical in range(coupling.size(), topology.n_qubits):
        coupling.add_physical_qubit(physical)
    require_placement(coupling.size() == topology.n_qubits, 'COUPLING', 'physical domain truncated')
    require_placement(tuple(coupling.get_edges()) == topology.coupling_edges(), 'COUPLING', 'edge order drift')
    child = SabreSwap(coupling_map=deepcopy(coupling), heuristic='decay', seed=0, fake_run=True, trials=5)
    parent = SabreLayout(coupling_map=deepcopy(coupling), routing_pass=child, seed=0, max_iterations=3)
    manager = q['PassManager']([parent])
    observe('sabre', {'configuration': standard_configuration(), 'fake_routes_max': 6})
    manager.run(qc)
    require_placement(qc == original and _production_layouts__production_placement_canonical_bytes(circuit.to_cser()) == before, 'INPUT_MUTATION', 'SABRE input changed')
    layout = manager.property_set.get('layout')
    values = project_initial_layout(layout, register, circuit, topology)
    return result('STANDARD', circuit, topology, values, provenance=measured)


from itertools import combinations
from mrdc.canonical import (
    CInt as _synthetic_CInt,
    CStr as _synthetic_CStr,
    CSeq as _synthetic_CSeq,
    _canonical_canonical_bytes as _synthetic_canonical_bytes,
)
from mrdc.production_contracts import projection_bytes as _synthetic_projection_bytes
_synthetic_require = require_placement
from mrdc.compile import (
    LogicalCircuitData as _synthetic_LogicalCircuitData,
    LogicalOpData as _synthetic_LogicalOpData,
    normalise_logical as _synthetic_normalise_logical,
)
GENERATOR = 'M9S-CONTROLLED-SYNTHETIC-V1'
DECISION = 'R3-P2A-B01'
_synthetic_ROLES = ('support', 'hub', 'partition', 'multiplicity', 'tie')


@dataclass(frozen=True)
class DevelopmentSyntheticSpec:
    master_seed: int
    width: int
    axis: str
    level: str
    replicate: int

    def __post_init__(self):
        _synthetic_require(type(self.master_seed) is int and self.master_seed >= 0 and (type(self.replicate) is int) and (self.replicate >= 0), 'SYN_SEED', 'strict nonnegative seed and zero-based replicate required')
        _synthetic_require(type(self.axis) is str and type(self.level) is str and (type(self.width) is int) and (self.width in (6, 8, 12)) and (self.axis in ('A', 'B', 'C')) and (self.level in ('LOW', 'MID', 'HIGH')), 'SYN_DOMAIN', 'closed width/axis/level required')

    def preimage(self):
        return _synthetic_CSeq((_synthetic_CStr('M9S-CASE-SEED-PREIMAGE@1'), _synthetic_CStr('M9S-V1'), _synthetic_CInt(self.master_seed), _synthetic_CInt(self.width), _synthetic_CStr(self.axis), _synthetic_CStr(self.level), _synthetic_CInt(self.replicate)))

    @property
    def seed_hex(self):
        return sha256(_synthetic_canonical_bytes(self.preimage())).hexdigest()


def pair_item(i, j):
    _synthetic_require(type(i) is int and type(j) is int and (i >= 0) and (j >= 0) and (i != j), 'SYN_PAIR', 'distinct nonnegative logical IDs required')
    return _synthetic_CSeq((_synthetic_CInt(min(i, j)), _synthetic_CInt(max(i, j))))


def item_sequence(*items):
    _synthetic_require(all((type(v) in (str, int) for v in items)), 'SYN_ITEM', 'strict ASCII/int items required')
    return _synthetic_CSeq(tuple((_synthetic_CInt(v) if type(v) is int else _synthetic_CStr(v) for v in items)))


def rank_preimage(seed_hex, role, item):
    _synthetic_require(type(seed_hex) is str and len(seed_hex) == 64 and all((c in '0123456789abcdef' for c in seed_hex)), 'SYN_SEED_HEX', 'canonical seed hex required')
    _synthetic_require(role in _synthetic_ROLES and role != 'tie', 'SYN_ROLE', 'unknown or reserved rank consumer')
    _synthetic_require(type(item) in (_synthetic_CInt, _synthetic_CSeq), 'SYN_ITEM', 'B01 integer or ordered sequence item required')
    return _synthetic_CSeq((_synthetic_CStr('M9S-RANK-PREIMAGE@1'), _synthetic_CStr(seed_hex), _synthetic_CStr(role), item))


@dataclass(frozen=True)
class GeneratedFixture:
    """Immutable method evidence; no production membership/ResultRecord API."""
    encoded: bytes

    def __post_init__(self):
        _synthetic_require(type(self.encoded) is bytes, 'SYN_EVIDENCE', 'immutable bytes required')
        data = json.loads(self.encoded)
        _synthetic_require(json.dumps(data, sort_keys=True, separators=(',', ':')).encode() == self.encoded, 'SYN_EVIDENCE', 'noncanonical JSON transport')
        _synthetic_require(data.get('type') == 'R3DevelopmentSyntheticFixture' and data.get('schema_version') == 1 and (data.get('population_role') == 'DEVELOPMENT_FIXTURE') and (data.get('production_denominator_eligible') is False), 'SYN_EVIDENCE', 'development-only envelope required')
        _synthetic_projection_bytes(data)

    @property
    def data(self):
        return json.loads(self.encoded)

    @property
    def checksum(self):
        return sha256(_synthetic_projection_bytes(self.data)).hexdigest()

    def reload(self, checksum):
        _synthetic_require(checksum == self.checksum, 'SYN_CHECKSUM', 'altered evidence')
        d = self.data
        spec = DevelopmentSyntheticSpec(**d['spec'])
        expected = generate_development(spec, provenance=d['provenance'])
        _synthetic_require(expected.encoded == self.encoded, 'SYN_RECONSTRUCTION', 'generator evidence disagreement')
        return _synthetic_normalise_logical(_synthetic_LogicalCircuitData(spec.width, tuple((_synthetic_LogicalOpData('cz', tuple(e)) for e in d['gate_sequence'])))).circuit


def generate_development(spec, *, provenance):
    _synthetic_require(type(spec) is DevelopmentSyntheticSpec, 'SYN_SCOPE', 'development spec only; no production admission')
    n, axis, level = (spec.width, spec.axis, spec.level)
    ranks = {}

    def rank(role, item):
        encoded = _synthetic_canonical_bytes(rank_preimage(spec.seed_hex, role, item))
        digest = sha256(encoded).digest()
        ranks[encoded.hex()] = (role, _synthetic_canonical_bytes(item).hex(), digest.hex())
        return digest
    pairs = tuple(combinations(range(n), 2))
    distance = lambda e: min(e[1] - e[0], n - e[1] + e[0])
    cycle = tuple((e for e in pairs if distance(e) == 1))
    structure = {}
    if axis == 'A':
        if level != 'MID':
            k = n if level == 'LOW' else 2 * n
            sign = 1 if level == 'LOW' else -1
            support = sorted(pairs, key=lambda e: (sign * distance(e), rank('support', pair_item(*e)), e))[:k]
        else:
            buckets = [sorted((e for e in pairs if distance(e) == d), key=lambda e: (rank('support', item_sequence('A', 'MID', 'extra', d, *e)), e)) for d in range(2, n // 2 + 1)]
            extras = []
            for sweep in range(n):
                for bucket in buckets:
                    if sweep < len(bucket):
                        extras.append(bucket[sweep])
                    if len(extras) == n // 2:
                        break
                if len(extras) == n // 2:
                    break
            support = list(cycle) + extras
            structure['shortcuts'] = extras
        structure['logical_cyclic_coordinate_only'] = True
    elif axis == 'B':
        if level == 'LOW':
            support = cycle
        else:
            h = min(range(n), key=lambda v: (rank('hub', _synthetic_CInt(v) if level == 'HIGH' else item_sequence('B', 'MID', 'hub', v)), v))
            structure['hub'] = h
            if level == 'HIGH':
                support = [(min(h, v), max(h, v)) for v in range(n) if v != h]
            else:
                vertices = [v for v in range(n) if v != h]
                phase = min(range(n - 1), key=lambda a: (rank('support', item_sequence('B', 'MID', 'phase', a)), a))
                u = vertices[phase:] + vertices[:phase]
                support = [(h, u[k]) for k in range(0, n - 1, 2)]
                support += [(u[2 * j], u[2 * j + 1]) for j in range(n // 2 - 1)]
                support += [(u[n - 3], u[n - 2])]
                support = [tuple(sorted(e)) for e in support]
                structure.update(phase=phase, rotated_nonhub_vertices=u, spoke_count=n // 2)
                reached = {0}
                for _ in range(n):
                    reached |= {v for e in support if any((q in reached for q in e)) for v in e}
                _synthetic_require(len(set(support)) == n and len(reached) == n and (sum((h in e for e in support)) == n // 2), 'SYN_B_MID', 'authored simple connected spoke/fill construction violated')
    else:
        w = {'LOW': 1, 'MID': 2, 'HIGH': n // 2}[level]
        vertices = sorted(range(n), key=lambda v: (rank('partition', item_sequence('C', level, 'vertex', v)), v))
        size, modules, hubs, support = (n // w, [], [], [])
        for j in range(w):
            module = vertices[j * size:(j + 1) * size]
            h = min(module, key=lambda v: (rank('hub', item_sequence('C', level, 'module', j, 'vertex', v)), v))
            modules.append(module)
            hubs.append(h)
            support.extend((tuple(sorted((h, v))) for v in module if v != h))
        structure.update(modules=modules, hubs=hubs, module_count=w, module_size=size, maximum_matching_width=w, matching_proof='disjoint_nontrivial_stars')
    support = tuple(sorted(support))
    _synthetic_require(len(set(support)) == len(support) and 0 < len(support) <= 2 * n, 'SYN_SUPPORT', 'simple nonempty support required')
    q, r = divmod(2 * n, len(support))
    ranked = sorted(support, key=lambda e: (rank('multiplicity', pair_item(*e)), e))
    extras = set(ranked[:r])
    multiplicities = tuple(((i, j, q + int((i, j) in extras)) for i, j in support))
    sequence = tuple(((i, j) for t in range(q + int(r > 0)) for i, j, m in multiplicities if m > t))
    _synthetic_require(len(sequence) == 2 * n, 'SYN_MULTIPLICITY', 'incorrect occurrence count')
    logical = _synthetic_normalise_logical(_synthetic_LogicalCircuitData(n, tuple((_synthetic_LogicalOpData('cz', e) for e in sequence))))
    circuit = logical.circuit
    heights = [0] * n
    for i, j in sequence:
        heights[i] = heights[j] = max(heights[i], heights[j]) + 1
    degrees = [sum((v in e for e in support)) for v in range(n)]
    data = {'type': 'R3DevelopmentSyntheticFixture', 'schema_version': 1, 'generator': GENERATOR, 'decision': DECISION, 'population_role': 'DEVELOPMENT_FIXTURE', 'production_denominator_eligible': False, 'spec': vars(spec), 'case_preimage_cser_hex': _synthetic_canonical_bytes(spec.preimage()).hex(), 'case_seed_hex': spec.seed_hex, 'rank_evidence': [{'preimage_cser_hex': b, 'role': v[0], 'item_cser_hex': v[1], 'digest_hex': v[2]} for b, v in sorted(ranks.items())], 'support': support, 'multiplicities': multiplicities, 'gate_sequence': sequence, 'structure': structure, 'descriptors': {'support_size': len(support), 'degrees': degrees, 'g1': 0, 'g2': 2 * n, 'logical_depth': max(heights)}, 'circuit_cser_hex': _synthetic_canonical_bytes(circuit.to_cser()).hex(), 'circuit_hash': circuit.content_hash(), 'provenance': provenance}
    return GeneratedFixture(json.dumps(data, sort_keys=True, separators=(',', ':')).encode())
