from __future__ import annotations
from dataclasses import dataclass
from fractions import Fraction
from mrdc.errors import StructuralValidationError
from mrdc.model_instance import (
    MediatedCZ,
    PhysicalQubitId,
    ResonatorId,
    RoutedGateId,
)
from mrdc.solver_policy import (
    FAMILY_CENTRAL_OBJECTIVE,
    FAMILY_MOVE_ENDPOINT,
    FAMILY_PURE_DEPTH,
    LABEL_DEPTH_ALL,
    LABEL_MOVE_COUNT,
    LABEL_WEIGHTED_ALL,
)
from mrdc.replay import ReplayContext, Restrictions
_TYPE_NAME = "mrdc.agreement.formulation"


def _sve(rule_id, detail, *, type_name=_TYPE_NAME):
    return StructuralValidationError(
        type_name=type_name, rule_id=rule_id, detail=detail
    )


FAMILY_DOMAIN = "DOMAIN"
FAMILY_F1 = "F1"
FAMILY_F2 = "F2"
FAMILY_F3 = "F3"
FAMILY_F4 = "F4"
FAMILY_F5 = "F5"
FAMILY_DERIVED = "DERIVED"
FAMILY_LEVEL = "LEVEL"
FAMILY_STAGE = "STAGE"
CONSTRAINT_FAMILIES = (
    FAMILY_DOMAIN,
    FAMILY_F1,
    FAMILY_F2,
    FAMILY_F3,
    FAMILY_F4,
    FAMILY_F5,
    FAMILY_DERIVED,
    FAMILY_LEVEL,
    FAMILY_STAGE,
)


@dataclass(frozen=True)
class LinearRow:
    """One linear constraint ``lower <= sum_i coef_i * x_i <= upper``.

    ``terms`` is a tuple of ``(variable_index, integer_coefficient)`` pairs,
    strictly ascending in ``variable_index`` and free of zero coefficients,
    so two structurally identical rows are literally equal. ``lower`` and
    ``upper`` are integers or ``None`` for an open side; an equality row
    carries ``lower == upper``.

    Deeply immutable and float-free by construction.
    """

    family: str
    label: str
    terms: tuple
    lower: int | None
    upper: int | None

    def __post_init__(self) -> None:
        if self.family not in CONSTRAINT_FAMILIES:
            raise _sve(
                "M8D-FORMULATION-FAMILY",
                f"row family must be one of {CONSTRAINT_FAMILIES}, not "
                f"{self.family!r}",
                type_name="LinearRow",
            )
        previous = -1
        for entry in self.terms:
            if not (isinstance(entry, tuple) and len(entry) == 2):
                raise _sve(
                    "M8D-FORMULATION-ROW",
                    "each term is an (index, coefficient) pair",
                    type_name="LinearRow",
                )
            index, coefficient = entry
            if isinstance(index, bool) or not isinstance(index, int):
                raise _sve(
                    "M8D-FORMULATION-ROW",
                    "a term index is a strict int",
                    type_name="LinearRow",
                )
            if isinstance(coefficient, bool) or not isinstance(coefficient, int):
                raise _sve(
                    "M8D-FORMULATION-ROW",
                    "a term coefficient is a strict int; no float ever "
                    "enters this formulation",
                    type_name="LinearRow",
                )
            if coefficient == 0:
                raise _sve(
                    "M8D-FORMULATION-ROW",
                    "a zero coefficient is dropped rather than stored, so "
                    "structurally identical rows compare equal",
                    type_name="LinearRow",
                )
            if index <= previous:
                raise _sve(
                    "M8D-FORMULATION-ROW",
                    "terms are strictly ascending in variable index",
                    type_name="LinearRow",
                )
            previous = index
        for bound, what in ((self.lower, "lower"), (self.upper, "upper")):
            if bound is None:
                continue
            if isinstance(bound, bool) or not isinstance(bound, int):
                raise _sve(
                    "M8D-FORMULATION-ROW",
                    f"{what} bound is a strict int or None",
                    type_name="LinearRow",
                )
        if self.lower is None and self.upper is None:
            raise _sve(
                "M8D-FORMULATION-ROW",
                "a row with no bound on either side constrains nothing",
                type_name="LinearRow",
            )
        if (
            self.lower is not None
            and self.upper is not None
            and self.lower > self.upper
        ):
            raise _sve(
                "M8D-FORMULATION-ROW",
                f"empty row bounds {self.lower} > {self.upper}",
                type_name="LinearRow",
            )


