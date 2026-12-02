from dataclasses import dataclass, fields, is_dataclass
from fractions import Fraction
from types import MappingProxyType
import mrdc.model_instance as _optimisation__execution_codec_I
import mrdc.model_instance as _optimisation__execution_codec_S
import mrdc.model_instance as _optimisation__execution_codec_R
import mrdc.canonical as _optimisation__execution_codec_C
from mrdc.canonical import _canonical_canonical_bytes as _optimisation__execution_codec_canonical_bytes
from mrdc.cp import ExactModel as _optimisation__execution_codec_ExactModel
from mrdc.replay import (
    ReplayContext as _optimisation__execution_codec_ReplayContext,
    Restrictions as _optimisation__execution_codec_Restrictions,
)
from mrdc.execution_evidence import require as _optimisation__execution_codec_require


def snapshot(value):
    if value is None or type(value) in (str, int, bool):
        return value
    if isinstance(value, Fraction):
        return {'fraction': f'{value.numerator}/{value.denominator}'}
    if isinstance(value, tuple):
        return [snapshot(v) for v in value]
    if is_dataclass(value):
        return {'type': type(value).__name__, 'fields': {f.name: snapshot(getattr(value, f.name)) for f in fields(value)}}
    raise TypeError(f'no execution snapshot for {type(value).__name__}')


def restore(value):
    if type(value) is list:
        return tuple((restore(v) for v in value))
    if type(value) is not dict:
        return value
    if set(value) == {'fraction'}:
        result = Fraction(value['fraction'])
        _optimisation__execution_codec_require(snapshot(result) == value, 'fraction spelling drift')
        return result
    _optimisation__execution_codec_require(set(value) == {'type', 'fields'}, 'constructor snapshot shape')
    name = value['type']
    allowed = ('PhysicalQubitId', 'LogicalQubitId', 'ResonatorId', 'RoutedGateId', 'Architecture', 'Placement', 'Stage2Gate', 'Stage2DAG', 'MediatedCZ', 'SingleQubit', 'ParamRational', 'ParamPiRational', 'Original', 'SwapDerived', 'Schedule', 'Layer', 'GateOp', 'Load', 'Unload', 'SolverReport', 'SolverObjectiveComponent', 'ReplayReport', 'Restrictions', 'CInt', 'CBool', 'CNull', 'CStr', 'CFrac', 'CId', 'CHashRef', 'CSeq', 'CUnordered', 'CMap', 'CUnion', 'CObj')
    _optimisation__execution_codec_require(name in allowed, f'unadmitted immutable constructor {name}')
    cls = getattr(_optimisation__execution_codec_I, name, None) or getattr(_optimisation__execution_codec_S, name, None) or getattr(_optimisation__execution_codec_R, name, None) or getattr(_optimisation__execution_codec_C, name, None)
    if name == 'Restrictions':
        cls = _optimisation__execution_codec_Restrictions
    _optimisation__execution_codec_require(cls is not None, 'unknown constructor')
    data = {k: restore(v) for k, v in value['fields'].items()}
    if name == 'MediatedCZ':
        result = cls(*data['anchors'])
    else:
        result = cls(**data)
    _optimisation__execution_codec_require(snapshot(result) == value, 'immutable constructor changed snapshot')
    return result


def context_snapshot(context):
    return {'architecture': snapshot(context.architecture), 'placement': snapshot(context.instance.mu0), 'dag': snapshot(context.instance.dag), 'architecture_hash': context.architecture.content_hash(), 'dag_hash': context.instance.dag.content_hash(), 'instance_cser': _optimisation__execution_codec_canonical_bytes(context.instance.to_cser()).hex()}


def restore_context(data):
    architecture = restore(data['architecture'])
    instance = _optimisation__execution_codec_I.Stage2Instance(architecture, restore(data['placement']), restore(data['dag']))
    result = _optimisation__execution_codec_ReplayContext(architecture, instance)
    _optimisation__execution_codec_require(context_snapshot(result) == data, 'context identity or canonical bytes changed')
    return result


@dataclass(frozen=True)
class VariableIndex:
    index: int


def model_snapshot(model):
    result = {}
    for field in fields(model):
        name = field.name
        value = getattr(model, name)
        if name == 'handle':
            continue
        if isinstance(value, MappingProxyType):
            result[name] = [[list(key), var.index] for key, var in sorted(value.items())]
        elif name in ('_layer_used', '_mediated_layer_used'):
            result[name] = [var.index for var in value]
        else:
            result[name] = snapshot(value)
    return result


def restore_model(data):
    values = {}
    for name, value in data.items():
        if name in ('_layer_used', '_mediated_layer_used'):
            values[name] = tuple((VariableIndex(i) for i in value))
        elif name.startswith('_'):
            values[name] = MappingProxyType({tuple(key): VariableIndex(i) for key, i in value})
        else:
            values[name] = restore(value)
    result = _optimisation__execution_codec_ExactModel(handle=None, **values)
    _optimisation__execution_codec_require(model_snapshot(result) == data, 'model mapping round-trip')
    indices = [v.index for name in values if name.startswith('_') for v in (values[name].values() if isinstance(values[name], MappingProxyType) else values[name])]
    _optimisation__execution_codec_require(sorted(indices) == list(range(result.generated_counts().total)), 'incomplete variable map')
    return result


