from __future__ import annotations
from dataclasses import dataclass
from mrdc.errors import _sve as _bounds_support_sve
from mrdc.model_instance import (
    PhysicalQubitId as _bounds_support_PhysicalQubitId,
    ResonatorId as _bounds_support_ResonatorId,
)
from mrdc.replay import ReplayContext as _bounds_support_ReplayContext


@dataclass(frozen=True)
class InteractionSupport:
    """Immutable distinct ascending undirected edges and their exact ascending endpoint union."""
    edges: tuple
    vertices: tuple

    def is_empty(self) -> bool:
        """True iff both the interaction edge set and its endpoint union are empty."""
        return not self.edges


@dataclass(frozen=True)
class ResolverDomains:
    """Immutable nonempty resolver domains in support order, with ascending stable resonator ids."""
    edge_domains: tuple
    vertex_domains: tuple

    def domain_of_edge(self, edge):
        """Return one support edge's domain by exact ordered lookup; a foreign edge is refused."""
        for candidate, domain in self.edge_domains:
            if candidate == edge:
                return domain
        raise _bounds_support_sve('ResolverDomains', 'M8C-BIND-EDGE', f"{edge!r} is not an edge of the interaction support; resolver domains are defined for the support's own edges only")

    def domain_of_vertex(self, qubit):
        """Return one support vertex's domain by exact ordered lookup; a foreign vertex is refused."""
        for candidate, domain in self.vertex_domains:
            if candidate == qubit:
                return domain
        raise _bounds_support_sve('ResolverDomains', 'M8C-BIND-VERTEX', f'{qubit!r} is not a vertex of the interaction support; an anchor touched only by single-qubit gates is not a member of V_int')


def _bounds_support_require_context(context):
    """Refuse anything that is not the frozen M4 ``ReplayContext``."""
    if not isinstance(context, _bounds_support_ReplayContext):
        raise _bounds_support_sve('InteractionSupport', 'M8C-BIND-TYPE', f'context must be the M4 ReplayContext value, not {type(context).__name__}; M8c never rebuilds the binding, the topology view or the precedence view')
    return context


def _bounds_support_require_canonical_support(edges, vertices):
    """Check inherited canonical support invariants; a breach is an implementation defect."""
    previous = None
    for edge in edges:
        if not (isinstance(edge, tuple) and len(edge) == 2):
            raise _bounds_support_sve('InteractionSupport', 'M8C-INTERNAL-EDGE-SHAPE', f'an interaction edge must be an ordered pair, got {edge!r}')
        first, second = edge
        if not (isinstance(first, _bounds_support_PhysicalQubitId) and isinstance(second, _bounds_support_PhysicalQubitId)):
            raise _bounds_support_sve('InteractionSupport', 'M8C-INTERNAL-EDGE-SHAPE', f'an interaction edge must hold two PhysicalQubitId values, got {edge!r}')
        if not first.value < second.value:
            raise _bounds_support_sve('InteractionSupport', 'M8C-INTERNAL-EDGE-ORDER', f'interaction edge {edge!r} is not canonically ordered; the frozen MediatedCZ constructor stores its two distinct anchors as (low, high), so an unordered pair cannot arise from a well-formed instance')
        key = (first.value, second.value)
        if previous is not None and (not previous < key):
            raise _bounds_support_sve('InteractionSupport', 'M8C-INTERNAL-EDGE-SEQUENCE', f'interaction edges are not strictly ascending at {edge!r}; E_int is a SET of distinct mediated pairs, so a repeat or an out-of-order entry cannot arise from the frozen view')
        previous = key
    endpoints = sorted({qubit.value for edge in edges for qubit in edge})
    if [qubit.value for qubit in vertices] != endpoints:
        raise _bounds_support_sve('InteractionSupport', 'M8C-INTERNAL-VERTEX-SET', f"V_int must be exactly the ascending union of E_int's endpoints; got {[q.value for q in vertices]} against {endpoints}. No isolated vertex is manufactured and no endpoint is dropped")


def interaction_support(context) -> InteractionSupport:
    """Read distinct routed-mediated support from the precedence view; empty instances stay empty."""
    _bounds_support_require_context(context)
    view = context.precedence_view
    edges = view.e_int()
    vertices = view.v_int()
    _bounds_support_require_canonical_support(edges, vertices)
    return InteractionSupport(edges=edges, vertices=vertices)


def resolver_domains(context, support) -> ResolverDomains:
    """Derive edge compatibility intersections and incident-edge unions per vertex.

    Use compat, not adjacency: adjacency loses resolver identity. A compatible
    resonator with no supported partner is excluded from the vertex domain.
    """
    _bounds_support_require_context(context)
    if not isinstance(support, InteractionSupport):
        raise _bounds_support_sve('ResolverDomains', 'M8C-BIND-TYPE', f'support must be the InteractionSupport value this module derives, not {type(support).__name__}')
    _bounds_support_require_canonical_support(support.edges, support.vertices)
    topology = context.topology_view
    edge_domains = []
    per_vertex = {qubit.value: set() for qubit in support.vertices}
    for edge in support.edges:
        first, second = edge
        shared = {resonator.value for resonator in topology.compat(first)} & {resonator.value for resonator in topology.compat(second)}
        if not shared:
            raise _bounds_support_sve('ResolverDomains', 'M8C-INTERNAL-EMPTY-RESOLVER', f'support edge ({first.value}, {second.value}) has an empty resolver domain, which M1-D006 makes unreachable: a Stage2Instance cannot contain a mediated gate whose anchors share no resonator, so this is upstream drift or an M8c defect and never a scientific outcome')
        edge_domains.append((edge, tuple((_bounds_support_ResonatorId(value) for value in sorted(shared)))))
        for qubit in edge:
            per_vertex[qubit.value] |= shared
    vertex_domains = tuple(((qubit, tuple((_bounds_support_ResonatorId(value) for value in sorted(per_vertex[qubit.value])))) for qubit in support.vertices))
    return ResolverDomains(edge_domains=tuple(edge_domains), vertex_domains=vertex_domains)


from mrdc.errors import _sve as _bounds_vocabulary_sve
AUX_EXACT = 'exact'
AUX_BOUNDED = 'bounded'
AUX_UNAVAILABLE = 'unavailable'
AUX_NOT_APPLICABLE = 'not_applicable'
AUX_STATES = (AUX_EXACT, AUX_BOUNDED, AUX_UNAVAILABLE, AUX_NOT_APPLICABLE)


def require_aux_state(value, *, type_name='AuxiliaryState'):
    """Require a closed auxiliary state; numeric values and schedule statuses are not states."""
    if not isinstance(value, str):
        raise _bounds_vocabulary_sve(type_name, 'M8C-BIND-TYPE', f'an auxiliary-result state must be one of the four frozen M8c state strings, not {type(value).__name__}; a numeric value is never a state')
    if value not in AUX_STATES:
        raise _bounds_vocabulary_sve(type_name, 'M8C-BIND-AUX-STATE', f"{value!r} is not an M8c auxiliary-result state; the closed domain is {AUX_STATES}. M8a's optimisation statuses are not members: they describe a schedule, and an auxiliary bound is not a schedule")
    return value