@dataclass(frozen=True)
class LinearProgram:
    """A pure-binary integer program: named variables plus linear rows.

    ``variables`` is the canonical name tuple; a variable's index is its
    position. Every variable is binary, so the program carries no separate
    bounds vector: ``0 <= x <= 1`` and integrality hold for all of them.

    The program carries **no objective**: the objective is a separate
    integer coefficient vector, because a lexicographic hierarchy solves
    the same feasible set under two different objectives and must not be
    able to disagree with itself about which set that is.
    """

    variables: tuple
    rows: tuple
    horizon: int

    def __post_init__(self) -> None:
        if len(set(self.variables)) != len(self.variables):
            raise _sve(
                "M8D-FORMULATION-INDEX",
                "variable names are unique",
                type_name="LinearProgram",
            )

    @property
    def n_variables(self) -> int:
        return len(self.variables)

    def rows_of(self, family) -> tuple:
        """Every row of one constraint family, in construction order."""
        return tuple(row for row in self.rows if row.family == family)


@dataclass(frozen=True)
class ObjectiveStage:
    """One stage of a possibly-lexicographic objective.

    ``coefficients`` is the integer coefficient vector over the program's
    variables, ``scale`` the positive integer scaled-objective denominator
    (``M1-D010``), and ``label`` the frozen M8a component label. The
    component's mathematical value is ``sum(coefficients * x) / scale``.
    """

    label: str
    scale: int
    coefficients: tuple

    def __post_init__(self) -> None:
        if isinstance(self.scale, bool) or not isinstance(self.scale, int):
            raise _sve(
                "M8D-FORMULATION-OBJECTIVE",
                "scale is a strict int",
                type_name="ObjectiveStage",
            )
        if self.scale < 1:
            raise _sve(
                "M8D-FORMULATION-OBJECTIVE",
                "scale is a positive integer denominator (M1-D010)",
                type_name="ObjectiveStage",
            )
        for coefficient in self.coefficients:
            if isinstance(coefficient, bool) or not isinstance(coefficient, int):
                raise _sve(
                    "M8D-FORMULATION-OBJECTIVE",
                    "every objective coefficient is a strict int; no float "
                    "enters the objective",
                    type_name="ObjectiveStage",
                )


_SLOT_LOCAL = -1