from dataclasses import asdict
from functools import wraps
import inspect
import time
from threading import Timer
import uuid
from mrdc.canonical import _canonical_canonical_bytes as _optimisation__execution_canonical_bytes
from mrdc.cp import reconstruct as _optimisation__execution_reconstruct
from mrdc.replay import Restrictions as _optimisation__execution_Restrictions
from mrdc.replay import replay as _optimisation__execution_replay
from mrdc.execution_evidence import (
    CONTRACT_ID as _optimisation__execution_CONTRACT_ID,
    CONTRACT_SHA256 as _optimisation__execution_CONTRACT_SHA256,
    ExecutionArtifact,
    ReceiptStore as _optimisation__execution_ReceiptStore,
    require as _optimisation__execution_require,
    execution_provenance as _optimisation__execution_execution_provenance,
)
_optimisation__execution_context_snapshot = context_snapshot
_optimisation__execution_model_snapshot = model_snapshot
_optimisation__execution_restore_model = restore_model
_optimisation__execution_snapshot = snapshot
NS_PER_MS = 1000000


class BudgetExhausted(RuntimeError):
    pass


@dataclass(frozen=True)
class ExecutionConfig:
    total_budget_ms: 'int'
    finalization_grace_ms: 'int'
    supervisor_deadline_ms: 'int'

    def __post_init__(self):
        for value in asdict(self).values():
            _optimisation__execution_require(type(value) is int and value > 0, 'finite positive execution limits required')