class VariableIndex:
    """The canonical ``name <-> index`` map for one (instance, horizon).

    Construction order **is** the index order and is fully determined by
    the instance and the horizon: groups in the fixed order below, and
    inside each group ascending in the identifier tuple. Nothing here reads
    a ``set``, a ``dict`` iteration order, ``hash()``, ``id()``, the clock
    or the environment, so the same instance and horizon always give the
    same program, byte for byte.
    """

    __slots__ = (
        "_names",
        "_index",
        "horizon",
        "n_qubits",
        "n_resonators",
        "gates",
        "mediated",
        "single",
        "anchors",
        "resolvers",
        "compat",
        "cell",
        "pairs",
        "slots",
    )

    def __init__(self, context, horizon):
        if not isinstance(context, ReplayContext):
            raise _sve(
                "M8D-BIND-TYPE",
                "context must be the frozen M4 ReplayContext, not "
                f"{type(context).__name__}",
                type_name="VariableIndex",
            )
        if isinstance(horizon, bool) or not isinstance(horizon, int):
            raise _sve(
                "M8D-BIND-TYPE",
                f"horizon must be a strict int, not {type(horizon).__name__}",
                type_name="VariableIndex",
            )
        if horizon < 1:
            raise _sve(
                "M8D-BIND-HORIZON",
                "the explicit finite horizon T is a positive integer "
                "(thesis:637)",
                type_name="VariableIndex",
            )

        topology = context.topology_view
        precedence = context.precedence_view
        dag = context.instance.dag

        self.horizon = horizon
        self.n_qubits = topology.n_qubits
        self.n_resonators = topology.n_resonators

        # `compat(q)` and `cell(r)`, read from the frozen M2 view and never
        # re-derived from the incidence tuple here.
        self.compat = tuple(
            tuple(resonator.value for resonator in topology.compat(PhysicalQubitId(q)))
            for q in range(self.n_qubits)
        )
        self.cell = tuple(
            tuple(qubit.value for qubit in topology.cell(ResonatorId(r)))
            for r in range(self.n_resonators)
        )

        # The compatible incidence pairs `B`, ascending in (q, r).
        self.pairs = tuple(
            (q, r) for q in range(self.n_qubits) for r in self.compat[q]
        )

        # The boundary-state domain of each anchor: local first, then
        # `compat(q)` ascending. The order is the slot order.
        self.slots = tuple(
            (_SLOT_LOCAL,) + self.compat[q] for q in range(self.n_qubits)
        )

        # Gates, in dense routed-id order (`M3-D010`'s frozen emission
        # order), split into mediated and single-qubit.
        self.gates = tuple(range(len(dag.gates)))
        mediated = []
        single = []
        anchors = {}
        for gate in dag.gates:
            gate_id = gate.gate_id.value
            if isinstance(gate.kind, MediatedCZ):
                mediated.append(gate_id)
                first, second = gate.kind.anchors
                anchors[gate_id] = (first.value, second.value)
            else:
                single.append(gate_id)
                anchors[gate_id] = (gate.kind.anchor.value,)
        self.mediated = tuple(mediated)
        self.single = tuple(single)
        self.anchors = tuple(anchors[g] for g in self.gates)

        # `R_g`, delegated to the frozen M3 view.
        resolvers = {}
        for gate_id in self.mediated:
            resolvers[gate_id] = tuple(
                resonator.value
                for resonator in precedence.resolver_set(RoutedGateId(gate_id))
            )
        self.resolvers = resolvers

        names = []

        def emit(name):
            names.append(name)

        for g in self.gates:
            for layer in range(horizon):
                emit(f"x[g{g},l{layer}]")
        for g in self.mediated:
            for r in self.resolvers[g]:
                for layer in range(horizon):
                    emit(f"z[g{g},r{r},l{layer}]")
        for q, r in self.pairs:
            for layer in range(horizon):
                emit(f"L[q{q},r{r},l{layer}]")
        for q, r in self.pairs:
            for layer in range(horizon):
                emit(f"U[q{q},r{r},l{layer}]")
        for q in range(self.n_qubits):
            for boundary in range(horizon + 1):
                for slot in self.slots[q]:
                    tag = "local" if slot == _SLOT_LOCAL else f"r{slot}"
                    emit(f"sigma[q{q},b{boundary},{tag}]")
        for q in range(self.n_qubits):
            for layer in range(horizon):
                emit(f"same[q{q},l{layer}]")
        for r in range(self.n_resonators):
            for layer in range(horizon):
                emit(f"o[r{r},l{layer}]")
        for layer in range(horizon):
            emit(f"u[l{layer}]")
        for layer in range(horizon):
            emit(f"ut[l{layer}]")
        for g in self.mediated:
            for q in self.anchors[g]:
                for layer in range(horizon):
                    emit(f"aloc[g{g},q{q},l{layer}]")

        self._names = tuple(names)
        self._index = {name: position for position, name in enumerate(self._names)}

    # -- name lookups -------------------------------------------------------

    @property
    def names(self) -> tuple:
        return self._names

    def __len__(self) -> int:
        return len(self._names)

    def _lookup(self, name):
        position = self._index.get(name)
        if position is None:
            raise _sve(
                "M8D-INTERNAL-UNKNOWN-VARIABLE",
                f"variable {name!r} is not in the canonical index; the "
                "formulation asked for a variable it never declared, which "
                "is an M8d internal defect rather than a scientific result",
                type_name="VariableIndex",
            )
        return position

    def x(self, gate, layer):
        return self._lookup(f"x[g{gate},l{layer}]")

    def z(self, gate, resonator, layer):
        return self._lookup(f"z[g{gate},r{resonator},l{layer}]")

    def load(self, qubit, resonator, layer):
        return self._lookup(f"L[q{qubit},r{resonator},l{layer}]")

    def unload(self, qubit, resonator, layer):
        return self._lookup(f"U[q{qubit},r{resonator},l{layer}]")

    def sigma(self, qubit, boundary, slot):
        tag = "local" if slot == _SLOT_LOCAL else f"r{slot}"
        return self._lookup(f"sigma[q{qubit},b{boundary},{tag}]")

    def sigma_local(self, qubit, boundary):
        return self.sigma(qubit, boundary, _SLOT_LOCAL)

    def same(self, qubit, layer):
        return self._lookup(f"same[q{qubit},l{layer}]")

    def occupancy(self, resonator, layer):
        return self._lookup(f"o[r{resonator},l{layer}]")

    def layer_use(self, layer):
        return self._lookup(f"u[l{layer}]")

    def mediated_layer_use(self, layer):
        return self._lookup(f"ut[l{layer}]")

    def aloc(self, gate, qubit, layer):
        return self._lookup(f"aloc[g{gate},q{qubit},l{layer}]")

    # -- derived structure --------------------------------------------------

    def g1_gates_on(self, qubit) -> tuple:
        """``G_1(q)``: single-qubit gates incident to anchor ``q``."""
        return tuple(g for g in self.single if qubit in self.anchors[g])

    def g2_gates_on(self, qubit) -> tuple:
        """``G_2(q)``: mediated gates incident to anchor ``q``."""
        return tuple(g for g in self.mediated if qubit in self.anchors[g])


def build_index(context, *, horizon) -> VariableIndex:
    """The canonical variable index for one instance at one horizon."""
    return VariableIndex(context, horizon)


def _row(family, label, terms, *, lower=None, upper=None):
    merged = {}
    for index, coefficient in terms:
        merged[index] = merged.get(index, 0) + coefficient
    ordered = tuple(
        (index, merged[index]) for index in sorted(merged) if merged[index] != 0
    )
    return LinearRow(
        family=family, label=label, terms=ordered, lower=lower, upper=upper
    )


def _and_rows(family, label, target, left, right):
    """``target <=> (left AND right)``, as its three defining inequalities.

    A **full biconditional**, never a one-sided implication and never a
    sum identity: ``thesis.tex:1346`` requires exactly this for every
    reified indicator, and the three rows below are the complete
    linearisation of ``target = left * right`` over binaries.
    """
    return (
        _row(family, f"{label}/ub-left", ((target, 1), (left, -1)), upper=0),
        _row(family, f"{label}/ub-right", ((target, 1), (right, -1)), upper=0),
        _row(
            family,
            f"{label}/lb",
            ((target, 1), (left, -1), (right, -1)),
            lower=-1,
        ),
    )


def _or_rows(family, label, target, sources):
    """``target <=> OR(sources)``, as its defining inequalities.

    Two-sided by construction: each source forces the target up, and the
    sum bounds it from above, so the indicator is ``1`` **if and only if**
    at least one source is.
    """
    rows = [
        _row(family, f"{label}/lb-{position}", ((target, 1), (source, -1)), lower=0)
        for position, source in enumerate(sources)
    ]
    rows.append(
        _row(
            family,
            f"{label}/ub",
            ((target, 1),) + tuple((source, -1) for source in sources),
            upper=0,
        )
    )
    return tuple(rows)


def _domain_rows(index):
    """``sum_slot sigma[q, b, slot] = 1``.

    The one-hot reification of ``s_{q,b} in {q} u compat(q)``
    (``thesis:634``): each anchor is in exactly one location at every layer
    boundary. This is the domain declaration of the state variable, not an
    additional semantic assumption.
    """
    rows = []
    for q in range(index.n_qubits):
        for b in range(index.horizon + 1):
            rows.append(
                _row(
                    FAMILY_DOMAIN,
                    f"onehot[q{q},b{b}]",
                    tuple((index.sigma(q, b, slot), 1) for slot in index.slots[q]),
                    lower=1,
                    upper=1,
                )
            )
    return tuple(rows)


def _f1_rows(index, precedence):
    """F1 (thesis:665-674): exactly once, strict precedence and one resolver.
    
    Encode direct DAG edges by prefix sums: a successor started by l implies its
    predecessor finished before l. Transitivity supplies reachability order without
    big-M. Per layer, sum_Rg z equals x, selecting a resolver iff the gate executes.
    """
    rows = []
    for g in index.gates:
        rows.append(
            _row(
                FAMILY_F1,
                f"once[g{g}]",
                tuple((index.x(g, layer), 1) for layer in range(index.horizon)),
                lower=1,
                upper=1,
            )
        )
    for g in index.gates:
        for successor in precedence.direct_successors(RoutedGateId(g)):
            h = successor.value
            for layer in range(index.horizon):
                terms = [(index.x(h, earlier), 1) for earlier in range(layer + 1)]
                terms += [(index.x(g, earlier), -1) for earlier in range(layer)]
                rows.append(
                    _row(
                        FAMILY_F1,
                        f"prec[g{g}<g{h},l{layer}]",
                        tuple(terms),
                        upper=0,
                    )
                )
    for g in index.mediated:
        for layer in range(index.horizon):
            terms = [
                (index.z(g, r, layer), 1) for r in index.resolvers[g]
            ] + [(index.x(g, layer), -1)]
            rows.append(
                _row(
                    FAMILY_F1,
                    f"resolver-coupling[g{g},l{layer}]",
                    tuple(terms),
                    lower=0,
                    upper=0,
                )
            )
    return tuple(rows)