class JobBudget:
    """Single-use, non-resettable clock. Sampling never replenishes time."""

    def __init__(self, config, *, clock=time.monotonic_ns):
        _optimisation__execution_require(isinstance(config, ExecutionConfig), 'execution config required')
        self.config = config
        self.clock = clock
        self.started_ns = None
        self.closed_ns = None
        self.reason = None
        self.last_ns = None

    def now(self):
        value = self.clock()
        _optimisation__execution_require(type(value) is int and (self.last_ns is None or value >= self.last_ns), 'monotonic clock drift')
        self.last_ns = value
        return value

    def start(self):
        _optimisation__execution_require(self.started_ns is None, 'objective budget cannot restart')
        self.started_ns = self.now()

    @property
    def deadline_ns(self):
        _optimisation__execution_require(self.started_ns is not None, 'objective budget has not started')
        return self.started_ns + self.config.total_budget_ms * NS_PER_MS

    def close(self, reason, *, at=None):
        if self.closed_ns is None:
            self.closed_ns = self.now() if at is None else at
            self.reason = reason

    def allowance(self, nominal_ms):
        _optimisation__execution_require(type(nominal_ms) is int and nominal_ms > 0, 'R1 needs a finite nominal invocation limit')
        if self.closed_ns is not None:
            raise BudgetExhausted('EXACT_EXECUTION_CLOSED')
        sampled = self.now()
        remaining = self.deadline_ns - sampled
        grant = min(nominal_ms, remaining // NS_PER_MS)
        if grant <= 0:
            reason = 'BUDGET_EXHAUSTED' if remaining <= 0 else 'NO_REPRESENTABLE_ALLOWANCE'
            self.close(reason, at=sampled)
            raise BudgetExhausted(reason)
        return (sampled, grant)

    def accounting(self):
        end = self.closed_ns if self.closed_ns is not None else self.now()
        elapsed = end - self.started_ns
        return {'objective_elapsed_ns': elapsed, 'budget_consumed_ns': min(elapsed, self.config.total_budget_ms * NS_PER_MS), 'deadline_overrun_ns': max(0, elapsed - self.config.total_budget_ms * NS_PER_MS), 'finalization_elapsed_ns': self.now() - end, 'resource_compliant': elapsed <= self.config.total_budget_ms * NS_PER_MS}


@dataclass(frozen=True)
class ObjectiveExecutionResult:
    """An R1 envelope. native_result is absent for an unreturned hierarchy."""
    evidence: 'ExecutionArtifact'
    native_result: 'object | None'


def objective_job(function):
    """Bind explicit execution= at existing job entry points; no global timer."""
    signature = inspect.signature(function)

    @wraps(function)
    def wrapped(*args, **kwargs):
        execution = kwargs.get('execution')
        if execution is None or execution.active:
            return function(*args, **kwargs)
        bound = signature.bind(*args, **kwargs)
        bound.apply_defaults()
        return execution.run(function.__name__.removesuffix('_budgeted'), bound.arguments, lambda: function(*args, **kwargs))
    return wrapped


def execution_call(function, execution, *args, **kwargs):
    """Keep the exact legacy call shape when not opted into R1."""
    if execution is None:
        return function(*args, **kwargs)
    if function.__name__ in ('build_model', 'build_serial_seed', 'build_restricted_seed'):
        execution.budget.allowance(execution.request.settings.time_limit_ms)
        return function(*args, **kwargs)
    if function.__name__ == 'solve':
        return execution.invoke(function, *args, **kwargs)
    if function.__name__ == 'compose_stages':
        return compose_budgeted_stages(*args, execution=execution, **kwargs)
    if function.__name__ in ('solve_strengthened', 'solve_level'):
        import importlib
        function = getattr(importlib.import_module(function.__module__), function.__name__ + '_budgeted')
    return function(*args, execution=execution, **kwargs)


OBJECTIVE_ROLES = ('solve_lexicographic', 'solve_strengthened', 'solve_level')


class ObjectiveExecution:

    def __init__(self, scientific_job_id, attempt_path, config, *, provenance, clock=time.monotonic_ns, attempt_id=None, secondary_parameters=None):
        _optimisation__execution_require(type(scientific_job_id) is str and len(scientific_job_id) == 64 and all((c in '0123456789abcdef' for c in scientific_job_id)), 'scientific identity required')
        self.scientific_job_id = scientific_job_id
        self.attempt_id = str(uuid.uuid4()) if attempt_id is None else str(uuid.UUID(attempt_id))
        self.budget = JobBudget(config, clock=clock)
        self.store = _optimisation__execution_ReceiptStore(attempt_path, create=True)
        self.provenance = {'producer': _optimisation__execution_execution_provenance(), 'caller': provenance}
        self.secondary_parameters = {} if secondary_parameters is None else secondary_parameters
        self.active = False
        self.outcomes = []
        self.components = []
        self.starts = []
        self.returns = []
        self.admissions = []
        self.rung_cap = None
        self.closed = False
        self.last_publication_elapsed_ns = None

    def publish(self, kind, payload, **kwargs):
        body = dict(payload, attempt_id=self.attempt_id, scientific_job_id=self.scientific_job_id, publication_intent_utc_ns=time.time_ns(), previous_publication_complete_elapsed_ns=self.last_publication_elapsed_ns)
        result = self.store.append(kind, body, **kwargs)
        if self.budget.started_ns is not None:
            self.last_publication_elapsed_ns = self.budget.now() - self.budget.started_ns
        return result

    def run(self, role, arguments, operation):
        _optimisation__execution_require(not self.closed and (not self.active), 'attempts are single-use; retry needs a new attempt')
        _optimisation__execution_require(role in OBJECTIVE_ROLES, 'only an admitted objective child may own a budget')
        self.role = role
        self.context = arguments['context']
        primary = arguments.get('primary')
        self.request = arguments.get('request') or primary.outcome.request
        _optimisation__execution_require(self.request.settings.time_limit_ms is not None, 'R1 nominal limit cannot be None')
        self.cap = arguments.get('cap')
        self.level = arguments.get('level', 'A3')
        from mrdc.restriction_spec import spec_for
        self.restrictions = spec_for(self.level, prescription=arguments.get('prescription')).restrictions
        from mrdc.solver import is_certified_exact_tuple
        primary_certified = primary is not None and is_certified_exact_tuple(primary.outcome)
        self.primary_equalities = () if not primary_certified else tuple(((v.label, v.scale, v.incumbent_value.payload.value) for v in primary.outcome.report.objective if v.incumbent_value.tag == 'val'))
        self.constant_shift = arguments.get('constant_shift', 0)
        self.policy_snapshot = {name: _optimisation__execution_snapshot(arguments[name]) for name in ('policy', 'move_floor') if name in arguments}
        self.publish('ObjectiveExecutionSpec', {'contract_id': _optimisation__execution_CONTRACT_ID, 'contract_sha256': _optimisation__execution_CONTRACT_SHA256, 'role': role, 'request': _optimisation__execution_snapshot(self.request), 'context': _optimisation__execution_context_snapshot(self.context), 'level': self.level, 'restrictions': _optimisation__execution_snapshot(self.restrictions), 'cap': self.cap, 'primary_equalities': self.primary_equalities, 'primary_certified': primary_certified, 'primary_report_cser': None if primary is None else _optimisation__execution_canonical_bytes(primary.outcome.report.to_cser()).hex(), 'primary_report': None if primary is None else _optimisation__execution_snapshot(primary.outcome.report), 'primary_stage_statuses': None if primary is None else primary.outcome.stage_statuses, 'primary_witness': None if primary is None or primary.outcome.witness is None else _optimisation__execution_snapshot(primary.outcome.witness), 'primary_replay_cser': None if primary is None or primary.outcome.replay is None else _optimisation__execution_canonical_bytes(primary.outcome.replay.to_cser()).hex(), 'policy': self.policy_snapshot, 'config': asdict(self.budget.config), 'provenance': self.provenance, 'secondary_parameters': self.secondary_parameters, 'constant_shift': self.constant_shift})
        self.budget.start()
        self.active = True
        result = None
        reason = 'COMPLETE_NATIVE_RESULT'
        try:
            result = operation()
            self.budget.close('NATIVE_WORKFLOW_RETURNED')
        except BudgetExhausted as exc:
            reason = 'NEXT_STAGE_NOT_STARTED_BUDGET' if self.returns else 'NOT_STARTED_BUDGET'
            self.budget.close(str(exc))
        except BaseException as exc:
            self.budget.close('INTERRUPTED' if isinstance(exc, KeyboardInterrupt) else 'FAILED')
            self.finalize(None, self.budget.reason, error=f'{type(exc).__name__}: {exc}')
            raise
        finally:
            self.active = False
        return self.finalize(result, reason)

    def finalize(self, result, reason, *, error=None):
        from mrdc.solver import single_solve_timeout
        self.closed = True
        durable = self.store.verify()
        self.store.records = list(durable)
        starts = [r for r in durable if r.kind == 'InvocationStart']
        returns = [r for r in durable if r.kind == 'StageReturnReceipt']
        admissions = [r for r in durable if r.kind == 'StageAdmissionReceipt']
        prefix = []
        for receipt in admissions:
            if receipt.payload['native_status'] != 'proven_optimal':
                break
            prefix.append(receipt.content_hash())
        certified = full_certificate(result)
        if certified:
            reason = 'COMPLETE_CERTIFIED_RESULT'
        accounting = self.budget.accounting()
        if accounting['finalization_elapsed_ns'] > self.budget.config.finalization_grace_ms * NS_PER_MS:
            accounting['resource_compliant'] = False
            reason = 'FINALIZATION_GRACE_EXCEEDED'
        native = result
        while native is not None and hasattr(native, 'outcome'):
            native = native.outcome
        selected = None if native is None else getattr(native, 'witness', getattr(native, 'schedule', None))
        selected_replay = None if native is None else getattr(native, 'replay', None)
        native_report = None if native is None else getattr(native, 'report', None)
        if certified:
            _optimisation__execution_require(bool(admissions) and len(starts) == len(returns) == len(admissions), 'full objective lacks durable admitted stages')
            _optimisation__execution_require(selected is not None and any((a.payload['witness'] == _optimisation__execution_snapshot(selected) for a in admissions)), 'full objective witness is not owned by this attempt')
        artifact = self.publish('ObjectiveExecutionResult', {'phase': reason, 'termination_reason': self.budget.reason, 'error': error, 'certified_full_objective': certified, 'scientific_admission': 'COMPLETE_CERTIFIED_RESULT' if certified else 'PARTIAL_CERTIFIED_PREFIX' if prefix else 'NO_CERTIFIED_PREFIX', 'certified_prefix': prefix, 'starts': [v.content_hash() for v in starts], 'returns': [v.content_hash() for v in returns], 'admissions': [v.content_hash() for v in admissions], 'native_statuses': [v.payload['native_status'] for v in admissions], 'raw_return_statuses': [v.payload['native_status'] for v in returns], 'native_timeouts': [single_solve_timeout(self.request.settings, v.payload['native_status']) for v in admissions], 'selected_witness': None if selected is None else _optimisation__execution_snapshot(selected), 'selected_replay_cser': None if selected_replay is None else _optimisation__execution_canonical_bytes(selected_replay.to_cser()).hex(), 'native_report_cser': None if native_report is None else _optimisation__execution_canonical_bytes(native_report.to_cser()).hex(), 'native_report': None if native_report is None else _optimisation__execution_snapshot(native_report), 'native_result_summary': None if native is None else {name: _optimisation__execution_snapshot(getattr(native, name)) for name in ('available', 'vector', 'reason', 'value', 'certified_lb', 'equalities_posted', 'provenance', 'scale', 'exact', 'stopped_at', 'lower_bound', 'upper_bound') if hasattr(native, name)}, 'timing': accounting, 'supervisor_elapsed_ns': None, 'prefix_continuation': 'NOT_SUPPORTED_IN_R1'})
        self.publish('ExecutionObservation', {'event': 'RESULT_PUBLICATION_COMPLETE', 'result': artifact.content_hash(), 'observed_finalization_elapsed_ns': self.budget.now() - self.budget.closed_ns})
        return ObjectiveExecutionResult(artifact, result)

    def _terminal(self, status, solution_available):
        if self.request.objective_family == 'central_objective':
            return True
        return len(self.starts) == 2 or status != 'proven_optimal'

    def native_call(self, solver, model, request, component):
        """Raw checkpoint precedes frozen N3/N4 and witness reconstruction."""
        _optimisation__execution_require(request.settings == self.request.settings, 'nominal settings drift')
        _optimisation__execution_require(len(self.returns) == len(self.admissions), 'unadmitted preceding return')
        if self.starts:
            _optimisation__execution_require(len(self.starts) == len(self.returns), 'overlapping/uncertain invocation')
        at, upper = self.budget.allowance(request.settings.time_limit_ms)
        prior = [(v.payload['component'], v.payload['scale'], v.payload['integer_value'], v.content_hash()) for v in self.admissions if v.payload['native_status'] == 'proven_optimal']
        data = {'role': self.role, 'stage': len(self.starts) + 1, 'component': component.label, 'scale': component.scale, 'nominal_settings': asdict(request.settings), 'request': _optimisation__execution_snapshot(request), 'grant_upper_ms': upper, 'grant_elapsed_ns': at - self.budget.started_ns, 'model_map': _optimisation__execution_model_snapshot(model), 'preceding_equalities': prior, 'primary_equalities': self.primary_equalities, 'level': self.level, 'restrictions': _optimisation__execution_snapshot(self.restrictions), 'cap': self.cap, 'rung_cap': self.rung_cap}
        start = self.publish('InvocationStart', data, artifacts={'model.pbtxt': str(model.handle.proto).encode('utf8')})
        self.starts.append(start)
        try:
            sampled, effective = self.budget.allowance(min(upper, request.settings.time_limit_ms))
        except BudgetExhausted:
            self.publish('ExecutionObservation', {'event': 'NO_DISPATCH', 'start': start.content_hash(), 'reason': self.budget.reason})
            raise
        solver.parameters.max_time_in_seconds = effective / 1000
        _optimisation__execution_require((solver.parameters.num_workers, solver.parameters.random_seed) == (request.settings.workers, request.settings.seed), 'actual invariant solver settings drift')
        dispatch = self.budget.now()
        if dispatch >= self.budget.deadline_ns:
            self.budget.close('BUDGET_EXHAUSTED', at=dispatch)
            self.publish('ExecutionObservation', {'event': 'NO_DISPATCH', 'start': start.content_hash(), 'reason': self.budget.reason})
            raise BudgetExhausted('BUDGET_EXHAUSTED')
        timer = Timer(max(0, (self.budget.deadline_ns - dispatch) / 1000000000), solver.stop_search)
        timer.daemon = True
        timer.start()
        try:
            raw_status = solver.solve(model.handle)
            returned = self.budget.now()
        finally:
            timer.cancel()
            timer.join()
        from mrdc.solver import translate_optimisation_status
        try:
            status = translate_optimisation_status(raw_status)
        except Exception:
            status = None
        response = solver.response_proto
        solution = tuple((int(v) for v in response.solution))
        value = int(solver.value(component.expression)) if solution and status in ('proven_optimal', 'incumbent') else None
        if self._terminal(status, bool(solution)) or returned >= self.budget.deadline_ns:
            self.budget.close('NATIVE_RETURN' if returned < self.budget.deadline_ns else 'DEADLINE_OVERRUN', at=returned)
        receipt = self.publish('StageReturnReceipt', {'state': 'RAW_RETURNED', 'start': start.content_hash(), 'stage': len(self.starts), 'effective_limit_ms': effective, 'final_sample_elapsed_ns': sampled - self.budget.started_ns, 'dispatch_elapsed_ns': dispatch - self.budget.started_ns, 'return_elapsed_ns': returned - self.budget.started_ns, 'actual_workers': solver.parameters.num_workers, 'actual_seed': solver.parameters.random_seed, 'native_status': status, 'raw_status_code': int(raw_status), 'solution': solution, 'integer_value': value, 'raw_integer_bound_candidate': int(response.inner_objective_lower_bound), 'bound_availability': bound_availability(status, bool(solution)), 'native_wall_time_hex': float(response.wall_time).hex()}, artifacts={'response.pbtxt': str(response).encode('utf8'), 'parameters.pbtxt': str(solver.parameters).encode('utf8')})
        self.returns.append(receipt)
        return raw_status

    def invoke(self, function, model, request, component):
        outcome = function(model, request, component, execution=self)
        _optimisation__execution_require(len(self.returns) == len(self.outcomes) + 1, 'native return not atomically recorded')
        if outcome.status == 'infeasible':
            if not self.outcomes and self.role in ('solve_strengthened', 'solve_level'):
                return outcome
            if self.outcomes:
                from mrdc.solver import _optimisation_certify_compose_validated_stages as _compose_validated_stages
                _compose_validated_stages(request, tuple(self.components) + (component,), tuple(self.outcomes) + (outcome,))
        receipt = admit_return(self.context, self.starts[-1], self.returns[-1], self.secondary_parameters, self.constant_shift)
        admission = self.publish('StageAdmissionReceipt', receipt, artifacts={} if outcome.witness is None else {'witness.cser': _optimisation__execution_canonical_bytes(outcome.witness.to_cser())})
        self.outcomes.append(outcome)
        self.components.append(component)
        self.admissions.append(admission)
        return outcome


def bound_availability(status, has_solution):
    if status in ('proven_optimal', 'incumbent') and has_solution:
        return 'AVAILABLE_CERTIFIED'
    if status == 'unknown':
        return 'UNAVAILABLE_AMBIGUOUS'
    return 'UNAVAILABLE_NOT_APPLICABLE'


def full_certificate(value):
    from mrdc.solver import OptimisationOutcome, is_certified_exact_tuple
    if value is None:
        return False
    if isinstance(value, OptimisationOutcome):
        return is_certified_exact_tuple(value)
    if hasattr(value, 'outcome'):
        return full_certificate(value.outcome)
    return False


def compose_budgeted_stages(request, objective_components, stage_outcomes, stage_settings, *, execution):
    """New settings admission door; released compose_stages remains strict."""
    from mrdc.solver import _optimisation_certify_compose_validated_stages as _compose_validated_stages
    from mrdc.solver import ObjectiveComponent
    _optimisation__execution_require(request.objective_family in ('move_endpoint', 'pure_depth'), 'budgeted composer requires a lexicographic request')
    _optimisation__execution_require(len(objective_components) == 2 and all((isinstance(c, ObjectiveComponent) for c in objective_components)), 'lexicographic component arity')
    _optimisation__execution_require(1 <= len(stage_outcomes) <= 2 and len(stage_settings) == len(stage_outcomes), 'lexicographic stage arity')
    _optimisation__execution_require(all((s == request.settings for s in stage_settings)), 'declared nominal settings drift')
    _optimisation__execution_require(request.settings == execution.request.settings, 'nominal composition drift')
    _optimisation__execution_require(tuple(stage_outcomes) == tuple(execution.outcomes), 'composition outcomes not admitted')
    _optimisation__execution_require(len(execution.admissions) == len(stage_outcomes), 'composition admission missing')
    for start, returned in zip(execution.starts, execution.returns):
        s, r = (start.payload, returned.payload)
        _optimisation__execution_require(s['nominal_settings'] == asdict(request.settings), 'nominal receipt drift')
        _optimisation__execution_require((r['actual_workers'], r['actual_seed']) == (request.settings.workers, request.settings.seed), 'invariant settings drift')
        _optimisation__execution_require(0 < r['effective_limit_ms'] <= s['grant_upper_ms'] <= request.settings.time_limit_ms, 'invalid effective allowance')
        remaining = execution.budget.config.total_budget_ms * NS_PER_MS - r['final_sample_elapsed_ns']
        _optimisation__execution_require(r['effective_limit_ms'] * NS_PER_MS <= remaining, 'effective allowance exceeds remaining budget')
    return _compose_validated_stages(request, tuple(objective_components), tuple(stage_outcomes))


def admit_return(context, start, returned, secondary_parameters, constant_shift):
    """Verify-only admission of a published native return; zero optimizer calls."""
    from mrdc.solver import replayed_component_value, lawful_metric_label
    from mrdc.solver_policy import OptimisationRequest
    from mrdc.solver_policy import SolverSettings
    from mrdc.model_instance import RoutedGateId, ResonatorId
    s, r = (start.payload, returned.payload)
    _optimisation__execution_require(r['start'] == start.content_hash(), 'return/start binding')
    d = s['request']['fields']
    settings = SolverSettings(**d['settings']['fields'])
    request = OptimisationRequest(d['objective_family'], Fraction(d['lam_hat']['fraction']), d['horizon'], settings)
    model = _optimisation__execution_restore_model(s['model_map'])
    solution = tuple(r['solution'])
    status = r['native_status']
    if status == 'infeasible':
        role = s.get('role')
        _optimisation__execution_require(not (s['stage'] == 1 and role in ('solve_strengthened', 'solve_level')), 'native infeasibility requires the frozen owning-executor refusal')
        _optimisation__execution_require(not (s['stage'] > 1 and role is not None), 'infeasible lexicographic suffix cannot be admitted (legacy Case F)')
    witnessed = bool(solution)
    _optimisation__execution_require(status in ('proven_optimal', 'incumbent', 'infeasible', 'unknown'), 'native status domain')
    _optimisation__execution_require(witnessed == (status in ('proven_optimal', 'incumbent')), 'native assignment/status contradiction')
    _optimisation__execution_require(r['bound_availability'] == bound_availability(status, witnessed), 'bound gate drift')
    if witnessed:
        _optimisation__execution_require(len(solution) == model.generated_counts().total, 'assignment length')
        _optimisation__execution_require(r['raw_integer_bound_candidate'] <= r['integer_value'], 'native lower bound exceeds incumbent')
        if status == 'proven_optimal':
            _optimisation__execution_require(r['raw_integer_bound_candidate'] == r['integer_value'], 'native optimum/bound disagreement')
        witness = _optimisation__execution_reconstruct(model, solution)
        restrictions_data = s['restrictions']['fields']
        rho = restrictions_data['resolver_prescription']
        prescription = None if rho is None else tuple(((RoutedGateId(p[0]['fields']['value']), ResonatorId(p[1]['fields']['value'])) for p in rho))
        restrictions = _optimisation__execution_Restrictions(restrictions_data['serialised'], restrictions_data['separated'], prescription)
        report = _optimisation__execution_replay(context, witness, restrictions, metric_label=lawful_metric_label(status))
        _optimisation__execution_require(report.verdict.tag == 'valid', 'R1 retained witness replay-invalid')

        def component_value(label, scale):
            _optimisation__execution_require(label in ('m', 'D_all', 'C_lambda_all'), 'unsupported scheduling objective component')
            return replayed_component_value(label, scale, report.metrics, request)
        _optimisation__execution_require(component_value(s['component'], s['scale']) == r['integer_value'] - constant_shift, 'stage objective/replay mismatch')
        for label, scale, value, *proof in s['preceding_equalities'] + s['primary_equalities']:
            _optimisation__execution_require(component_value(label, scale) == value, 'preceding equality/replay mismatch')
        if s['cap'] is not None:
            _optimisation__execution_require(report.metrics[1].payload.value <= s['cap'], 'epsilon cap/replay mismatch')
        if s['rung_cap'] is not None:
            _optimisation__execution_require(report.metrics[3].payload.value <= s['rung_cap'], 'occupancy cap/replay mismatch')
        witness_data, replay_bytes = (_optimisation__execution_snapshot(witness), _optimisation__execution_canonical_bytes(report.to_cser()).hex())
    else:
        _optimisation__execution_require(r['integer_value'] is None, 'no-witness objective value fabricated')
        witness_data = replay_bytes = None
    return {'state': 'ADMITTED', 'return': returned.content_hash(), 'start': start.content_hash(), 'stage': s['stage'], 'component': s['component'], 'scale': s['scale'], 'native_status': status, 'integer_value': r['integer_value'], 'bound_availability': r['bound_availability'], 'integer_bound': r['raw_integer_bound_candidate'] if witnessed else None, 'witness': witness_data, 'replay_cser': replay_bytes, 'replay_state': 'VALID' if witnessed else 'NOT_APPLICABLE_NO_WITNESS'}


from pathlib import Path
from types import SimpleNamespace
from mrdc.canonical import _canonical_canonical_bytes as _optimisation__execution_verification_canonical_bytes
from mrdc.execution_evidence import (
    ReceiptStore as _optimisation__execution_verification_ReceiptStore,
    require as _optimisation__execution_verification_require,
    CONTRACT_ID as _optimisation__execution_verification_CONTRACT_ID,
    CONTRACT_SHA256 as _optimisation__execution_verification_CONTRACT_SHA256,
    sha256 as _optimisation__execution_verification_sha256,
)
_optimisation__execution_verification_restore_context = restore_context
_optimisation__execution_verification_restore = restore
_optimisation__execution_verification_admit_return = admit_return
_optimisation__execution_verification_NS_PER_MS = NS_PER_MS


def verify_contract(path):
    _optimisation__execution_verification_require(_optimisation__execution_verification_sha256(Path(path).read_bytes()) == _optimisation__execution_verification_CONTRACT_SHA256, 'R1 contract bytes changed')


def native_bytes_check(store, start, returned):
    from ortools.sat.python import cp_model_helper as proto
    from mrdc.solver import require_objective_shape, require_gap_settings, translate_optimisation_status
    r = returned.payload

    def raw(record, filename):
        return (store.path / f"{record.payload['sequence']:06d}" / filename).read_text(encoding='utf8')
    response = proto.CpSolverResponse()
    _optimisation__execution_verification_require(response.parse_text_format(raw(returned, 'response.pbtxt')), 'response decode failed')
    _optimisation__execution_verification_require(int(response.status) == r['raw_status_code'], 'native status bytes disagree')
    try:
        translated = translate_optimisation_status(response.status)
    except Exception:
        translated = None
    _optimisation__execution_verification_require(translated == r['native_status'], 'native status translation drift')
    _optimisation__execution_verification_require(tuple(response.solution) == tuple(r['solution']), 'raw assignment bytes disagree')
    _optimisation__execution_verification_require(int(response.inner_objective_lower_bound) == r['raw_integer_bound_candidate'], 'raw bound bytes disagree')
    parameters = proto.SatParameters()
    _optimisation__execution_verification_require(parameters.parse_text_format(raw(returned, 'parameters.pbtxt')), 'parameters decode failed')
    require_gap_settings(parameters)
    _optimisation__execution_verification_require((parameters.num_workers, parameters.random_seed) == (r['actual_workers'], r['actual_seed']), 'actual settings bytes disagree')
    _optimisation__execution_verification_require(parameters.max_time_in_seconds == r['effective_limit_ms'] / 1000, 'effective native limit bytes disagree')
    model = proto.CpModelProto()
    _optimisation__execution_verification_require(model.parse_text_format(raw(start, 'model.pbtxt')), 'model snapshot decode failed')
    require_objective_shape(SimpleNamespace(handle=SimpleNamespace(proto=model)))
    solution = r['solution']
    if solution:
        _optimisation__execution_verification_require(len(solution) == len(model.variables), 'raw model/assignment shape mismatch')
        value = sum((int(c) * solution[int(v)] for v, c in zip(model.objective.vars, model.objective.coeffs)))
        _optimisation__execution_verification_require(value == r['integer_value'], 'raw integer objective mismatch')


def verify_execution(path, *, recover_raw=False, worker_definitely_stopped=False):
    """Bind this exact attempt; recovery only appends admissions, never solves."""
    store = _optimisation__execution_verification_ReceiptStore(path)
    records = store.verify()
    _optimisation__execution_verification_require(records and records[0].kind == 'ObjectiveExecutionSpec', 'missing execution specification')
    spec = records[0].payload
    _optimisation__execution_verification_require(spec['contract_id'] == _optimisation__execution_verification_CONTRACT_ID and spec['contract_sha256'] == _optimisation__execution_verification_CONTRACT_SHA256, 'contract identity drift')
    role = spec['role']
    family = spec['request']['fields']['objective_family']
    _optimisation__execution_verification_require(role in OBJECTIVE_ROLES, 'unsupported scheduling objective role')
    from mrdc.solver_policy import require_objective_family
    require_objective_family(family)
    labels = {
        'move_endpoint': ('m', 'D_all'),
        'pure_depth': ('D_all', 'm'),
        'central_objective': ('C_lambda_all',),
    }[family]
    context = _optimisation__execution_verification_restore_context(spec['context'])
    if spec['primary_report'] is not None:
        primary_report = _optimisation__execution_verification_restore(spec['primary_report'])
        _optimisation__execution_verification_require(_optimisation__execution_verification_canonical_bytes(primary_report.to_cser()).hex() == spec['primary_report_cser'], 'primary report constructor/bytes')
        if spec['primary_certified']:
            _optimisation__execution_verification_require(primary_report.status == 'proven_optimal' and all((s == 'proven_optimal' for s in spec['primary_stage_statuses'])), 'uncertified primary prerequisite')
            _optimisation__execution_verification_require(len(primary_report.objective) == len(spec['primary_stage_statuses']), 'primary hierarchy arity')
            _optimisation__execution_verification_require([[v.label, v.scale, v.incumbent_value.payload.value] for v in primary_report.objective] == spec['primary_equalities'], 'primary equality binding')
            from mrdc.replay import replay
            from mrdc.solver import lawful_metric_label
            _optimisation__execution_verification_require(spec['primary_witness'] is not None, 'certified prerequisite lacks its witness')
            primary_replay = replay(context, _optimisation__execution_verification_restore(spec['primary_witness']), _optimisation__execution_verification_restore(spec['restrictions']), metric_label=lawful_metric_label('proven_optimal'))
            _optimisation__execution_verification_require(primary_replay.verdict.tag == 'valid' and _optimisation__execution_verification_canonical_bytes(primary_replay.to_cser()).hex() == spec['primary_replay_cser'], 'primary prerequisite replay/bytes discrepancy')
    starts, returns, admissions = ({}, {}, {})
    results = []
    no_dispatch = set()
    for record in records:
        d = record.payload
        _optimisation__execution_verification_require(d['scientific_job_id'] == spec['scientific_job_id'] and d['attempt_id'] == spec['attempt_id'], 'attempt/scientific binding drift')
        if record.kind == 'InvocationStart':
            _optimisation__execution_verification_require(d['stage'] == len(starts) + 1, 'stage order drift')
            _optimisation__execution_verification_require(len(returns) == len(admissions) == len(starts), 'dependent launch before durable admission')
            _optimisation__execution_verification_require(d['level'] == spec['level'] and d['restrictions'] == spec['restrictions'] and (d['cap'] == spec['cap']) and (d['primary_equalities'] == spec['primary_equalities']), 'producing scope drift')
            expected_prior = [[a.payload['component'], a.payload['scale'], a.payload['integer_value'], a.content_hash()] for a in admissions.values() if a.payload['native_status'] == 'proven_optimal']
            _optimisation__execution_verification_require(d['preceding_equalities'] == expected_prior, 'proved equality lineage drift')
            nominal = spec['request']['fields']['settings']['fields']
            _optimisation__execution_verification_require(d['nominal_settings'] == nominal, 'nominal settings drift')
            if starts:
                _optimisation__execution_verification_require(all((a.payload['native_status'] == 'proven_optimal' for a in admissions.values())), 'dependent stage lacks a certified preceding component')
            _optimisation__execution_verification_require(d['stage'] <= len(labels) and d['component'] == labels[d['stage'] - 1], 'objective hierarchy drift')
            starts[record.content_hash()] = record
        elif record.kind == 'StageReturnReceipt':
            _optimisation__execution_verification_require(d['start'] in starts and d['start'] not in returns, 'return binding/repetition')
            s = starts[d['start']].payload
            _optimisation__execution_verification_require(0 < d['effective_limit_ms'] <= s['grant_upper_ms'] <= s['nominal_settings']['time_limit_ms'], 'allowance bounds')
            _optimisation__execution_verification_require(s['grant_elapsed_ns'] <= d['final_sample_elapsed_ns'] <= d['dispatch_elapsed_ns'] <= d['return_elapsed_ns'], 'clock observation order')
            total = spec['config']['total_budget_ms'] * _optimisation__execution_verification_NS_PER_MS
            _optimisation__execution_verification_require(d['effective_limit_ms'] * _optimisation__execution_verification_NS_PER_MS <= total - d['final_sample_elapsed_ns'] and d['dispatch_elapsed_ns'] < total, 'native dispatch after budget')
            native_bytes_check(store, starts[d['start']], record)
            returns[d['start']] = record
        elif record.kind == 'StageAdmissionReceipt':
            _optimisation__execution_verification_require(d['start'] in returns and d['start'] not in admissions, 'admission binding/repetition')
            expected = _optimisation__execution_verification_admit_return(context, starts[d['start']], returns[d['start']], spec['secondary_parameters'], spec['constant_shift'])
            _optimisation__execution_verification_require(all((d.get(k) == v for k, v in expected.items())), 'admission reconstruction/replay discrepancy')
            if d['witness'] is not None:
                witness = _optimisation__execution_verification_restore(d['witness'])
                expected_bytes = _optimisation__execution_verification_canonical_bytes(witness.to_cser())
                witness_file = store.path / f"{d['sequence']:06d}" / 'witness.cser'
                _optimisation__execution_verification_require(witness_file.read_bytes() == expected_bytes, 'witness canonical-byte mismatch')
            admissions[d['start']] = record
        elif record.kind == 'ObjectiveExecutionResult':
            results.append(record)
            _optimisation__execution_verification_require(d['starts'] == list(starts) and d['returns'] == [r.content_hash() for r in returns.values()] and (d['admissions'] == [a.content_hash() for a in admissions.values()]), 'result receipt reachability')
            _optimisation__execution_verification_require(d['native_statuses'] == [a.payload['native_status'] for a in admissions.values()], 'result native-status drift')
            elapsed = d['timing']['objective_elapsed_ns']
            budget = spec['config']['total_budget_ms'] * _optimisation__execution_verification_NS_PER_MS
            _optimisation__execution_verification_require(d['timing']['budget_consumed_ns'] == min(elapsed, budget) and d['timing']['deadline_overrun_ns'] == max(0, elapsed - budget), 'budget accounting drift')
            if d['selected_witness'] is not None:
                _optimisation__execution_verification_require(any((a.payload['witness'] == d['selected_witness'] for a in admissions.values())), 'selected witness not admitted')
                from mrdc.replay import replay
                from mrdc.solver import lawful_metric_label
                selected_status = 'proven_optimal' if d['certified_full_objective'] else 'incumbent'
                selected_report = replay(context, _optimisation__execution_verification_restore(d['selected_witness']), _optimisation__execution_verification_restore(spec['restrictions']), metric_label=lawful_metric_label(selected_status))
                _optimisation__execution_verification_require(_optimisation__execution_verification_canonical_bytes(selected_report.to_cser()).hex() == d['selected_replay_cser'], 'selected replay canonical-byte discrepancy')
            if d['native_report'] is not None:
                native_report = _optimisation__execution_verification_restore(d['native_report'])
                _optimisation__execution_verification_require(_optimisation__execution_verification_canonical_bytes(native_report.to_cser()).hex() == d['native_report_cser'], 'native report immutable reconstruction/bytes')
                _optimisation__execution_verification_require(len(native_report.objective) == len(admissions), 'native report invents/omits a stage')
                for component, admission in zip(native_report.objective, admissions.values()):
                    a = admission.payload
                    _optimisation__execution_verification_require((component.label, component.scale) == (a['component'], a['scale']), 'native report objective scope')
                    _optimisation__execution_verification_require((None if component.incumbent_value.tag != 'val' else component.incumbent_value.payload.value) == a['integer_value'], 'native report incumbent drift')
                    _optimisation__execution_verification_require((None if component.certified_lb.tag != 'val' else component.certified_lb.payload.value) == a['integer_bound'], 'native report bound drift')
            if d['certified_full_objective']:
                _optimisation__execution_verification_require(d['selected_witness'] is not None and d['selected_replay_cser'] is not None, 'full certificate lacks witness/replay')
                _optimisation__execution_verification_require(len(starts) == len(returns) == len(admissions), 'full certificate contains missing stage')
                _optimisation__execution_verification_require(len(starts) == len(labels), 'certified prefix mislabelled as full hierarchy')
                _optimisation__execution_verification_require(all((a.payload['native_status'] == 'proven_optimal' for a in admissions.values())), 'full certificate lacks native proof')
        elif record.kind == 'ExecutionObservation' and d.get('event') == 'NO_DISPATCH':
            _optimisation__execution_verification_require(d['start'] in starts and d['start'] not in returns, 'no-dispatch observation conflicts with native return')
            no_dispatch.add(d['start'])
    _optimisation__execution_verification_require(len(results) <= 1, 'result overwrite/repetition')
    raw_only = [key for key in returns if key not in admissions]
    if recover_raw:
        _optimisation__execution_verification_require(worker_definitely_stopped, 'uncertain orphan; verify-only admission refused')
        for key in raw_only:
            payload = _optimisation__execution_verification_admit_return(context, starts[key], returns[key], spec['secondary_parameters'], spec['constant_shift'])
            witness = None if payload['witness'] is None else _optimisation__execution_verification_restore(payload['witness'])
            payload.update(attempt_id=spec['attempt_id'], scientific_job_id=spec['scientific_job_id'], recovery='VERIFY_ONLY_NO_CONTINUATION')
            store.append('StageAdmissionReceipt', payload, artifacts={} if witness is None else {'witness.cser': _optimisation__execution_verification_canonical_bytes(witness.to_cser())})
    return {'scientific_job_id': spec['scientific_job_id'], 'attempt_id': spec['attempt_id'], 'returned_calls': len(returns), 'admitted_calls': len(admissions), 'raw_only_calls': len(raw_only), 'possible_inflight_calls': len(starts) - len(returns) - len(no_dispatch), 'complete_result': bool(results), 'execution_phase': results[-1].payload['phase'] if results else 'INCOMPLETE', 'verification': 'VALID', 'optimization_calls': 0}