def _f2_rows(index):
    """**F2** -- initial/final location and resonator capacity.

    ``thesis:676-681``: ``s_{q,0} = s_{q,T} = q`` for every anchor, and
    ``sum_q 1[s_{q,b} = r] <= 1`` for every resonator and every layer
    boundary -- the capacity-one condition of the retained MOVE primitive.
    """
    rows = []
    for q in range(index.n_qubits):
        for b in (0, index.horizon):
            rows.append(
                _row(
                    FAMILY_F2,
                    f"endpoint[q{q},b{b}]",
                    ((index.sigma_local(q, b), 1),),
                    lower=1,
                    upper=1,
                )
            )
    for r in range(index.n_resonators):
        for b in range(index.horizon + 1):
            occupants = tuple(
                (index.sigma(q, b, r), 1) for q in index.cell[r]
            )
            if not occupants:
                continue
            rows.append(
                _row(
                    FAMILY_F2,
                    f"capacity[r{r},b{b}]",
                    occupants,
                    upper=1,
                )
            )
    return tuple(rows)


def _f3_rows(index):
    """F3 (thesis:683-698): two-way LOAD/UNLOAD channels and complete transitions.
    
    L iff local->r; U iff r->same anchor. Two-way same-state reification and
    sum_r(L+U)+same=1 forbid every other transition, including resonator hand-off
    and a residency returning to a different anchor.
    """
    rows = []
    for q, r in index.pairs:
        for layer in range(index.horizon):
            rows.extend(
                _and_rows(
                    FAMILY_F3,
                    f"load-channel[q{q},r{r},l{layer}]",
                    index.load(q, r, layer),
                    index.sigma_local(q, layer),
                    index.sigma(q, layer + 1, r),
                )
            )
            rows.extend(
                _and_rows(
                    FAMILY_F3,
                    f"unload-channel[q{q},r{r},l{layer}]",
                    index.unload(q, r, layer),
                    index.sigma(q, layer, r),
                    index.sigma_local(q, layer + 1),
                )
            )
    for q in range(index.n_qubits):
        for layer in range(index.horizon):
            # `same[q, l] <=> s_{q,l+1} == s_{q,l}` over the one-hot slots.
            # Lower: agreement on any slot forces `same` up. Upper: a slot
            # on which the two boundaries disagree forces `same` down.
            for slot in index.slots[q]:
                before = index.sigma(q, layer, slot)
                after = index.sigma(q, layer + 1, slot)
                rows.append(
                    _row(
                        FAMILY_F3,
                        f"same/lb[q{q},l{layer},s{slot}]",
                        ((index.same(q, layer), 1), (before, -1), (after, -1)),
                        lower=-1,
                    )
                )
                rows.append(
                    _row(
                        FAMILY_F3,
                        f"same/ub-fwd[q{q},l{layer},s{slot}]",
                        ((index.same(q, layer), 1), (before, 1), (after, -1)),
                        upper=1,
                    )
                )
                rows.append(
                    _row(
                        FAMILY_F3,
                        f"same/ub-bwd[q{q},l{layer},s{slot}]",
                        ((index.same(q, layer), 1), (before, -1), (after, 1)),
                        upper=1,
                    )
                )
            terms = [
                (index.load(q, r, layer), 1) for r in index.compat[q]
            ] + [
                (index.unload(q, r, layer), 1) for r in index.compat[q]
            ] + [(index.same(q, layer), 1)]
            rows.append(
                _row(
                    FAMILY_F3,
                    f"transition-completeness[q{q},l{layer}]",
                    tuple(terms),
                    lower=1,
                    upper=1,
                )
            )
    return tuple(rows)


def _f4_rows(index):
    """F4 (thesis:700-710): one-qubit gates are local; mediated gates have one resident.
    
    Given selected resolver r, exactly one operand is resident there and each is
    either local or in r. Conditional exactly-one inequalities avoid big-M;
    resolver compatibility follows structurally from r in both operands' compat.
    """
    rows = []
    for g in index.single:
        (q,) = index.anchors[g]
        for layer in range(index.horizon):
            rows.append(
                _row(
                    FAMILY_F4,
                    f"1q-local[g{g},l{layer}]",
                    ((index.x(g, layer), 1), (index.sigma_local(q, layer), -1)),
                    upper=0,
                )
            )
    for g in index.mediated:
        first, second = index.anchors[g]
        for r in index.resolvers[g]:
            for layer in range(index.horizon):
                z = index.z(g, r, layer)
                resident_first = index.sigma(first, layer, r)
                resident_second = index.sigma(second, layer, r)
                local_first = index.sigma_local(first, layer)
                local_second = index.sigma_local(second, layer)
                for name, pair in (
                    ("one-resident", (resident_first, resident_second)),
                    ("first-placed", (resident_first, local_first)),
                    ("second-placed", (resident_second, local_second)),
                ):
                    left, right = pair
                    rows.append(
                        _row(
                            FAMILY_F4,
                            f"mediated/{name}/lb[g{g},r{r},l{layer}]",
                            ((left, 1), (right, 1), (z, -1)),
                            lower=0,
                        )
                    )
                    rows.append(
                        _row(
                            FAMILY_F4,
                            f"mediated/{name}/ub[g{g},r{r},l{layer}]",
                            ((left, 1), (right, 1), (z, 1)),
                            upper=2,
                        )
                    )
    return tuple(rows)


def _f5_rows(index):
    """F5 (thesis:712-738): anchor/resonator resources and inclusive occupancy.
    
    a_loc iff gate executes with a local operand, not merely a sum identity.
    Loads/unloads consume both resources; mediated gates consume resolver and local
    anchor, not the empty resident source anchor. Occupancy iff resident at either
    boundary is two-sided, including load/unload layers.
    """
    rows = []
    for g in index.mediated:
        for q in index.anchors[g]:
            for layer in range(index.horizon):
                rows.extend(
                    _and_rows(
                        FAMILY_F5,
                        f"aloc[g{g},q{q},l{layer}]",
                        index.aloc(g, q, layer),
                        index.x(g, layer),
                        index.sigma_local(q, layer),
                    )
                )
    for r in range(index.n_resonators):
        for layer in range(index.horizon):
            terms = [
                (index.load(q, r, layer), 1) for q in index.cell[r]
            ] + [
                (index.unload(q, r, layer), 1) for q in index.cell[r]
            ] + [
                (index.z(g, r, layer), 1)
                for g in index.mediated
                if r in index.resolvers[g]
            ]
            if not terms:
                continue
            rows.append(
                _row(
                    FAMILY_F5,
                    f"resonator-resource[r{r},l{layer}]",
                    tuple(terms),
                    upper=1,
                )
            )
    for q in range(index.n_qubits):
        for layer in range(index.horizon):
            terms = [
                (index.load(q, r, layer), 1) for r in index.compat[q]
            ] + [
                (index.unload(q, r, layer), 1) for r in index.compat[q]
            ] + [
                (index.x(g, layer), 1) for g in index.g1_gates_on(q)
            ] + [
                (index.aloc(g, q, layer), 1) for g in index.g2_gates_on(q)
            ]
            if not terms:
                continue
            rows.append(
                _row(
                    FAMILY_F5,
                    f"anchor-resource[q{q},l{layer}]",
                    tuple(terms),
                    upper=1,
                )
            )
    for r in range(index.n_resonators):
        for layer in range(index.horizon):
            sources = tuple(
                index.sigma(q, layer, r) for q in index.cell[r]
            ) + tuple(index.sigma(q, layer + 1, r) for q in index.cell[r])
            if not sources:
                rows.append(
                    _row(
                        FAMILY_F5,
                        f"occupancy/empty[r{r},l{layer}]",
                        ((index.occupancy(r, layer), 1),),
                        lower=0,
                        upper=0,
                    )
                )
                continue
            rows.extend(
                _or_rows(
                    FAMILY_F5,
                    f"occupancy[r{r},l{layer}]",
                    index.occupancy(r, layer),
                    sources,
                )
            )
    return tuple(rows)


def _derived_rows(index):
    """The derived headline indicators (``thesis:638-642``).

    ``u_l = 1[sum_{g in G} x + sum_{q,r} (L + U) > 0]`` and
    ``ut_l = 1[sum_{g in G_2} x + sum_{q,r} (L + U) > 0]``, both fully
    channelled in both directions so that the reported ``D_all`` and
    ``D_med`` equal the semantic schedule quantities even when they are
    not the sole minimised objective (``thesis.tex:1346``).

    ``m`` and the two depths are linear *expressions*, not variables, and
    are emitted by ``move_count_vector`` / ``depth_all_vector`` /
    ``depth_med_vector`` below.
    """
    rows = []
    for layer in range(index.horizon):
        moves = tuple(
            index.load(q, r, layer) for q, r in index.pairs
        ) + tuple(index.unload(q, r, layer) for q, r in index.pairs)
        rows.extend(
            _or_rows(
                FAMILY_DERIVED,
                f"u[l{layer}]",
                index.layer_use(layer),
                tuple(index.x(g, layer) for g in index.gates) + moves,
            )
        )
        rows.extend(
            _or_rows(
                FAMILY_DERIVED,
                f"ut[l{layer}]",
                index.mediated_layer_use(layer),
                tuple(index.x(g, layer) for g in index.mediated) + moves,
            )
        )
    return tuple(rows)


def _level_rows(index, restrictions):
    """``F_ser`` / ``F_sep`` / ``F_res(rho)`` (``thesis:776-782``).

    - ``F_ser``: ``sum_{r in R} o[r, l] <= 1`` in every layer;
    - ``F_sep``: ``o[r, l] + o[r', l] <= 1`` for every layer and every pair
      of **distinct resonators whose cells intersect**;
    - ``F_res(rho)``: each mediated gate uses resolver ``rho(g)``, posted
      as ``z[g, r, l] = 0`` for every ``r != rho(g)``.

    The restriction object is M4's frozen ``Restrictions``, so a level is
    declared once and the same declaration drives both the MILP and the
    replay that re-verifies it.
    """
    rows = []
    if restrictions.serialised:
        for layer in range(index.horizon):
            rows.append(
                _row(
                    FAMILY_LEVEL,
                    f"F_ser[l{layer}]",
                    tuple(
                        (index.occupancy(r, layer), 1)
                        for r in range(index.n_resonators)
                    ),
                    upper=1,
                )
            )
    if restrictions.separated:
        for first in range(index.n_resonators):
            for second in range(first + 1, index.n_resonators):
                if not set(index.cell[first]) & set(index.cell[second]):
                    continue
                for layer in range(index.horizon):
                    rows.append(
                        _row(
                            FAMILY_LEVEL,
                            f"F_sep[r{first},r{second},l{layer}]",
                            (
                                (index.occupancy(first, layer), 1),
                                (index.occupancy(second, layer), 1),
                            ),
                            upper=1,
                        )
                    )
    if restrictions.resolver_prescription is not None:
        prescribed = {
            gate.value: resonator.value
            for gate, resonator in restrictions.resolver_prescription
        }
        for g in index.mediated:
            choice = prescribed.get(g)
            if choice is None:
                raise _sve(
                    "M8D-BIND-PRESCRIPTION",
                    f"the resolver prescription is not total over G_2: "
                    f"mediated gate {g} carries no rho(g). F_res(rho) is "
                    "defined only for a total admissible prescription "
                    "(thesis:781)",
                )
            if choice not in index.resolvers[g]:
                raise _sve(
                    "M8D-BIND-PRESCRIPTION",
                    f"rho(g{g}) = r{choice} is outside R_g = "
                    f"{index.resolvers[g]}",
                )
            for r in index.resolvers[g]:
                if r == choice:
                    continue
                for layer in range(index.horizon):
                    rows.append(
                        _row(
                            FAMILY_LEVEL,
                            f"F_res[g{g},r{r},l{layer}]",
                            ((index.z(g, r, layer), 1),),
                            lower=0,
                            upper=0,
                        )
                    )
    return tuple(rows)


def build_program(context, *, horizon, restrictions) -> LinearProgram:
    """The complete Chapter-3 feasible set as one integer linear program.

    ``restrictions`` is M4's frozen ``Restrictions`` record and selects the
    active feasible set: ``Restrictions(False, False, None)`` is
    ``F_core``, ``Restrictions(True, False, None)`` is ``F_ser`` (level
    A2), and ``Restrictions(True, False, rho)`` is
    ``F_ser cap F_res(rho)`` (level A1).

    Pure: it runs no solve, reads no file, touches no registry and mutates
    neither argument.
    """
    if not isinstance(context, ReplayContext):
        raise _sve(
            "M8D-BIND-TYPE",
            "context must be the frozen M4 ReplayContext, not "
            f"{type(context).__name__}",
        )
    if not isinstance(restrictions, Restrictions):
        raise _sve(
            "M8D-BIND-TYPE",
            "restrictions must be the frozen M4 Restrictions value, not "
            f"{type(restrictions).__name__}; the active feasible set is "
            "declared once and drives both the program and the replay that "
            "re-verifies it",
        )
    index = build_index(context, horizon=horizon)
    precedence = context.precedence_view
    rows = (
        _domain_rows(index)
        + _f1_rows(index, precedence)
        + _f2_rows(index)
        + _f3_rows(index)
        + _f4_rows(index)
        + _f5_rows(index)
        + _derived_rows(index)
        + _level_rows(index, restrictions)
    )
    return LinearProgram(variables=index.names, rows=rows, horizon=horizon)


def with_equality_row(program, *, label, coefficients, value) -> LinearProgram:
    """Return ``program`` plus one stage-fixing equality row.

    This is how a lexicographic hierarchy is solved exactly: stage 1
    certifies ``m*``, and stage 2 solves the **same** feasible set with
    ``m = m*`` added. The original program is never mutated.
    """
    terms = tuple(
        (position, coefficient)
        for position, coefficient in enumerate(coefficients)
        if coefficient != 0
    )
    row = _row(FAMILY_STAGE, label, terms, lower=value, upper=value)
    return LinearProgram(
        variables=program.variables,
        rows=program.rows + (row,),
        horizon=program.horizon,
    )


def _zero_vector(index):
    return [0] * len(index)


def move_count_vector(index) -> tuple:
    """``m = sum_{q, r in compat(q)} sum_l (L + U)`` (``thesis:639``)."""
    vector = _zero_vector(index)
    for q, r in index.pairs:
        for layer in range(index.horizon):
            vector[index.load(q, r, layer)] = 1
            vector[index.unload(q, r, layer)] = 1
    return tuple(vector)


def depth_all_vector(index) -> tuple:
    """``D_all = sum_l u_l`` (``thesis:640``)."""
    vector = _zero_vector(index)
    for layer in range(index.horizon):
        vector[index.layer_use(layer)] = 1
    return tuple(vector)


def _weighted(left, right, left_weight, right_weight):
    return tuple(
        left_weight * a + right_weight * b for a, b in zip(left, right)
    )


def objective_stages(index, *, family, lam_hat) -> tuple:
    """Return exact components in the frozen hierarchy's order, never blended.
    
    Only central_objective reads lambda=a/b, producing b*m+a*D_all at scale b.
    Lexicographic stages are separately certified and fixed by integer equality.
    """
    if not isinstance(lam_hat, Fraction):
        raise _sve(
            "M8D-BIND-TYPE",
            "lam_hat must be an exact fractions.Fraction, not "
            f"{type(lam_hat).__name__}; the frozen rational is never "
            "routed through binary floating point",
        )
    move = move_count_vector(index)
    depth = depth_all_vector(index)
    if family == FAMILY_MOVE_ENDPOINT:
        return (
            ObjectiveStage(label=LABEL_MOVE_COUNT, scale=1, coefficients=move),
            ObjectiveStage(label=LABEL_DEPTH_ALL, scale=1, coefficients=depth),
        )
    if family == FAMILY_PURE_DEPTH:
        return (
            ObjectiveStage(label=LABEL_DEPTH_ALL, scale=1, coefficients=depth),
            ObjectiveStage(label=LABEL_MOVE_COUNT, scale=1, coefficients=move),
        )
    if family == FAMILY_CENTRAL_OBJECTIVE:
        numerator = lam_hat.numerator
        denominator = lam_hat.denominator
        return (
            ObjectiveStage(
                label=LABEL_WEIGHTED_ALL,
                scale=denominator,
                coefficients=_weighted(move, depth, denominator, numerator),
            ),
        )
    raise _sve(
        "M8D-INTERNAL-OBJECTIVE-FAMILY-UNHANDLED",
        f"no MILP linearisation is registered for objective family "
        f"{family!r}; M8d encodes exactly the three frozen M8a families "
        "(M8-D008), and an unhandled family is an M8d internal defect "
        "rather than a scientific result",
    )
